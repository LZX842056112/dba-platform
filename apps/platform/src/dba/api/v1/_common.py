"""API v1 共享工具。解析报表时间窗，读取运行详情的 span 树。"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from dba.di import Container
from dba.util.time import parse_utc_naive, utcnow_naive

__all__ = ["parse_window", "read_run_doc"]

logger = logging.getLogger("dba.api.v1.common")


def parse_window(
    from_: str | None, to: str | None, *, span: timedelta
) -> tuple[datetime, datetime]:
    """解析 ``from/to`` 时间窗；缺省回退到「近 ``span``」窗口（UTC naive）。

    右端点缺省取「当前时刻」，左端点缺省为 ``右端点 - span``；半开区间 ``[since, until)``。
    """
    until = parse_utc_naive(to) or utcnow_naive()
    since = parse_utc_naive(from_) or (until - span)
    return since, until


async def read_run_doc(container: Container, trace_id: str) -> dict[str, Any]:
    """从 Mongo ``run_doc`` 仓储读取 span 树；缺失或读取失败时返回空对象。

    两个公开 Run 详情端点共用此入口，避免误把运行记录服务当作文档存储。
    输入为 DI 容器和 trace id，输出保持 API 既有的字典响应形状。
    """
    mongo_repos = container.get("mongo_repos")
    if mongo_repos is None:
        return {}
    # ``MongoRepositories.run_doc`` 在 __init__ 里无条件构造，无需 getattr 兜底
    try:
        doc = await mongo_repos.run_doc.get(trace_id)
    except Exception as exc:  # noqa: BLE001 - 详情读取失败时兼容原有空对象回退
        logger.warning("run_doc 读取失败（trace_id=%s）：%s", trace_id, exc)
        return {}
    return dict(doc or {})
