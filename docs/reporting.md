# 报表数据口径

观测与 FinOps 读取不同层级的数据。排查时，先确认数据源、统计区间和日聚合是否完成。

## 数据来源

| 指标 | 来源 | 计算方式 |
| --- | --- | --- |
| 运行数、成功率、当前运行数 | MySQL `run` | 按所选区间汇总。成功率等于成功运行数除以区间运行数。 |
| 静默失败数 | MySQL `run` | 统计成功状态、零输入 token 且零工具调用的运行。 |
| 业务成本与趋势 | MySQL `metric_daily` | 从日汇总读取 `cost_micro_usd`。日聚合排除 `observability` 和 `finops` 模块。 |
| 模型排名 | 成本汇总的 `by_model` | 成本总览按金额降序显示最多 20 个正成本项。空模型名显示为「未记录模型」。 |
| 计价覆盖率 | MySQL `llm_call` | `price_book_id` 非空的调用数除以总调用数。页面同时显示未计价调用数。 |
| 平台自身成本 | MySQL `run` | 单独按 `observability` 和 `finops` 汇总运行数与成本。 |

观测概览与平台自身成本由同一服务读取。成本总览可用 `GET /api/v1/finops/cost/summary` 和 `GET /api/v1/finops/cost/coverage` 核对。 [观测服务](../apps/platform/src/dba/modules/observability/service.py) · [FinOps 服务](../apps/platform/src/dba/modules/finops/service.py) · [计价覆盖率查询](../apps/platform/src/dba/storage/mysql/repo.py)

## 时间和日聚合

流程监控和成本总览支持近 24 小时、近 30 天和近 90 天。前端将查询边界转换为 UTC，并以 `from` 和 `to` 传送。流程监控的区间选择更新概览指标与趋势。右侧运行列表和调用拓扑按各自的接口刷新。 [流程监控页](../frontend/src/pages/observability/FlowMonitorPage.tsx) · [时间区间客户端](../frontend/src/api/client.ts)

- 运行统计使用 `run.started_at`。计价覆盖率使用 `llm_call.created_at`。两者都包含起点，排除终点。
- 日成本使用 `metric_daily.stat_date`，类型为 `DATE`。当前查询用 `stat_date >= from` 和 `stat_date <= to` 比较日字段与请求边界。
- Worker 默认在每日 02:00 UTC 聚合前一 UTC 日。任务按主键全量重算和写入。重复执行同一统计日时，已有键的值会更新。
- 当前日聚合按业务线和 Agent 汇总运行记录。写入的模型名为空字符串。只有日汇总行带有模型名时，成本总览才显示该名称。

[指标查询](../apps/platform/src/dba/storage/mysql/repo.py) · [日聚合](../apps/platform/src/dba/modules/observability/rollup.py) · [任务调度](../apps/worker/src/dba_worker/scheduler.py)

## 金额和数据来源

金额在系统内以整数 `micro_usd` 保存。1 美元等于 1,000,000 `micro_usd`。估算成本使用平台记录的用量和价格表。查看结算金额时，核对供应商的计费明细。 [成本归一化](../apps/platform/src/dba/capabilities/cost/normalize.py)

`dba seed` 初始化角色、价格表、预算和已配置的管理员。报表运行记录来自执行或外部上报。启用 LLM 替身时，运行也可以产生平台记录。核对真实模型调用时，先确认当前 LLM 模式，再核对供应商记录。 [种子脚本](../scripts/seed.py) · [LLM 装配](../apps/platform/src/dba/di.py) · [部署与运维](deployment.md)

## 排查空数据或读取失败

1. 确认会话有效。接口返回 `401` 时重新登录。
2. 确认所选 UTC 区间内存在运行。可先切到近 30 天或近 90 天查看历史记录。
3. 若运行列表有记录，而成本趋势为空，核对 Worker 运行日志与对应日期的 `metric_daily`。历史日期可按统计日重新聚合。
4. 若有模型调用而覆盖率低，检查 `price_book_id` 和当前价格表。若已配置的日成本存储查询失败，报表接口返回 `503`，成本总览显示「成本数据暂不可用」。
5. 若复用曲线为空，检查应用是否装配了复用曲线数据源。当前默认装配未接入该数据源。

[API 接入](api.md) · [部署与运维](deployment.md) · [日成本异常处理](../apps/platform/src/dba/modules/observability/service.py)
