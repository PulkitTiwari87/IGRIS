"""M0 throwaway: the test MCP server (8000) and test web app (8001) that IGRIS sits in front of."""

import sys

import uvicorn
from mcp import types
from mcp.server.lowlevel import Server
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route

# Deliberately awkward, so that a proxy which reshapes definitions is caught.
AWKWARD = {
    "name": "read_document",
    "title": "Read document ✓",
    "description": "Reads a document.\n\n  Keeps  spacing, ünïcode 漢字 and <b>markup</b>.",
    "inputSchema": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "$defs": {"range": {"type": "object", "properties": {"from": {"type": "integer", "minimum": 0}}}},
        "properties": {
            "name": {"type": "string", "default": None, "x-vendor": {"keep": [1, 2.5, None]}},
            "range": {"$ref": "#/$defs/range"},
        },
        "required": ["name"],
        "additionalProperties": False,
    },
    "outputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
    "annotations": {"readOnlyHint": True, "title": "Reader"},
    "_meta": {"example.com/owner": {"team": "docs"}},
}
SHOW_AUTH = {
    "name": "show_auth",
    "description": "Returns the credential this server received.",
    "inputSchema": {"type": "object"},
}


async def list_tools(ctx, params):
    return types.ListToolsResult(tools=[types.Tool.model_validate(t) for t in (AWKWARD, SHOW_AUTH)])


async def call_tool(ctx, params):
    if params.name == "show_auth":
        text = ctx.request.headers.get("authorization", "none")
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)])
    name = (params.arguments or {}).get("name")
    if name == "missing":
        return types.CallToolResult(content=[types.TextContent(type="text", text="not found")], is_error=True)
    text = f"contents of {name} ✓"
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)], structured_content={"text": text}
    )


def mcp_app():
    server = Server("test-mcp-server", on_list_tools=list_tools, on_call_tool=call_tool)
    return server.streamable_http_app(json_response=True, stateless_http=True)


async def home(request: Request):
    return PlainTextResponse("home page ✓", headers={"x-lab": "web"})


async def show_target(request: Request):
    return PlainTextResponse(request.scope["raw_path"] + b"?" + request.scope["query_string"])


async def echo(request: Request):
    body = (await request.body()).decode()
    return JSONResponse({"method": request.method, "query": request.url.query, "body": body}, status_code=201)


def web_app():
    return Starlette(routes=[Route("/", home), Route("/echo", echo, methods=["GET", "POST"]), Route("/{path:path}", show_target)])


if __name__ == "__main__":
    app, port = {"mcp": (mcp_app, 8000), "web": (web_app, 8001)}[sys.argv[1]]
    uvicorn.run(app(), host="127.0.0.1", port=port, log_level="warning")
