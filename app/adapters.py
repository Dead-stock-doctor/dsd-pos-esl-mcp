"""Where a shelf action goes: the simulator's labels, or a real POS/ESL gateway (a webhook)."""
import logging
from typing import Any, Protocol

import httpx

from dsd_contracts.api import LabelIn

from .settings import Settings

log = logging.getLogger("pos_esl_mcp")


class Adapter(Protocol):
    name: str

    async def apply(self, tool: str, args: dict[str, Any], label: float | None) -> dict[str, Any]: ...


class SimulatorAdapter:
    """Today's simulator has one thing on the shelf per batch: its label. A kit sells at its item's price."""

    name = "simulator"

    def __init__(self, http: httpx.AsyncClient, url: str) -> None:
        self._http, self._url = http, url.rstrip("/")

    async def apply(self, tool: str, args: dict[str, Any], label: float | None) -> dict[str, Any]:
        if label is None:
            return {"label": None}
        response = await self._http.post(f"{self._url}/labels",
                                         json=LabelIn(batch_id=args["batch_id"], price=label).model_dump())
        response.raise_for_status()
        return {"label": response.json()}


class WebhookAdapter:
    """A POS/ESL gateway that takes one JSON message per action, keyed for its own de-duplication."""

    name = "real"

    def __init__(self, http: httpx.AsyncClient, url: str, token: str) -> None:
        self._http, self._url, self._token = http, url, token

    async def apply(self, tool: str, args: dict[str, Any], label: float | None) -> dict[str, Any]:
        headers = {"Idempotency-Key": args["idempotency_key"]}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        response = await self._http.post(self._url, json={"action": tool, **args}, headers=headers)
        response.raise_for_status()
        return {"gateway_status": response.status_code}


def choose(settings: Settings, http: httpx.AsyncClient) -> Adapter:
    if settings.pos_esl_adapter == "real":
        if settings.pos_esl_webhook_url:
            return WebhookAdapter(http, settings.pos_esl_webhook_url, settings.pos_esl_token)
        log.warning("POS_ESL_ADAPTER=real but POS_ESL_WEBHOOK_URL is not set: using the simulator")
    return SimulatorAdapter(http, settings.simulator_url)
