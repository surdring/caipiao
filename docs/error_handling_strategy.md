# 全局错误处理策略文档

本文档描述「奇门遁甲彩票号码分布统计验证系统」的错误处理策略，包括各模块的错误降级/中断决策、降级返回格式及日志规范。

---

## 1. 策略总览

| 错误类别 | 处理原则 | 中断/降级 |
|---------|---------|----------|
| 排盘引擎错误 | 记录上下文 → 抛出异常 → 上层捕获降级 | **中断**（无备用排盘方案时） |
| 数据库错误 | 重试 → 自动修复 → 记录跳过 | **降级**（跳过单条，继续流程） |
| 统计计算错误 | 小常数保护 → 默认值降级 → 标记警告 | **降级**（返回含 warning 的默认值） |
| 爬虫错误 | 重试 → 记录跳过 → 标记未发布 | **降级**（跳过当期，继续历史数据） |

**核心原则**：
- 可恢复错误（单条数据异常、临时网络失败）→ **降级继续**
- 不可恢复错误（算法库崩溃、核心配置缺失）→ **中断并记录**
- 所有降级路径必须返回 **带 warning 字段** 的结果，供调用方识别

---

## 2. 排盘引擎错误

### 2.1 覆盖范围
- `qimen/qimen_engine.py`: 日干支/时干支计算
- `qimen/solar_term_dunner.py`: 节气查询

### 2.2 错误类型与处理

| 错误场景 | 处理策略 | 降级返回 |
|---------|---------|---------|
| tyme4py 调用失败 | 捕获异常 → 记录含日期 ERROR 日志 → 抛出 RuntimeError | 无（中断） |
| 节气查询失败 | 捕获异常 → 记录 WARNING 日志 → 启用备用方法（公历近似节气表，精度±2天） | 近似节气名 |
| 日期格式错误 | 正则+strptime 双重校验 → 记录 WARNING → 返回 None | `None` |

### 2.3 关键实现
```python
# qimen_engine.py: 捕获异常并记录上下文
try:
    solar_day = SolarDay(date.year, date.month, date.day)
except Exception as e:
    logger.error("排盘引擎异常: 日期 %s 日干支计算失败...", date_str)
    raise RuntimeError(f"日期 {date_str} 日干支计算失败") from e

# solar_term_dunner.py: 降级至备用方法
except Exception as e:
    logger.warning("节气查询失败，启用备用方法（精度±2天）")
    term_name = _get_solar_term_fallback(date)  # 公历近似表
```

---

## 3. 数据库错误

### 3.1 覆盖范围
- `utils/db.py`: 连接管理、事务上下文
- `analysis/data_loader.py`: 数据加载与校验

### 3.2 错误类型与处理

| 错误场景 | 处理策略 | 降级返回 |
|---------|---------|---------|
| 连接失败（OperationalError） | 重试 3 次（间隔 1 秒）→ 第 3 次仍失败则抛出 | 无（中断） |
| 表不存在 | 惰性检测 → 自动调用 `create_all_tables()` → 递归保护标记 | 正常连接 |
| 数据完整性错误 | 单条记录 try-except → 记录 WARNING → 跳过 | 跳过计数 |
| 事务失败 | 上下文管理器自动 rollback → 记录 ERROR | 无（中断） |

### 3.3 关键实现
```python
# utils/db.py: 连接重试
for attempt in range(1, 4):
    try:
        conn = sqlite3.connect(db_path, ...)
    except sqlite3.OperationalError as e:
        if attempt < 3:
            logger.warning("数据库连接失败，第 %d 次重试...", attempt)
            time.sleep(1)

# 自动建表（递归保护）
if not getattr(_thread_local, '_auto_creating_tables', False):
    _thread_local._auto_creating_tables = True
    create_all_tables(self._db_path)
```

---

## 4. 统计计算错误

### 4.1 覆盖范围
- `analysis/chi_square.py`: 卡方检验、期望频次、Cramér's V
- `analysis/z_score.py`: Z-Score 异常检测

### 4.2 错误类型与处理

| 错误场景 | 处理策略 | 降级返回 |
|---------|---------|---------|
| 样本量不足 | 检查 `table.size==0` 或行列<2 → 记录 WARNING → 返回默认值+warning | `{'chi2': 0.0, 'warning': '数据不足...'}` |
| scipy 计算失败（ValueError） | 捕获异常 → 记录 ERROR → 返回默认值+warning | `{'chi2': 0.0, 'p_value': 1.0, 'warning': '卡方检验计算失败'}` |
| 除零错误（expected≤0） | 小常数 `_EPSILON=1e-10` 替代零值 → 继续计算 | 计算结果（极大/极小值标记异常） |
| 类别数≤0 | 小常数替代 → 返回极大期望值（标记数据异常但不中断） | `total_count / _EPSILON` |

### 4.3 关键实现
```python
# z_score.py: 除零保护
_EPSILON = 1e-10
if expected <= 0:
    logger.warning("期望频次非正数(%.4f)，使用小常数 %.0e 替代...", expected, _EPSILON)
    expected = _EPSILON
return (observed - expected) / math.sqrt(expected)

# chi_square.py: scipy 失败降级
try:
    chi2_val, p_value, dof, expected = chi2_contingency(table)
except ValueError as e:
    logger.error("卡方检验计算失败: %s", e)
    return {
        'chi2': 0.0, 'p_value': 1.0, 'p_adjusted': 1.0,
        'significant': False, 'warning': '卡方检验计算失败'
    }
```

### 4.4 降级结果契约
所有降级返回必须包含以下字段：
- `chi2`: 0.0（无法计算）
- `p_value`: 1.0（保守，不拒绝零假设）
- `p_adjusted`: 1.0（校正后 p 值）
- `significant`: False（不显著）
- `cramers_v`: 0.0（无效应量）
- `warning`: 字符串，说明降级原因

---

## 5. 爬虫错误

### 5.1 覆盖范围
- `crawler_integration.py`: 爬虫调度与重试
- `Crawlers/Two_color_ball.py`: 双色球数据获取
- `Crawlers/Lotto.py`: 大乐透数据获取

### 5.2 错误类型与处理

| 错误场景 | 处理策略 | 降级返回 |
|---------|---------|---------|
| 网络请求失败 | 重试 3 次（间隔 30 秒）→ 记录 ERROR → 返回失败标记 | `{'success': False, 'error': '...'}` |
| 数据未公布（当日无开奖） | 检查 `inserted==0` → 记录 INFO → 正常返回 | `{'success': True, 'inserted': 0}` |
| 数据格式异常 | 单条 try-except → 记录 WARNING → 跳过该条 → 继续后续 | 跳过计数 |

### 5.3 关键实现
```python
# crawler_integration.py: 重试装饰器
def _retry_on_failure(max_retries=3, retry_interval=30):
    def decorator(func):
        def wrapper(*args, **kwargs):
            for attempt in range(1, max_retries + 1):
                result = func(*args, **kwargs)
                if result.get('success'):
                    return result
                if attempt < max_retries:
                    logger.warning("%s 失败，%d秒后第%d次重试...", func.__name__, retry_interval, attempt+1)
                    time.sleep(retry_interval)
            return result
        return wrapper
    return decorator
```

---

## 6. 日志规范

### 6.1 日志级别使用

| 级别 | 使用场景 | 示例 |
|-----|---------|------|
| **ERROR** | 中断性错误（需人工介入） | 历法库崩溃、数据库连接连续失败 |
| **WARNING** | 降级性错误（已自动处理） | 单条数据跳过、备用方法启用、除零保护触发 |
| **INFO** | 正常流程标记 | 重试通知、自动建表完成、数据未公布 |
| **DEBUG** | 详细执行信息 | 排盘中间步骤、SQL 执行详情 |

### 6.2 日志内容要求
所有错误日志必须包含：
1. **上下文信息**：日期、彩种、标签维度等
2. **错误原因**：简要说明失败原因
3. **处理措施**：降级/重试/中断
4. **数据示例**：如果是单条数据错误，提供该条数据摘要（注意脱敏）

---

## 7. 验收检查清单

- [ ] 排盘引擎 tyme4py 失败 → 抛出 RuntimeError + ERROR 日志
- [ ] 节气查询失败 → 降级至公历近似表 + WARNING 日志
- [ ] 数据库连接失败 → 重试 3 次 → 最终失败抛出 OperationalError
- [ ] 表不存在 → 自动创建 + INFO 日志
- [ ] 统计样本不足 → 返回 `{'warning': '数据不足...'}` + WARNING 日志
- [ ] scipy 失败 → 返回 `{'warning': '卡方检验计算失败'}` + ERROR 日志
- [ ] 除零错误 → 小常数替代后继续计算 + WARNING 日志
- [ ] 爬虫失败 → 重试 3 次 → 最终返回 `{'success': False}` + ERROR 日志
- [ ] 数据格式异常 → 跳过单条 + WARNING 日志 → 继续流程

---

**文档版本**: 1.1  
**最后更新**: 2026-04-27  
**对应代码版本**: T11.2 错误处理完善
