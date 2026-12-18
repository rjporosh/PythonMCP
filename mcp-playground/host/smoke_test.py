"""No-API-key test: acts as a bare MCP client and exercises the server."""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parent.parent / "server" / "server.py"


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            print("tools:", [t.name for t in (await s.list_tools()).tools])
            print(await s.call_tool("add_note", {"title": "Test", "content": "hello MCP"}))
            print(await s.call_tool("calculate", {"expression": "(12+8)*3/4"}))
            res = await s.read_resource("notes://all")
            print("resource:", json.loads(res.contents[0].text))
            print("prompts:", [p.name for p in (await s.list_prompts()).prompts])


asyncio.run(main())
