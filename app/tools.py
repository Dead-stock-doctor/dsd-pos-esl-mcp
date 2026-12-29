"""MCP tools served by pos_esl_mcp (owner: B, D59): the only way a price reaches the shelf.

Each action takes an idempotency key run_id:batch_id:channel:step; a repeat does nothing and answers the first
result with `repeated: true`.
"""
import json
import logging
from collections.abc import Callable
from typing import Annotated

import httpx
from fastmcp.exceptions import ToolError
from pydantic import Field

from dsd_common.once import InProgress, run_once
from dsd_contracts.api import IdempotencyKey, PublishBundleIn, SetPriceIn, ShelfRevokeIn, Strict, ToolResult

from .adapters import Adapter, choose
from .settings import settings

log = logging.getLogger("pos_esl_mcp")
http = httpx.AsyncClient(timeout=10)
adapter: Adapter = choose(settings, http)
Price = Annotated[float, Field(gt=0)]


async def _act(tool: str, body: Strict, label: float | None) -> ToolResult:
    key = body.idempotency_key

    async def work() -> dict:
        detail = await adapter.apply(tool, body.model_dump(mode="json"), label)
        return ToolResult(tool=tool, idempotency_key=key, adapter=adapter.name, status="done",
                          detail=detail).model_dump(mode="json")

    try:
        stored, repeated = await run_once(f"pos_esl:{tool}", key, work)
    except InProgress as exc:
        raise ToolError(str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise ToolError(f"{adapter.name} answered {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        raise ToolError(f"{adapter.name} is unreachable: {type(exc).__name__}") from exc
    result = ToolResult.model_validate(stored | {"repeated": repeated})
    # On a repeat nothing was sent: the label is whatever the first call set.
    log.info(json.dumps({"msg": tool, "idempotency_key": key, "batch_id": body.batch_id,
                         "label": None if repeated else label, "adapter": result.adapter, "repeated": repeated}))
    return result


async def set_price(idempotency_key: IdempotencyKey, batch_id: str, price: Price) -> ToolResult:
    """Set the shelf label of a batch. A repeated key changes nothing."""
    body = SetPriceIn(idempotency_key=idempotency_key, batch_id=batch_id, price=price)
    return await _act("set_price", body, body.price)


async def publish_bundle(
    idempotency_key: IdempotencyKey, batch_id: str, price: Price,
    bundle_price: float | None = None, items: list[str] | None = None,
) -> ToolResult:
    """Put a kit on the shelf: its at-risk item at `price`, the kit at `bundle_price`."""
    body = PublishBundleIn(idempotency_key=idempotency_key, batch_id=batch_id, price=price,
                           bundle_price=bundle_price, items=items or [])
    return await _act("publish_bundle", body, body.price)


async def revoke(idempotency_key: IdempotencyKey, batch_id: str, price: Price | None = None) -> ToolResult:
    """Take a price or kit down, putting `price` back on the label (None: the label stays)."""
    body = ShelfRevokeIn(idempotency_key=idempotency_key, batch_id=batch_id, price=price)
    return await _act("revoke", body, body.price)


TOOLS: dict[str, Callable] = {tool.__name__: tool for tool in (set_price, publish_bundle, revoke)}
