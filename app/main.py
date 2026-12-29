"""pos_esl_mcp (B, :8105): shelf-label and till actions as MCP tools, served at /mcp (D59)."""
import logging

from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from dsd_common.metrics import instrument
from dsd_common.redis_client import init_redis

from .settings import settings
from .tools import TOOLS, adapter

SERVICE = "pos_esl_mcp"
# Writes, but a repeated key is a no-op, so a retry is safe.
ACTION = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True}

logging.basicConfig(level=settings.log_level, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
init_redis(settings.redis_url)

mcp = FastMCP(SERVICE)
for tool in TOOLS.values():
    mcp.tool(tool, annotations=ACTION)


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> JSONResponse:
    return JSONResponse({"service": SERVICE, "status": "ok", "adapter": adapter.name})


app = mcp.http_app()
instrument(app)  # D61
