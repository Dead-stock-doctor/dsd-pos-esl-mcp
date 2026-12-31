<!-- repo-header -->
# dsd-pos-esl-mcp

Part of Dead Stock Doctor: the whole system, its docs and how to run it are in [dead-stock-doctor/dsd-platform](https://github.com/dead-stock-doctor/dsd-platform).

**In short:**

- MCP server that applies approved prices to the till (POS) and electronic shelf labels (ESL).
- Only the orchestrator calls it, and only for approved actions.
- Idempotent: the same action twice changes the label once.
- Simulated adapters in this build.
- Owner: team-orchestration.

- **Owner:** Mohammad (B), team `@dead-stock-doctor/team-orchestration`
- **Port:** 8105
- **Image:** `ghcr.io/dead-stock-doctor/dsd-pos-esl-mcp:<git sha>` (and `:main`)

## Run

```sh
docker build -t dsd-pos-esl-mcp . && docker run --env-file .env -p 8105:8105 dsd-pos-esl-mcp
# or the whole system: see dsd-platform (make clone-all && make up)
```

## Test

```sh
uv sync
uv run ruff check .
uv run pytest -q
```

<!-- /repo-header -->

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
