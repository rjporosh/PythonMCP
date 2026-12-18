# MCP Playground: Server → Inspector → AI Agent Host
Step-by-step guide for **MacBook M4 Pro (Apple Silicon, macOS)**.

You will:
1. Build an **MCP server** (a Notes app + calculator)
2. Test it with **MCP Inspector**
3. Build an **MCP Host** (AI agent + MCP client) that talks to your server

```
 ┌──────────────── MCP HOST (host/agent.py) ────────────────┐
 │  You ⇄ Claude (LLM)  ⇄  MCP Client ──stdio──►  MCP Server │
 └───────────────────────────────────────────────────(server/server.py)
```

---

## 0. Prerequisites (one time)

Open **Terminal** and run:

```bash
# Homebrew (skip if `brew --version` works)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# After install, Apple Silicon needs brew on PATH:
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
eval "$(/opt/homebrew/bin/brew shellenv)"

# Python manager (uv), and Node.js (the Inspector runs on Node)
brew install uv node
```

Verify (all should print versions, Node must be 22+ for the latest Inspector):

```bash
uv --version
node --version
npx --version
```

You also need an **Anthropic API key** (for Step 3 only): https://console.anthropic.com → API Keys.

---

## 1. Set up the project

```bash
cd ~/Projects            # or anywhere you like
# copy/unzip the mcp-playground folder here, then:
cd mcp-playground

uv sync                  # creates .venv and installs mcp, anthropic, python-dotenv
cp .env.example .env
open -e .env             # paste your ANTHROPIC_API_KEY, save
```

Project layout:

```
mcp-playground/
├── pyproject.toml
├── .env.example
├── guide.md
├── server/server.py      # Step 1: the MCP server
└── host/
    ├── smoke_test.py     # quick test with no API key
    └── agent.py          # Step 3: MCP host (agent + client)
```

---

## 2. Understand the MCP server (`server/server.py`)

It uses `FastMCP` and exposes the 3 MCP primitives:

| Primitive | What it is | In this project |
|---|---|---|
| **Tools** | Functions the model can call | `add_note`, `list_notes`, `search_notes`, `delete_note`, `calculate` |
| **Resources** | Read-only data | `notes://all` |
| **Prompts** | Reusable prompt templates | `summarize_notes` |

A tool is just a typed, documented Python function:

```python
@mcp.tool()
def add_note(title: str, content: str) -> str:
    """Create a new note with a title and content."""
```

The type hints become the JSON schema and the docstring becomes the description the LLM reads, so write good docstrings.

> ⚠️ **stdio rule:** the server talks over stdout. Never `print()` in the server. Log to **stderr** only (already configured).

Quick no-API sanity check:

```bash
uv run python host/smoke_test.py
```

You should see the 5 tools listed, a note created, `15.0` from the calculator, and the resource contents.

---

## 3. Test with MCP Inspector

The Inspector is a web UI that acts as a client so you can poke your server by hand.

### Option A: Python CLI wrapper (easiest)
```bash
uv run mcp dev server/server.py
```

### Option B: Official Inspector directly
```bash
npx @modelcontextprotocol/inspector uv run python server/server.py
```

The first run downloads the Inspector. Terminal prints a URL like
`http://localhost:6274/?MCP_PROXY_AUTH_TOKEN=...`. **Open that full URL** (with the token) in your browser. It often opens automatically.

In the UI:
1. Left sidebar: Transport = **STDIO**, then click **Connect**.
2. **Tools** tab → **List Tools** → click `add_note` → fill `title` and `content` → **Run Tool**.
3. Run `list_notes` and `search_notes` to see your note. Run `calculate` with `(12+8)*3/4` → `15.0`.
4. **Resources** tab → **List Resources** → `notes://all` → read it.
5. **Prompts** tab → **List Prompts** → `summarize_notes` → **Get Prompt**.
6. The **History / Server Notifications** panes show the raw JSON-RPC messages, which is great for learning the protocol.

Stop with `Ctrl+C` in Terminal.

Data is saved to `server/notes.json`. Delete it to reset.

---

## 4. Run the MCP Host (AI agent + MCP client)

```bash
uv run python host/agent.py
```

It starts your server as a subprocess, connects, lists the tools, and opens a chat:

```
Connected. Tools: ['add_note', 'list_notes', 'search_notes', 'delete_note', 'calculate']

you> Save a note titled "Ideas" saying "build an MCP server in Rust"
  [tool] add_note({'title': 'Ideas', 'content': 'build an MCP server in Rust'})
claude> Done, I saved note #1 "Ideas".

you> What's 15% of 2480, and do I have any notes about Rust?
  [tool] calculate({'expression': '2480 * 0.15'})
  [tool] search_notes({'query': 'Rust'})
claude> 15% of 2480 is 372. Yes: note #1 "Ideas" mentions Rust.
```

Type `quit` to exit.

### How the host works (`host/agent.py`)

1. `stdio_client` spawns `server/server.py` and gives read/write streams.
2. `ClientSession.initialize()` does the MCP handshake.
3. `session.list_tools()` discovers tools → converted to Claude's `tools` format (`inputSchema` → `input_schema`).
4. **Agent loop:** send the conversation to Claude. If `stop_reason == "tool_use"`, run each requested tool with `session.call_tool()`, append the `tool_result`, and ask Claude again. Stop when Claude answers with plain text.

Change the model with `ANTHROPIC_MODEL=...` in `.env`.

---

## 5. Troubleshooting (macOS)

| Problem | Fix |
|---|---|
| `command not found: uv` / `brew` | Run the `brew shellenv` lines in Step 0, then open a new Terminal tab |
| Inspector: "Proxy Authentication Required" | Open the **full URL with `MCP_PROXY_AUTH_TOKEN`** printed in Terminal |
| Port 6274/6277 already in use | Stop the old Inspector (`Ctrl+C`) or `lsof -i :6274` then `kill <PID>` |
| `ModuleNotFoundError: mcp.server.fastmcp` | You have mcp 2.x. Run `uv sync` (project pins `mcp<2`) |
| Server "Connection closed" immediately | A `print()` crept into the server, or an import error. Run `uv run python server/server.py` directly and read stderr |
| `ANTHROPIC_API_KEY` error | Check `.env` is in the project root and has no quotes/spaces |
| `401` / `404 model` error | Verify the key and set a valid `ANTHROPIC_MODEL` |

---

## 6. Ideas to extend

- Add a tool that calls a real API (weather, GitHub) with `httpx`.
- Add more servers: make the host connect to several `ClientSession`s and merge their tool lists (prefix names to avoid clashes).
- Switch transport to **Streamable HTTP**: `mcp.run(transport="streamable-http")` and use `streamablehttp_client` in the host.
- Use the server inside **Claude Desktop** by adding it to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "notes": {
      "command": "/opt/homebrew/bin/uv",
      "args": ["--directory", "/ABSOLUTE/PATH/mcp-playground", "run", "python", "server/server.py"]
    }
  }
}
```
