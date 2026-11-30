# 系统架构

平台提供对话式数据查询、运行观测和成本管理。ChatBI 执行查询并生成大屏。Observability 读取运行记录和指标。FinOps 读取成本明细和聚合指标。

## 进程与依赖

- React 前端提供对话、观测和 FinOps 页面。前端通过 HTTP 调用 API，通过服务器发送事件（SSE）接收查询进度。见 [前端路由](../frontend/src/app/routes.tsx)。
- FastAPI 处理 `/api/v1` 请求。ChatBI 查询在 API 进程中作为后台任务执行。API 启动时绑定计量服务，并启动计量队列消费者和持久化投递任务。见 [应用入口](../apps/platform/src/dba/main.py)和 [ChatBI API](../apps/platform/src/dba/api/v1/chatbi.py)。
- `dba-worker` 是独立进程。它按 UTC 调度指标聚合、异常扫描、日报、预算对账和数据维护。每个任务有独立的运行上下文。Redis 可用时，任务使用 Redis 锁协调多个 Worker 副本。见 [Worker 入口](../apps/worker/src/dba_worker/__main__.py)和 [任务调度](../apps/worker/src/dba_worker/scheduler.py)。
- `build_container` 创建存储连接和共享服务，并将它们注入业务模块。Agent Runtime 定义运行上下文和流水线。平台提供模型网关、预算服务和语义查询等实现。见 [依赖装配](../apps/platform/src/dba/di.py)和 [运行时流水线](../packages/agent-runtime/src/dba_runtime/pipeline.py)。

```mermaid
flowchart LR
    UI["React 前端"] --> API["FastAPI"]
    API --> ChatBI["ChatBI 流水线"]
    ChatBI -->|QueryExecutor| MySQL["MySQL 只读连接池"]
    API --> Obs["Observability"]
    API --> FinOps["FinOps"]
    FinOps -->|读取聚合成本| Obs
    Worker["Worker"] -->|指标聚合与异常扫描| Obs
```

## ChatBI 查询

查询接口立即返回运行 ID（`trace_id`）和 SSE 票据。浏览器使用票据订阅该运行。终态到达后，前端读取已保存的大屏定义和行内数据。见 [ChatBI API](../apps/platform/src/dba/api/v1/chatbi.py)、[SSE 路由](../apps/platform/src/dba/api/v1/stream.py)和 [大屏数据加载](../frontend/src/features/chat/hooks/useDashboardHydration.ts)。

容器按配置选择模型客户端。测试模式和未配置模型密钥时使用演示客户端。该客户端提供固定的 SQL、大屏和解读样例。见 [模型客户端装配](../apps/platform/src/dba/di.py)。

一次查询按以下顺序执行。见 [步骤定义](../apps/platform/src/dba/modules/chatbi/pipeline.py)。

1. `intent` 解析查询意图、实体和时间范围。
2. `schema_link` 查询指标口径和字段映射，并编译适用的行级规则。
3. `sql_gen` 生成主查询和可选的面板查询。
4. `sql_guard` 校验并改写主查询。
5. `sql_exec` 执行已校验的主查询，并逐条校验和执行面板查询。
6. `visual` 生成大屏结构，将面板关联到对应的数据源。
7. `narrator` 流式输出结果解读。提示词包含指标口径和截断状态。

Redis 为每次运行保留最近 200 条进度事件，保留期为一小时。SSE 按事件序号回放，并在可检测到历史事件缺失时发送提示。票据和取消令牌保存在 API 进程内。票据有效期为 60 秒。见 [Redis 进度仓储](../apps/platform/src/dba/storage/redis/repo.py)、[SSE 票据](../apps/platform/src/dba/api/stream_tickets.py)和 [ChatBI API](../apps/platform/src/dba/api/v1/chatbi.py)。

### 身份与 SQL 边界

用户 API 使用 Bearer JWT。预算管理等接口额外检查角色。会话列表按当前用户过滤。Agent 注册、心跳和跟踪数据上报使用独立的 `X-Agent-Token`。见 [身份依赖](../apps/platform/src/dba/api/deps.py)和 [API 接入](api.md)。

所有 ChatBI 业务取数经 `QueryExecutor`。主查询使用同一任务中生成的一次性校验结果。面板查询和 SQL 工具调用在执行前走同一护栏链。见 [查询执行器](../apps/platform/src/dba/modules/chatbi/executor.py)。

护栏检查单条只读语句、表和函数白名单以及 MySQL 方言。若查询涉及受保护表，护栏注入已编译的行级规则，并检查条件覆盖。之后，护栏添加行数与超时限制，并用只读连接执行 `EXPLAIN`。执行器设置应用超时并记录 SQL 审计。见 [护栏装配](../apps/platform/src/dba/modules/chatbi/guard/__init__.py)和 [查询执行器](../apps/platform/src/dba/modules/chatbi/executor.py)。

行级护栏需要已编译的规则。当前 ChatBI 入口从 JWT 读取用户标识和业务线。接入多租户数据前，验证角色上下文、语义规则和查询表清单。见 [查询入口](../apps/platform/src/dba/api/v1/chatbi.py)、[规则编译入口](../apps/platform/src/dba/modules/chatbi/agents/schema_link.py)和 [只读护栏](../apps/platform/src/dba/modules/chatbi/guard/readonly.py)。

查询使用 `DBA_MYSQL_RO_DSN` 指向的独立连接池。连接池尝试设置只读事务，并保持多语句执行关闭。数据库账号必须只有所需的读取权限。若只读会话设置失败，数据库权限仍由账号限制。见 [只读连接池](../apps/platform/src/dba/storage/mysql/engine.py)和 [部署与运维](deployment.md)。

## 运行记录与存储

同一次查询的步骤、模型调用和进度事件共享运行 ID。每个跟踪段使用自己的 `span_id`。HTTP 响应头 `X-Trace-Id` 标识 HTTP 请求。异步查询的运行 ID 由查询接口单独签发。见 [运行上下文](../packages/agent-runtime/src/dba_runtime/context.py)、[追踪中间件](../apps/platform/src/dba/api/middleware.py)和 [查询入口](../apps/platform/src/dba/api/v1/chatbi.py)。

计量服务把运行起止事件、模型调用、工具调用和跟踪段写入 MySQL 投递表（outbox）。API 进程的投递器将记录写到目标存储。重试耗尽的记录进入本地死信文件。进度事件使用独立的 SSE 通道。见 [计量与投递](../apps/platform/src/dba/capabilities/telemetry/metering.py)和 [投递目标](../apps/platform/src/dba/di.py)。

- **MySQL** 保存账号、语义规则、运行摘要、调用明细、SQL 审计、指标和预算账本。三个业务模块都依赖 MySQL 仓储。见 [MySQL 数据模型](../apps/platform/src/dba/storage/mysql/models.py)和 [依赖装配](../apps/platform/src/dba/di.py)。
- **MongoDB** 保存对话会话和消息、大屏版本、运行跟踪文档、异常报告和 FinOps 建议。对话历史、大屏持久化和跟踪详情依赖对应集合。见 [MongoDB 仓储](../apps/platform/src/dba/storage/mongo/repo.py)。
- **Redis** 保存运行进度和预算快照，并支持限流、幂等和任务锁。Redis 驱动未装配时，运行进度保存在当前进程的内存中。见 [Redis 仓储](../apps/platform/src/dba/storage/redis/repo.py)和 [依赖装配](../apps/platform/src/dba/di.py)。
- **Milvus** 提供语义检索和缓存使用的向量索引。**Elasticsearch** 提供事件索引和 HTTP 审计的存储。见 [向量集合](../apps/platform/src/dba/storage/milvus/collections.py)和 [依赖装配](../apps/platform/src/dba/di.py)。
- **MinIO** 保存大查询结果、日报和冷归档。前端对外部数据源显示提示，图表渲染使用行内数据。大屏导出 API 只分配对象键并尝试签发预签名 URL。见 [大屏数据源](../apps/platform/src/dba/modules/chatbi/spec_builder.py)、[面板渲染](../frontend/src/features/dashboard/components/PanelRenderer.tsx)和 [大屏 API](../apps/platform/src/dba/api/v1/dashboards.py)。

容器独立装配各存储组件。应用可在部分组件缺失时启动。具体功能由所需组件决定。检查 `/ready` 的各组件状态。见 [部署与运维](deployment.md)。

## Observability

前端提供流程监控、拓扑、运行列表和详情、异常页面。API 还提供指标时序、Agent 注册和心跳，以及 OTLP/HTTP JSON 跟踪数据接入。见 [前端路由](../frontend/src/app/routes.tsx)和 [观测 API](../apps/platform/src/dba/api/v1/observability.py)。

Worker 定期聚合运行记录，并写入 `metric_daily`。异常扫描读取历史指标，使用指数加权移动平均值和中位数绝对偏差检测变化。扫描也检查成功状态且 token 与工具调用均为零的运行。Worker 的扫描任务直接调用检测 Agent。播报 Agent 的默认实现只写日志。见 [聚合任务](../apps/worker/src/dba_worker/jobs/rollup.py)、[异常扫描任务](../apps/worker/src/dba_worker/jobs/anomaly_scan.py)和 [播报实现](../apps/platform/src/dba/modules/observability/agents/broadcast.py)。

运行列表读取 MySQL 运行摘要。运行详情读取 MongoDB 的 `run_doc` 跟踪文档。成本时序由 `ObservabilityService.timeseries` 读取，FinOps 使用同一接口。见 [观测服务](../apps/platform/src/dba/modules/observability/service.py)、[运行详情读取](../apps/platform/src/dba/api/v1/_common.py)和 [报表数据口径](reporting.md)。

## FinOps

网页提供成本总览、复用率曲线、预算和优化建议。API 可读取成本归因、价格覆盖和缓存统计。成本金额以整数微美元（`micro_usd`）计。成本归因按运行 ID 查阅调用明细。见 [FinOps API](../apps/platform/src/dba/api/v1/finops.py)和 [报表数据口径](reporting.md)。

模型网关为匹配到预算的普通模型调用预留额度。超过软上限时发布预算告警事件。超过硬上限时阻止调用。成功后按计价结果结算。失败、超时或取消时释放预留。流式解读直接调用模型流接口。当前预算预留与 token 计量只覆盖普通模型调用。见 [模型网关](../apps/platform/src/dba/capabilities/routing/gateway.py)和 [预算服务](../apps/platform/src/dba/capabilities/budget/service.py)。

默认装配没有为复用率曲线提供数据源，曲线返回空序列。建议和循环告警接口读取已有记录。Worker 的调度表未包含建议生成或循环检测。见 [依赖装配](../apps/platform/src/dba/di.py)、[曲线计算](../apps/platform/src/dba/modules/finops/cost_curve.py)和 [任务调度](../apps/worker/src/dba_worker/scheduler.py)。

建议应用接口默认试运行。实际应用只更新建议状态。全局护栏策略和开关只更新当前 API 进程中的 FinOps 策略对象。在线模型网关直接使用预算服务。见 [FinOps 服务](../apps/platform/src/dba/modules/finops/service.py)和 [模型网关](../apps/platform/src/dba/capabilities/routing/gateway.py)。

价格同步从本地 `price_book` 重载进程内缓存。历史重算接口报告差额。Worker 的预算对账任务检查账本和调用明细。见 [FinOps API](../apps/platform/src/dba/api/v1/finops.py)、[成本归因](../apps/platform/src/dba/modules/finops/agents/attribute.py)和 [对账任务](../apps/worker/src/dba_worker/jobs/reconcile.py)。

## 开发入口

- API 路由处理鉴权、请求参数与响应。业务规则放在对应模块的服务层。存储访问使用仓储。数据库结构变更通过 Alembic 迁移。 [API 路由](../apps/platform/src/dba/api/v1/) · [业务模块](../apps/platform/src/dba/modules/) · [迁移脚本](../migrations/versions/)
- 添加页面时，在前端路由中注册页面。页面通过 `features` 中的模块 API 调用后端。复用共享的金额、时间和失败状态格式。 [前端路由](../frontend/src/app/routes.tsx) · [格式化](../frontend/src/lib/format.ts)
- 在仓库根目录运行以下检查。持续集成还会安装 workspace 依赖。 [CI 配置](../.github/workflows/ci.yml)

```powershell
uv lock --check
npm --prefix frontend run lint
npm --prefix frontend run build
```

## 相关文档

- [部署与运维](deployment.md)
- [API 接入](api.md)
- [报表数据口径](reporting.md)
