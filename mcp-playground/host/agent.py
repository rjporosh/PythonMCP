"""
MCP Host = AI agent (Claude) + MCP client.

Flow:
  1. Spawn server/server.py as a subprocess (stdio) and connect via MCP client.
  2. Discover its tools and hand them to Claude.
  3. Agent loop: Claude asks for tool calls -> we forward them to the MCP
     server -> feed results back -> repeat until Claude gives a final answer.
"""
import asyncio
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path

from anthropic import AsyncAnthropic
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
SERVER_SCRIPT = ROOT / "server" / "server.py"
MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
SYSTEM = ("You are a helpful assistant with access to a notes app and a "
          "calculator via tools. Use tools whenever they help. Be concise.")


class MCPHost:
    def __init__(self) -> None:
        self.stack = AsyncExitStack()
        self.session: ClientSession | None = None
        self.llm = AsyncAnthropic()  # reads ANTHROPIC_API_KEY
        self.tools: list[dict] = []

    async def connect(self, server_script: Path = SERVER_SCRIPT) -> None:
        params = StdioServerParameters(
            command=sys.executable,  # same venv python
            args=[str(server_script)],
        )
        read, write = await self.stack.enter_async_context(stdio_client(params))
        self.session = await self.stack.enter_async_context(
            ClientSession(read, write))
        await self.session.initialize()

        listed = await self.session.list_tools()
        self.tools = [{
            "name": t.name,
            "description": t.description or "",
            "input_schema": t.inputSchema,
        } for t in listed.tools]
        print(f"Connected. Tools: {[t['name'] for t in self.tools]}\n")

    async def ask(self, history: list[dict]) -> str:
        """Run the agent loop for the latest user message in `history`."""
        assert self.session
        while True:
            resp = await self.llm.messages.create(
                model=MODEL, max_tokens=1024, system=SYSTEM,
                tools=self.tools, messages=history)
            history.append({"role": "assistant", "content": resp.content})

            if resp.stop_reason != "tool_use":
                return "".join(b.text for b in resp.content if b.type == "text")

            results = []
            for block in resp.content:
                if block.type != "tool_use":
                    continue
                print(f"  [tool] {block.name}({block.input})")
                out = await self.session.call_tool(block.name, block.input)
                text = "\n".join(c.text for c in out.content
                                 if getattr(c, "type", "") == "text")
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": text or "(no output)",
                    "is_error": bool(out.isError),
                })
            history.append({"role": "user", "content": results})

    async def chat(self) -> None:
        history: list[dict] = []
        print("Chat started. Type 'quit' to exit.\n")
        while True:
            try:
                user = await asyncio.to_thread(input, "you> ")
            except (EOFError, KeyboardInterrupt):
                break
            if user.strip().lower() in {"quit", "exit"}:
                break
            if not user.strip():
                continue
            history.append({"role": "user", "content": user})
            print(f"\nclaude> {await self.ask(history)}\n")

    async def close(self) -> None:
        await self.stack.aclose()


async def main() -> None:
    if not os.getenv("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY in .env first (see .env.example).")
    host = MCPHost()
    try:
        await host.connect()
        await host.chat()
    finally:
        await host.close()


if __name__ == "__main__":
    asyncio.run(main())
