# Checklist

## 数据库变更
- [ ] `caipiao.db` 中 `auto_predictions` 表已创建（含所有字段和 UNIQUE(draw_date, lottery_type) 约束）
- [ ] `caipiao.db` 中 `reviews` 表已创建（含所有字段和 UNIQUE(prediction_id) 约束）
- [ ] `caipiao.db` 中 `lottery_results` VIEW 已创建（正确 JOIN ssq 和 lotto 表）
- [ ] 前端 `predictions`/`feedback` 表已迁移至 `caipiao.db`，旧 `predictions.db` 数据无丢失
- [ ] `create_all_tables()` 函数包含所有新表和视图的初始化

## 自动下载模块（需求 11）
- [ ] `main.py --fetch --lottery ssq` 可成功下载双色球最新开奖号码
- [ ] `main.py --fetch --lottery lotto` 可成功下载大乐透最新开奖号码
- [ ] 重复下载已存在的期号可正确跳过（去重）
- [ ] 下载失败时执行重试逻辑（最多 3 次，间隔 5 分钟）
- [ ] 3 次重试均失败后记录日志并放弃

## 推演-开奖关联（需求 12）
- [ ] 命中计算函数 `calculate_hits()` 正确计算红球/蓝球交集
- [ ] 下载完成后自动查询同日期 pending 记录并关联
- [ ] 关联成功时 `auto_predictions.status` 更新为 `'matched'`，`draw_no` 正确回填
- [ ] 关联成功时复盘记录自动写入 `reviews` 表（`review_type='auto'`）
- [ ] `reviews` 表中 5 组策略命中情况完整持久化（`strategy_hits` JSON）
- [ ] 无匹配 pending 记录时不产生复盘记录
- [ ] `POST /api/predictions/:id/review` 手动复盘可正确执行
- [ ] 手动复盘后 `review_type` 为 `'manual'`
- [ ] `GET /api/predictions/with-results` 返回含开奖号码和命中情况的归档列表
- [ ] `GET /api/predictions/:id/result` 返回单条推演的开奖对比

## 归档卡片增强（需求 12 前端）
- [ ] 已关联开奖结果的卡片展示开奖号码行
- [ ] 卡片展示红球/蓝球命中数量和具体命中号码
- [ ] 卡片展示复盘摘要文本
- [ ] 卡片底部有「重新复盘」按钮，点击触发手动复盘
- [ ] 尚未开奖的卡片显示「等待开奖」状态
- [ ] 展开详情后展示全部 5 组策略各自的命中情况

## 自动推演模块（需求 10）
- [ ] `main.py --auto` 启动后可注册 APScheduler 定时任务
- [ ] 开奖日 20:00 自动推演并写入 `auto_predictions`，status='pending'
- [ ] 同一天同一彩种不产生重复记录（幂等）
- [ ] 非开奖日不执行推演
- [ ] 推演时间戳早于开奖时间（事前性可审计）

## AI 复盘 TAB（需求 13）
- [ ] 新增第 4 个 TAB「AI 复盘」，`Sparkles` 图标
- [ ] 复盘概览仪表盘显示总推演期数、已开奖期数、平均命中率
- [ ] 策略命中率趋势折线图可正确渲染
- [ ] 策略表现对比表按命中率排名展示
- [ ] AI 分析报告包含：总体概览、策略排名、趋势发现、维度交叉、改进建议、免责声明
- [ ] AI 报告生成基于规则引擎，相同数据产生相同报告（可复现）
- [ ] 彩种筛选（全部/双色球/大乐透）切换正常
- [ ] 时间范围筛选（近30/50/100期/全部）切换正常
- [ ] 复盘明细列表支持分页加载
- [ ] 无推演数据时显示空状态提示
- [ ] AI 复盘 TAB 数据基于 `reviews` 表而非实时计算

## 整体集成
- [ ] 完整 `推演→归档→开奖→复盘` 闭环每日可自动运行
- [ ] 现有 3 个 TAB 功能不受影响
- [ ] 现有 API 响应格式不受影响
- [ ] 现有手动保存的推演记录可正常查看
- [ ] 科学免责声明在所有复盘相关输出中正确展示