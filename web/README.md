# 奇门遁甲彩票号码分布统计验证系统 - Web前端

基于奇门遁甲排盘体系，对双色球和大乐透历史开奖数据进行统计学验证实验的Web应用。

## 技术栈

- **前端**: React 19 + TypeScript + TailwindCSS v4 + Recharts + Framer Motion + Lucide Icons
- **后端**: Express（代理层 + SQLite3 归档）+ Python FastAPI（排盘/统计引擎）
- **构建**: Vite 6 + tsx

## 功能模块

| Tab | 功能 | 说明 |
|-----|------|------|
| 时空推演 | 奇门排盘 + 5组参考号码 | 选择日期和彩种，展示九宫排盘、卡方检验结果、多维策略号码 |
| 走势统计 | 历史出号频次柱状图 | 支持双色球/大乐透切换，近30/50/100期范围 |
| 归档记录 | 已保存的推演记录 | 按彩种筛选，展示排盘摘要和综合策略号码 |

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/qimen/deduce` | 奇门排盘 + 策略号码生成 |
| POST | `/api/predictions/save` | 保存推演结果 |
| GET | `/api/predictions` | 获取已保存记录列表 |
| POST | `/api/predictions/feedback` | 策略反馈（有用/无用） |
| GET | `/api/history?type=ssq&range=30` | 历史出号频次数据 |

## 运行

**前置条件**: Node.js >= 18

```bash
# 安装依赖
npm install

# 启动开发服务器
npm run dev

# 构建生产版本
npm run build

# 类型检查
npm run lint
```

启动后访问 http://localhost:3000

## 当前状态

> 推演、历史频次、统计查询通过 Express 代理转发至 Python FastAPI 后端（`api/app.py`），归档功能（`predictions/*`）由 Express + SQLite3 本地处理。

## 关联文档

- `qimen_statistics_architecture.md` - 技术架构
- `qimen_statistics_requirements.md` - 需求文档
- `UI视觉设计规范.md` - 视觉设计规范
