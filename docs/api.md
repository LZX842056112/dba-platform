# API 接入

业务接口以 `/api/v1` 开头。启动后端后，在 `/docs` 查看 Swagger UI，在 `/redoc` 查看 ReDoc，在 `/openapi.json` 读取 OpenAPI 定义。部分请求体在 OpenAPI 中显示为通用 JSON 对象。具体字段见各路由。 [应用入口](../apps/platform/src/dba/main.py)

## 业务路由

- `/api/v1/auth` 提供登录、刷新令牌、查询当前用户和分配角色的接口。 [认证路由](../apps/platform/src/dba/api/v1/auth.py)
- `/api/v1/chat` 提供会话、提问、取消、运行详情、流订阅票据和 SQL 审计接口。 [ChatBI 路由](../apps/platform/src/dba/api/v1/chatbi.py)
- `/api/v1/dashboards` 提供大屏读取、版本查询、发布和导出地址接口。 [大屏路由](../apps/platform/src/dba/api/v1/dashboards.py)
- `/api/v1/semantics` 提供指标口径、语义搜索和字段映射接口。 [语义路由](../apps/platform/src/dba/api/v1/semantics.py)
- `/api/v1/obs` 提供运行、指标、调用拓扑、告警和外部 Agent 上报接口。 [观测路由](../apps/platform/src/dba/api/v1/observability.py)
- `/api/v1/finops` 提供成本报表、预算、价格、优化建议和护栏接口。 [FinOps 路由](../apps/platform/src/dba/api/v1/finops.py)
- `/api/v1/stream` 提供 Run 的服务端发送事件（SSE）订阅接口。 [订阅路由](../apps/platform/src/dba/api/v1/stream.py)

## 认证与权限

1. 向 `POST /api/v1/auth/login` 提交 JSON 字段 `username` 和 `password`。保存响应中的 `access_token`、`refresh_token` 和 `expires_in`。`expires_in` 是访问令牌的有效秒数。 [登录实现](../apps/platform/src/dba/api/v1/auth.py)
2. 调用受保护的业务接口时，发送 `Authorization: Bearer <access_token>`。调用 `GET /api/v1/auth/me` 查看当前用户、角色、业务线和 `scope_summary`。 [鉴权依赖](../apps/platform/src/dba/api/deps.py) · [当前用户接口](../apps/platform/src/dba/api/v1/auth.py)
3. 向 `POST /api/v1/auth/refresh` 提交 `refresh_token`，获取新的访问令牌。登录签发的访问令牌和刷新令牌分别由 `DBA_ACCESS_TOKEN_TTL_S` 和 `DBA_REFRESH_TOKEN_TTL_S` 设置有效期，默认值为 3,600 秒和 1,209,600 秒。 [令牌签发](../apps/platform/src/dba/api/v1/auth.py) · [配置定义](../apps/platform/src/dba/config.py)

用户列表、角色授权、语义指标写入需要 `admin` 角色。`GET /api/v1/auth/users` 当前返回空列表。 [认证路由](../apps/platform/src/dba/api/v1/auth.py) · [语义路由](../apps/platform/src/dba/api/v1/semantics.py)

`POST /api/v1/auth/logout` 接收 Bearer 请求头并返回 `{"ok":true}`。客户端负责清除本地令牌。 [注销实现](../apps/platform/src/dba/api/v1/auth.py)

预算和价格管理、成本重算、采纳或拒绝建议、查看护栏策略也需要 `admin` 角色。更新护栏策略和切换全局开关使用 `super_admin` 检查。当前两种检查都使用角色 ID `1`。 [FinOps 路由](../apps/platform/src/dba/api/v1/finops.py)

`GET /api/v1/chat/sql-audit` 使用登录身份校验。 [SQL 审计路由](../apps/platform/src/dba/api/v1/chatbi.py)

以下上报接口使用 `X-Agent-Token`。令牌必须与服务端的 `DBA_AGENT_TOKEN` 一致。服务端未设置令牌时，上报接口返回 `401`。 [上报路由](../apps/platform/src/dba/api/v1/observability.py) · [令牌校验](../apps/platform/src/dba/api/agent_auth.py)

- `POST /api/v1/obs/agents/register` 注册 Agent。
- `POST /api/v1/obs/agents/{agent_uid}/heartbeat` 上报心跳。
- `POST /api/v1/obs/otel/v1/traces` 接收 OTLP/HTTP JSON 跟踪数据。发送 `Content-Type: application/json`。Protobuf 请求返回未实现说明。 [接入实现](../apps/platform/src/dba/modules/observability/otel_ingest.py)

## 运维端点

以下接口位于后端根路径。应用层允许直接访问。 [应用入口](../apps/platform/src/dba/main.py)

- `GET /health` 返回 `200` 和 `{"status":"ok"}`，用于检查进程存活。 [存活探针](../apps/platform/src/dba/main.py)
- `GET /ready` 返回 `status`、`components`、`metering_bound` 和 `env`。MySQL、MongoDB 和 Redis 均未报告可用时，返回 `503` 和 `not_ready`。三个依赖中至少有一个可用且存在失败的探测项时，返回 `200` 和 `degraded`。全部探测项通过时，返回 `200` 和 `ok`。 [就绪探针](../apps/platform/src/dba/main.py) · [依赖定义](../apps/platform/src/dba/config.py)
- `GET /metrics` 返回 Prometheus 文本指标，包括埋点丢弃计数、待投递队列深度和埋点装配状态。 [指标端点](../apps/platform/src/dba/main.py)

## 错误与追踪

统一异常响应包含 `code`、`message`、`detail` 和 `trace_id`。请求参数校验失败返回 HTTP `400` 和错误码 `40001`。OpenAPI 使用 `DbaErrorBody` 描述这类响应。 [错误处理](../apps/platform/src/dba/api/errors.py) · [OpenAPI 定义](../apps/platform/src/dba/main.py)

- `401` / `40100` 表示认证失败。`403` / `40300` 表示权限检查失败。
- `429` / `42900` 表示请求频率受限。`429` / `42901` 表示预算超限。
- `503` / `50301` 表示服务所需的存储或通道不可用。

部分路由会直接返回简化错误体或降级结果。客户端先检查 HTTP 状态，再读取响应字段。记录响应头中的 `X-Trace-Id` 以定位 HTTP 请求。ChatBI 提问结果中的 `trace_id` 标识后台 Run。订阅和查详情时使用这个 Run ID。 [请求追踪](../apps/platform/src/dba/api/middleware.py) · [提问接口](../apps/platform/src/dba/api/v1/chatbi.py)

## ChatBI 接入流程

1. 向 `POST /api/v1/chat/sessions` 提交 JSON 对象。`title` 和 `biz_line_id` 可选。保存返回的 `session_id`。
2. 向 `POST /api/v1/chat/sessions/{session_id}/query` 提交非空的 `question`。`options` 可选，类型为 JSON 对象。服务端接受请求后在后台执行 Run。HTTP `200` 响应包含 `trace_id`、`stream_ticket` 和 `expires_in`。
3. 将这次响应的 `stream_ticket` 放入 `ticket` 查询参数，调用 `GET /api/v1/stream/runs/{trace_id}`。浏览器用 `EventSource` 订阅命名事件。订阅响应类型为 `text/event-stream`。
4. 根据 `run.finished`、`run.error` 或 `run.aborted` 判断运行已结束。读取终态数据中的结果字段。需要大屏数据时，从 `dashboard.spec.ready` 取得 `dashboard_id`，在收到成功终态后调用 `GET /api/v1/dashboards/{dashboard_id}`。

[会话与运行路由](../apps/platform/src/dba/api/v1/chatbi.py) · [SSE 客户端](../frontend/src/api/sse.ts) · [大屏数据读取](../frontend/src/features/chat/hooks/useDashboardHydration.ts)

以下 PowerShell 示例在本机后端创建会话并订阅一次 Run。先将登录返回的访问令牌放入当前终端的示例变量 `DBA_API_ACCESS_TOKEN`。

```powershell
$apiRoot = 'http://127.0.0.1:8000/api/v1'
$auth = @{ Authorization = "Bearer $env:DBA_API_ACCESS_TOKEN" }
$jsonType = 'application/json; charset=utf-8'
$session = Invoke-RestMethod -Method Post -Uri "$apiRoot/chat/sessions" -Headers $auth -ContentType $jsonType -Body '{}'
$question = @{ question = '显示最近 7 天的订单数量' } | ConvertTo-Json -Compress
$run = Invoke-RestMethod -Method Post -Uri "$apiRoot/chat/sessions/$($session.session_id)/query" -Headers $auth -ContentType $jsonType -Body $question
curl.exe --no-buffer --get --data-urlencode "ticket=$($run.stream_ticket)" "$apiRoot/stream/runs/$($run.trace_id)"
```

## SSE 票据与重连

- 票据绑定 Run，在签发后的 60 秒内可重复使用。签发进程在内存中保存票据。多副本部署时，同一张票据的签发和订阅请求须到达同一进程。 [票据存储](../apps/platform/src/dba/api/stream_tickets.py)
- 需要新票据时，用访问令牌调用 `POST /api/v1/chat/stream-ticket`，在 JSON 中提交 `trace_id`。`POST /api/v1/stream/ticket` 是已弃用的兼容接口。无效或过期票据会使订阅返回 `401`。 [换票接口](../apps/platform/src/dba/api/v1/chatbi.py) · [订阅路由](../apps/platform/src/dba/api/v1/stream.py)
- 常规事件帧用 `id` 传序号，用 `event` 传事件名，用 `data` 传 JSON 数据。服务端优先使用有效的 `Last-Event-ID` 请求头，再使用 `last_event_id` 查询参数。服务端从游标之后回放。前端新建 `EventSource` 时换票，并通过查询参数发送已收到的最大序号。 [回放接口](../apps/platform/src/dba/api/v1/stream.py) · [重连实现](../frontend/src/api/sse.ts)
- Redis 保留最近 200 条事件。事件列表在最后一次写入后保留 1 小时，最新序号保留 1 天。应用在未装配 Redis 时使用进程内的进度存储。 [Redis 进度存储](../apps/platform/src/dba/storage/redis/repo.py) · [存储装配](../apps/platform/src/dba/di.py)
- 收到 `replay.gap` 时，部分事件已超出保留范围。有可用事件时，服务端继续回放。`advance_cursor` 为 `true` 且 `latest_seq` 有值时，将重连游标推进到 `latest_seq`。按需查询 `GET /api/v1/chat/runs/{trace_id}` 和 `GET /api/v1/chat/sessions/{session_id}/messages`，恢复已保存的运行详情和回答。 [缺口事件](../apps/platform/src/dba/api/v1/stream.py) · [前端恢复](../frontend/src/features/chat/hooks/useChatRun.ts)
- 空闲时发送 `heartbeat`，间隔为 15 秒。心跳帧没有序号。服务端在发出终态后关闭连接。单次订阅达到 300 秒时也会关闭。 [SSE 服务端](../apps/platform/src/dba/api/v1/stream.py)

## Observability 与 FinOps 查询

对支持时间窗的接口，使用 `from` 和 `to` 传 ISO 8601 时间。无时区标记的时间按 UTC 解析。`to` 缺失或无法解析时使用当前 UTC 时间。`from` 缺失或无法解析时从有效的 `to` 回退默认时长。 [时间窗解析](../apps/platform/src/dba/api/v1/_common.py) · [时间工具](../apps/platform/src/dba/util/time.py)

- `/api/v1/obs/overview`、`/api/v1/obs/runs` 和 `/api/v1/obs/self-cost` 默认使用最近 24 小时。运行列表按 `started_at` 读取，包含起点，结束于 `to` 之前。列表最多返回 200 条。平台自身成本通过 `/api/v1/obs/self-cost` 查询。业务成本日聚合排除这部分消耗。 [观测路由](../apps/platform/src/dba/api/v1/observability.py) · [运行仓储](../apps/platform/src/dba/storage/mysql/repo.py) · [日聚合实现](../apps/platform/src/dba/modules/observability/rollup.py)
- `/api/v1/obs/metrics/timeseries` 默认使用最近 24 小时。FinOps 成本摘要、时序和榜单默认使用最近 30 天。榜单的 `period=DAY` 或 `period=WEEK` 将默认时长改为 1 天或 7 天。以上时序读取 `metric_daily` 的整日聚合数据，日期条件为 `stat_date >= from` 和 `stat_date <= to`。FinOps 成本金额以微美元计，`1000000` 微美元等于 `1` 美元。 [观测路由](../apps/platform/src/dba/api/v1/observability.py) · [FinOps 路由](../apps/platform/src/dba/api/v1/finops.py) · [时序仓储](../apps/platform/src/dba/storage/mysql/repo.py)
- 当日聚合查询报告存储不可用时，观测时序、FinOps 成本摘要、成本时序和榜单返回 `503` / `50301`。服务未装配的降级路径仍可能返回成功状态及空结果或零值。 [观测服务](../apps/platform/src/dba/modules/observability/service.py) · [FinOps 服务](../apps/platform/src/dba/modules/finops/service.py) · [错误处理](../apps/platform/src/dba/api/errors.py)
- `GET /api/v1/obs/runs/{trace_id}` 和 `GET /api/v1/chat/runs/{trace_id}` 都按 Run ID 读取 MongoDB 的 span 树。运行详情缺失或读取失败时返回空对象 `{}`。 [运行详情读取](../apps/platform/src/dba/api/v1/_common.py)
