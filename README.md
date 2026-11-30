# dba-platform

dba-platform 将自然语言问题转为 SQL 查询、数据大屏和文字解说。平台用 `trace_id` 关联一次运行的执行进度、观测记录和成本记录。

## 功能与界面

以下截图由项目页面渲染。截图使用示例数据。

### ChatBI 对话

提交问题后，页面通过服务器发送事件（SSE）显示七步执行进度。运行完成后，可查看 SQL、指标卡、图表和文字解说。

![ChatBI 对话页显示七步进度、SQL、成交额图表和渠道明细](docs/images/chatbi.webp)

### 流程监控

查看运行指标、成本趋势和最近的运行记录。可按模块筛选运行记录，或打开一条记录查看详情。

![流程监控页显示模块工位、七步流水线、成本趋势和运行列表](docs/images/flow-monitor.webp)

### FinOps 成本总览

查看区间成本、模型成本排名、计价覆盖率和平台自身成本。FinOps 分区还提供预算与护栏、复用曲线和优化建议页面。

![FinOps 成本总览显示模型分解、计价覆盖率和模型排名](docs/images/finops.webp)

## 快速开始

以下步骤适用于 Windows PowerShell。安装 Python 3.12 或以上版本、uv、Node.js 22.12 或以上版本和 npm。仓库默认使用 Python 3.13。

准备 MySQL、MongoDB 和 Redis。从仓库根目录运行以下命令。首次配置时，从模板创建 `.env`。 [配置说明](docs/deployment.md)

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
uv sync --locked --all-packages --extra mysql --extra mongo --extra redis
```

在 `.env` 中填入存储连接和 `DBA_JWT_SECRET`。为 ChatBI 配置单独的 MySQL 只读连接。首次创建管理员时，设置 `DBA_BOOTSTRAP_ADMIN_USERNAME` 和 `DBA_BOOTSTRAP_ADMIN_PASSWORD`。

### 启动后端

执行迁移以创建或更新表。初始化 MongoDB 集合和索引。执行 `dba seed` 以初始化基础数据及已配置的管理员。

```powershell
uv run --no-sync dba migrate
uv run --no-sync dba bootstrap-storage --only mongo
uv run --no-sync dba seed
uv run --no-sync uvicorn dba.main:app --host 127.0.0.1 --port 8000
```

### 启动前端和 Worker

在新终端启动前端。登录使用初始化的管理员账号。 [打开项目](http://127.0.0.1:5173/)

```powershell
Set-Location frontend
npm ci
npm run dev
```

在另一个终端返回仓库根目录，然后启动 Worker。Worker 执行日聚合、异常扫描和对账等后台任务。

```powershell
uv run --no-sync dba-worker
```

## 文档

- 应用分层、ChatBI 流水线和存储边界。 [系统架构](docs/architecture.md)
- 配置、账号初始化、就绪检查和定时任务。 [部署与运维](docs/deployment.md)
- 鉴权、提问、错误响应和 SSE 断线续传。 [API 接入](docs/api.md) · [本地 OpenAPI 界面](http://127.0.0.1:8000/docs)
- 运行记录、计价覆盖率、日成本和空数据的检查方法。 [报表数据口径](docs/reporting.md)

## 仓库目录

| 路径 | 内容 |
| --- | --- |
| [apps/platform](apps/platform/) | FastAPI 应用、业务模块、存储适配和 `dba` 命令 |
| [apps/worker](apps/worker/) | 定时任务及调度程序 |
| [packages/agent-runtime](packages/agent-runtime/) | 流水线、运行上下文和计量接口 |
| [frontend](frontend/) | React 前端页面和 API 客户端 |
| [migrations](migrations/) | Alembic 迁移脚本 |
| [deploy](deploy/) | 容器构建和 Embedding 服务 |
| [docs](docs/) | 技术文档和页面截图 |

## 使用许可

使用和分发权限以项目方授权为准。
