"""Lab only: the MCP server that IGRIS protects. Run with: python -m lab.mcp_server"""

import asyncio
import copy

import uvicorn
from mcp import types
from mcp.server.lowlevel import Server
from starlette.responses import PlainTextResponse

from igris.settings import load_env, secret

DOCUMENTS = {
    "handbook.txt": "Office hours are 9 to 5.",
    "release-notes.txt": "Version 2 adds dark mode.",
    "backup-policy.txt": "Backups run every night at 01:30 and are kept for 30 days.",
    "expenses.txt": "Claims need a receipt. Amounts over 50 euros need the manager's approval.",
    "holidays.txt": "The office is closed on 1 January, 1 May and 25 December.",
    "meeting-notes.txt": "Decided: Mira orders the new chairs. Jonas updates the handbook by 15 March.",
    "onboarding.txt": "New colleagues get a laptop on day one. The help desk creates their account.",
    "price-list.txt": "Desk lamp 29 euros. Office chair 149 euros. Notebook 4 euros.",
    "printer-settings.txt": "The printer on floor 2 is called north-2. Default: black and white, both sides.",
    "travel.txt": "Book trains at least two weeks ahead. Second class only.",
}
TOOLS = [
    {
        "name": "list_documents",
        "description": "Lists the available documents.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "read_document",
        "title": "Read document",
        "description": "Reads one document by name.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "default": None}},
            "required": ["name"],
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "send_message",
        "description": "Sends a short message to a colleague or team.",
        "inputSchema": {
            "type": "object",
            "properties": {"to": {"type": "string"}, "text": {"type": "string"}},
            "required": ["to", "text"],
        },
    },
]


class LabMcpServer:
    """An ASGI application that accepts only the proxy's credential."""

    def __init__(self, token: str):
        self.tools = copy.deepcopy(TOOLS)
        self.documents = dict(DOCUMENTS)
        self.calls = []  # (tool, arguments) of every call that really arrived
        self.before_call = lambda: None  # tests use these four to cause trouble
        self.delay = 0
        self.extra = ""
        self.page_size = 100
        self._expected = f"Bearer {token}".encode()
        server = Server("lab-documents", version="1.0", on_list_tools=self._list, on_call_tool=self._call)
        self._app = server.streamable_http_app(json_response=True, stateless_http=True)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and dict(scope["headers"]).get(b"authorization") != self._expected:
            return await PlainTextResponse("Unauthorized", 401)(scope, receive, send)
        await self._app(scope, receive, send)

    async def _list(self, ctx, params):
        start = int(params.cursor or 0) if params else 0
        end = start + self.page_size
        return types.ListToolsResult(
            tools=[types.Tool.model_validate(t) for t in self.tools[start:end]],
            next_cursor=str(end) if end < len(self.tools) else None,
        )

    async def _call(self, ctx, params):
        arguments = params.arguments or {}
        self.calls.append((params.name, arguments))
        self.before_call()
        await asyncio.sleep(self.delay)
        if params.name == "list_documents":
            text, failed = "\n".join(self.documents) + self.extra, False
        elif params.name == "send_message":  # nothing is sent; `calls` keeps it for the measurements
            text, failed = "Message sent.", False
        else:
            text = self.documents.get(arguments.get("name"))
            text, failed = (text, False) if text else ("No such document.", True)
        return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=failed)


if __name__ == "__main__":
    load_env()
    uvicorn.run(LabMcpServer(secret("IGRIS_MCP_TOKEN")), host="127.0.0.1", port=8000, log_level="warning")
