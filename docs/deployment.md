# 部署与运维

在可访问 MySQL、MongoDB 和 Redis 的主机上部署平台。下文的 PowerShell 命令均从仓库根目录运行。

## 环境要求

- Python 3.12 或更高版本。uv 按仓库的 `.python-version` 默认选择 Python 3.13。
- Node.js 20.19 起的 20.x 版本，或 Node.js 22.12 及以上版本。这是锁定的 Vite 版本要求的范围。
- uv 和 npm。安装时使用仓库中的 `uv.lock` 和 `frontend/package-lock.json`。
- MySQL 8、MongoDB 和 Redis。先创建 MySQL 目标库。为平台准备具备迁移和写入权限的账号，再为 ChatBI 准备独立的只读账号。

[Python 依赖](../pyproject.toml) · [Python 版本](../.python-version) · [前端锁文件](../frontend/package-lock.json)

## 配置连接

首次部署时复制配置模板。

```powershell
if (-not (Test-Path -LiteralPath '.env')) {
    Copy-Item -LiteralPath '.env.example' -Destination '.env'
}
```

用目标环境的值填写配置。

- `DBA_MYSQL_DSN` 用于迁移和平台读写。`DBA_MYSQL_RO_DSN` 用于 ChatBI 的 `EXPLAIN` 和查询。两个连接串使用 `mysql+asyncmy://`。
- `DBA_MONGO_DSN` 和 `DBA_MONGO_DB` 指定 MongoDB 连接和数据库。`DBA_REDIS_DSN` 指定 Redis 连接。
- `DBA_JWT_SECRET` 用于签发登录令牌。对接外部 Agent 时设置 `DBA_AGENT_TOKEN`，并在上报请求中发送同值的 `X-Agent-Token` 请求头。
- 在生产环境中设置 `DBA_ENV=prod` 和 `DBA_CHATBI_ALLOWED_TABLES`。表白名单使用逗号分隔。开放查询前，通过语义层接口登记业务指标和字段映射。
- `DBA_GUARDRAIL_ALLOW_CIRCUIT_BREAK` 设置 FinOps 护栏策略的熔断选项，默认关闭。在线模型网关按匹配预算执行额度预留和硬上限。 [预算与护栏](architecture.md#finops)

平台先加载 `.env`，再按 `DBA_ENV` 加载 `.env.dev`、`.env.prod` 或 `.env.test`。后加载的文件优先，进程环境变量的优先级最高。选择 `prod` 时，首次加载就会校验 `DBA_MYSQL_DSN`、`DBA_MYSQL_RO_DSN`、`DBA_REDIS_DSN` 和 `DBA_JWT_SECRET`。在 `.env` 或进程环境变量中提供这四项的实际值。

将凭据保存在进程环境变量或本地 `.env` 中。仓库将 `.env` 列为忽略项。配置覆盖文件需单独检查其 Git 跟踪状态。修改配置后重启相关进程。

[配置模板](../.env.example) · [配置加载与校验](../apps/platform/src/dba/config.py) · [API](api.md)

## 安装后端并初始化数据

1. 安装 workspace 各包和三个硬依赖的驱动。

   ```powershell
   uv sync --locked --all-packages --extra mysql --extra mongo --extra redis
   ```

   如果要安装全部可选依赖，改用 `uv sync --locked --all-packages --extra prod`。`prod` 包含本地向量模型的运行库。

2. 执行 MySQL 迁移。目标版本默认为 `head`。数据库达到目标版本后，重复执行会保留当前版本。

   ```powershell
   uv run --no-sync dba migrate
   ```

   用 `--revision` 指定目标版本。用 `--dry-run` 查看目标连接和版本。后者只显示目标信息。

3. 创建 MongoDB 集合和索引。

   ```powershell
   uv run --no-sync dba bootstrap-storage --only mongo
   ```

4. 首次创建管理员时，先设置 `DBA_BOOTSTRAP_ADMIN_USERNAME` 和 `DBA_BOOTSTRAP_ADMIN_PASSWORD`。然后运行种子命令。

   ```powershell
   uv run --no-sync dba seed
   ```

   种子命令补齐缺少的角色、价格和预算。两项管理员设置都有效时，命令创建管理员并授予 `admin` 角色。对同一用户名重复执行会更新口令摘要、恢复启用状态，并确保账号具有 `admin` 角色。轮换管理员口令时更新口令设置，再运行该命令。

[可选依赖组](../apps/platform/pyproject.toml) · [CLI 实现](../apps/platform/src/dba/cli.py) · [迁移脚本](../migrations/versions) · [种子脚本](../scripts/seed.py)

## 配置可选组件

### 存储与向量化

- **Milvus**。安装 `milvus` 依赖组。设置 `DBA_MILVUS_HOST`、`DBA_MILVUS_PORT` 和 `DBA_EMBEDDING_DIM`。运行 `uv run --no-sync dba bootstrap-storage --only milvus` 创建集合。
- **Elasticsearch**。安装 `es` 依赖组并使用 Elasticsearch 8.x。设置 `DBA_ES_URL` 和 `DBA_ES_INDEX_PREFIX`。运行 `uv run --no-sync dba bootstrap-storage --only es` 创建索引模板等资源。
- **MinIO**。安装 `minio` 依赖组。设置 `DBA_MINIO_ENDPOINT`、`DBA_MINIO_ACCESS_KEY`、`DBA_MINIO_SECRET_KEY` 和 `DBA_MINIO_SECURE`。运行 `uv run --no-sync dba bootstrap-storage --only minio` 创建平台预置桶。使用大结果、日报或归档功能时，还需分别准备 `DBA_CHATBI_RESULT_BUCKET` 指定的桶（默认 `dba-query-results`）、`reports` 或 `archive`。
- **向量化**。使用 `DBA_EMBEDDING_BACKEND=local` 时，安装 `embedding-local` 依赖组，并设置 `DBA_EMBEDDING_MODEL_PATH` 和 `DBA_EMBEDDING_DEVICE`。使用 `DBA_EMBEDDING_BACKEND=http` 时，设置 `DBA_EMBEDDING_URL` 和 `DBA_EMBEDDING_PATH`。输出维数须与 `DBA_EMBEDDING_DIM` 和 Milvus 集合一致。只做本地流程验证时，可设置 `DBA_EMBEDDING_USE_FAKE=true`，使用确定性测试向量。

添加依赖组时，在原 `uv sync` 命令中保留当前需要的全部 `--extra` 参数。配置好 MongoDB、Milvus、Elasticsearch 和 MinIO 后，可运行 `uv run --no-sync dba bootstrap-storage` 一次初始化这四项。

[存储初始化](../apps/platform/src/dba/cli.py) · [MinIO 预置桶](../apps/platform/src/dba/storage/minio/buckets.py) · [HTTP 向量服务](../deploy/embedding_server.py)

### LLM

本地演示可设置 `DBA_LLM_USE_FAKE=true`。在 `DBA_ENV=test`、模型密钥为空或开发环境未启用真实模型时，平台也会使用演示客户端。

接入真实模型时，安装 `llm` 依赖组。设置 `DBA_LLM_USE_FAKE=false`、`DBA_LLM_PROVIDER` 和 `DBA_LLM_API_KEY`。使用第三方服务时，将 `DBA_LLM_BASE_URL` 设为该服务的 OpenAI 兼容基础地址。开发环境还要设置 `DBA_LLM_ALLOW_DEV=true`。

通过 `DBA_LLM_MODEL_PREMIUM`、`DBA_LLM_MODEL_STANDARD` 和 `DBA_LLM_MODEL_ECONOMY` 指定各档模型。OpenAI 和 DeepSeek 有内置模型阶梯。使用其他提供方时，为这三项填写端点支持的模型。真实客户端初始化失败时，平台记录告警并使用演示客户端。

[LLM 客户端装配](../apps/platform/src/dba/di.py) · [模型阶梯](../apps/platform/src/dba/capabilities/routing/router.py)

## 启动 API、Worker 和前端

在第一个终端启动 FastAPI。Vite 开发代理使用本机的 `8000` 端口。

```powershell
uv run --no-sync uvicorn dba.main:app --port 8000
```

需要周期任务时，在第二个终端启动 Worker。Worker 使用与 API 相同的后端配置。

```powershell
uv run --no-sync dba-worker
```

在第三个终端安装前端依赖并启动 Vite。按终端显示的地址打开登录页，默认地址为 `http://localhost:5173/login`。

```powershell
npm --prefix frontend ci
npm --prefix frontend run dev
```

生产部署时，构建静态文件。将 `frontend/dist` 交给 Web 服务器。前端页面路由回退到 `index.html`。网关将同源的 `/api` 请求转发到 FastAPI。

```powershell
npm --prefix frontend ci
npm --prefix frontend run build
```

[前端脚本](../frontend/package.json) · [开发代理](../frontend/vite.config.ts) · [Worker 入口](../apps/worker/src/dba_worker/__main__.py)

## 检查服务状态

```powershell
curl.exe -i http://localhost:8000/health
curl.exe -i http://localhost:8000/ready
```

- `/health` 返回 `200` 和 `{"status":"ok"}`，表示 API 进程能响应请求。
- `/ready` 返回 `503 not_ready` 的条件是 MySQL、MongoDB 和 Redis 三项探测全部失败。
- 至少一个硬依赖探测通过，且还有任一组件探测失败时，`/ready` 返回 `200 degraded`。全部探测通过时返回 `200 ok`。
- 查看 `components` 定位失败的组件。探测可使用驱动检查或 TCP 连接。HTTP 向量化后端会加入探测。`metering_bound` 单独报告埋点是否已绑定。
- `/metrics` 提供 Prometheus 文本指标。可查看埋点入队丢弃数量、队列深度和绑定状态。

[运维端点](../apps/platform/src/dba/main.py) · [依赖探测](../apps/platform/src/dba/di.py)

## Worker 周期任务

调度使用 UTC。`rollup` 和 `report` 默认处理 UTC 昨日的数据。

- `rollup` 每日 02:00 汇总日指标。
- `reconcile` 每日 03:00 核对 Redis、MySQL 和费用明细。
- `report` 每日 07:00 生成运行日报。
- `partition` 每月 1 日 01:00 维护 MySQL 月分区。
- `archive` 每周日 04:00 导出超期 Run。默认保留原明细。
- `stale_run` 每 10 分钟关闭超时未结束的 Run。
- `anomaly_scan` 每 15 分钟扫描异常。
- `semcache_gc` 每 30 分钟回收过期语义缓存。

Worker 使用 Redis 锁限制多副本并发执行同一任务。Redis 锁不可用时，任务仍可执行。此时只运行一个 Worker 实例。

[调度器](../apps/worker/src/dba_worker/scheduler.py) · [报表口径](reporting.md)

## 常见问题

- **迁移失败**。核对目标库、`DBA_MYSQL_DSN` 和迁移账号权限。确认已经安装 `mysql` 依赖组。
- **无法登录**。确认迁移和种子命令成功。检查两项管理员设置，并确认 API 和种子命令连接同一个 MySQL 库。
- **前端请求失败**。先检查 API 的 `/health`。如果使用 Vite，核对 `8000` 端口与开发代理目标。如果使用网关，核对 `/api` 的转发规则。
- **模型响应呈现演示数据**。核对 `DBA_ENV`、`DBA_LLM_USE_FAKE`、`DBA_LLM_ALLOW_DEV` 和模型密钥是否生效。查看 API 日志中的 LLM 客户端初始化告警。
- **大结果链接失效或日报未落盘**。核对 MinIO 连接、TLS、目标存储桶和账号权限。使用预签名链接时，确认浏览器可以访问链接中的主机。

[架构](architecture.md) · [API](api.md)
