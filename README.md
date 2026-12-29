# pos_esl_mcp

Shelf-label (ESL) and till actions as MCP tools (D59). The orchestrator sends every approved price through here.

- **Owner:** B
- **Port:** 8105

MCP endpoint `/mcp`, health check `GET /health` (names the adapter). Tools, all keyed by
`idempotency_key` = `run_id:batch_id:channel:step`:

| Tool | Does (simulator adapter) |
|---|---|
| `set_price(idempotency_key, batch_id, price)` | `POST /labels` on the simulator |
| `publish_bundle(idempotency_key, batch_id, price, bundle_price?, items)` | puts the kit item's `price` on the label |
| `revoke(idempotency_key, batch_id, price?)` | puts `price` back on the label; without one the label stays |

A repeated key does nothing and answers the first `ToolResult` with `repeated: true` (Redis, `dsd_common.once`).
A failed call frees its key so the caller can retry.

Settings: `SIMULATOR_URL`, `REDIS_URL`, `POS_ESL_ADAPTER` (`simulator` | `real`), `POS_ESL_WEBHOOK_URL`,
`POS_ESL_TOKEN`, `LOG_LEVEL`. `real` posts `{"action": tool, ...args}` with an `Idempotency-Key` header to the webhook,
and is used only when the URL is set; otherwise it falls back to the simulator and logs it. Test: `uv run pytest`
