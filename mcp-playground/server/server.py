"""
Notes MCP server (stdio transport).

Exposes:
  - Tools:     add_note, list_notes, search_notes, delete_note, calculate
  - Resource:  notes://all  (all notes as JSON)
  - Prompt:    summarize_notes

IMPORTANT: with stdio transport, stdout is the protocol channel.
Never use print() here -- log to stderr instead.
"""
import ast
import json
import logging
import operator
import sys
from datetime import datetime, timezone
from pathlib import Path

from mcp.server.fastmcp import FastMCP

logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                    format="[notes-server] %(levelname)s %(message)s")
log = logging.getLogger(__name__)

mcp = FastMCP("notes-server")
NOTES_FILE = Path(__file__).parent / "notes.json"


def _load() -> list[dict]:
    if not NOTES_FILE.exists():
        return []
    return json.loads(NOTES_FILE.read_text())


def _save(notes: list[dict]) -> None:
    NOTES_FILE.write_text(json.dumps(notes, indent=2))


# ----------------------------- TOOLS -----------------------------
@mcp.tool()
def add_note(title: str, content: str) -> str:
    """Create a new note with a title and content. Returns the new note's id."""
    notes = _load()
    note_id = (max((n["id"] for n in notes), default=0)) + 1
    notes.append({
        "id": note_id,
        "title": title,
        "content": content,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    _save(notes)
    log.info("added note %s", note_id)
    return f"Note #{note_id} created: {title}"


@mcp.tool()
def list_notes() -> list[dict]:
    """List all saved notes (id, title, content, created_at)."""
    return _load()


@mcp.tool()
def search_notes(query: str) -> list[dict]:
    """Case-insensitive search of note titles and contents."""
    q = query.lower()
    return [n for n in _load()
            if q in n["title"].lower() or q in n["content"].lower()]


@mcp.tool()
def delete_note(note_id: int) -> str:
    """Delete a note by its numeric id."""
    notes = _load()
    remaining = [n for n in notes if n["id"] != note_id]
    if len(remaining) == len(notes):
        return f"No note with id {note_id}."
    _save(remaining)
    return f"Note #{note_id} deleted."


_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("Unsupported expression")


@mcp.tool()
def calculate(expression: str) -> str:
    """Safely evaluate a math expression, e.g. '(12 + 8) * 3 / 4'."""
    try:
        return str(_eval(ast.parse(expression, mode="eval").body))
    except Exception as e:
        return f"Error: {e}"


# ---------------------------- RESOURCE ---------------------------
@mcp.resource("notes://all")
def all_notes() -> str:
    """All notes as a JSON document."""
    return json.dumps(_load(), indent=2)


# ----------------------------- PROMPT ----------------------------
@mcp.prompt()
def summarize_notes(style: str = "bullet points") -> str:
    """Prompt template asking the model to summarize all notes."""
    return (f"Use the list_notes tool to read all my notes, then summarize "
            f"them as {style}. Group related notes together.")


if __name__ == "__main__":
    mcp.run(transport="stdio")
