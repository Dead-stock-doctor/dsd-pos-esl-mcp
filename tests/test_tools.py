import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError

from app import adapters, tools
from app.main import app, mcp
from app.settings import Settings
from dsd_contracts.api import EXECUTION_TOOL_INPUTS, POS_ESL_TOOLS

SIM = "http://sim.test"
KEY = "d1h9-milk-01-abc:milk-01:shelf:label"


@pytest.fixture
def simulator(monkeypatch):
    monkeypatch.setattr(tools, "adapter", adapters.SimulatorAdapter(tools.http, SIM))
    with respx.mock(assert_all_called=False) as mock:
        route = mock.post(f"{SIM}/labels").mock(
            side_effect=lambda req: httpx.Response(
                200, json={**json.loads(req.content), "updated_at": "2026-01-05T09:00:00Z"}))
        yield route


async def call(tool, args):
    async with Client(mcp) as client:
        return (await client.call_tool(tool, args)).structured_content


def test_health():
    body = TestClient(app).get("/health").json()
    assert body == {"service": "pos_esl_mcp", "status": "ok", "adapter": "simulator"}


async def test_tools_match_the_contract():
    async with Client(mcp) as client:
        listed = {t.name: t for t in await client.list_tools()}
    assert set(listed) == set(POS_ESL_TOOLS)
    for name, model in EXECUTION_TOOL_INPUTS["pos_esl_mcp"].items():
        assert set(listed[name].input_schema["properties"]) == set(model.model_fields), name
        assert listed[name].annotations.idempotent_hint and not listed[name].annotations.read_only_hint


async def test_set_price_changes_the_label_once(simulator):
    first = await call("set_price", {"idempotency_key": KEY, "batch_id": "milk-01", "price": 45.0})
    again = await call("set_price", {"idempotency_key": KEY, "batch_id": "milk-01", "price": 45.0})
    assert simulator.call_count == 1
    assert first["status"] == "done" and first["adapter"] == "simulator" and first["repeated"] is False
    assert first["detail"]["label"]["price"] == 45.0
    assert again["repeated"] is True and again["detail"] == first["detail"]


async def test_bundle_puts_its_item_price_on_the_label(simulator):
    result = await call("publish_bundle", {"idempotency_key": "r:milk-01:bundle:label", "batch_id": "milk-01",
                                           "price": 40.0, "bundle_price": 95.0, "items": ["MILK", "BREAD"]})
    assert result["status"] == "done"
    assert json.loads(simulator.calls[0].request.content) == {"batch_id": "milk-01", "price": 40.0}


async def test_revoke_without_a_price_leaves_the_label(simulator):
    result = await call("revoke", {"idempotency_key": "r:milk-01:shelf:revoke", "batch_id": "milk-01"})
    assert result["detail"] == {"label": None} and simulator.call_count == 0


@pytest.mark.parametrize("args", [
    {"idempotency_key": "not-a-key", "batch_id": "milk-01", "price": 45.0},
    {"idempotency_key": KEY, "batch_id": "milk-01", "price": 0},
])
async def test_bad_arguments_are_refused(simulator, args):
    with pytest.raises(ToolError):
        await call("set_price", args)
    assert simulator.call_count == 0


async def test_a_failed_call_can_be_retried(monkeypatch):
    monkeypatch.setattr(tools, "adapter", adapters.SimulatorAdapter(tools.http, SIM))
    with respx.mock() as mock:
        mock.post(f"{SIM}/labels").mock(side_effect=[
            httpx.Response(503),
            httpx.Response(200, json={"batch_id": "milk-01", "price": 45.0, "updated_at": "2026-01-05T09:00:00Z"}),
        ])
        with pytest.raises(ToolError, match="answered 503"):
            await call("set_price", {"idempotency_key": KEY, "batch_id": "milk-01", "price": 45.0})
        result = await call("set_price", {"idempotency_key": KEY, "batch_id": "milk-01", "price": 45.0})
    assert result["repeated"] is False and result["detail"]["label"]["price"] == 45.0


async def test_real_gateway_gets_the_action_with_its_key(monkeypatch):
    http = httpx.AsyncClient()
    real = adapters.choose(Settings(pos_esl_adapter="real", pos_esl_webhook_url="https://esl.test/hook",
                                    pos_esl_token="t0ken"), http)
    monkeypatch.setattr(tools, "adapter", real)
    with respx.mock() as mock:
        hook = mock.post("https://esl.test/hook").mock(return_value=httpx.Response(202))
        result = await call("set_price", {"idempotency_key": KEY, "batch_id": "milk-01", "price": 45.0})
    request = hook.calls[0].request
    assert result["adapter"] == "real" and result["detail"] == {"gateway_status": 202}
    assert request.headers["Idempotency-Key"] == KEY and request.headers["Authorization"] == "Bearer t0ken"
    assert json.loads(request.content)["action"] == "set_price"


def test_real_without_credentials_falls_back_to_the_simulator(caplog):
    chosen = adapters.choose(Settings(pos_esl_adapter="real", pos_esl_webhook_url=""), httpx.AsyncClient())
    assert chosen.name == "simulator" and "POS_ESL_WEBHOOK_URL is not set" in caplog.text
