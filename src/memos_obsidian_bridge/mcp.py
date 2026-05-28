from __future__ import annotations

import json
import sys
from typing import Any, BinaryIO

from .agent_memory import evolve_agent_memory, sync_agent_memory, write_trace
from .context import build_context_pack
from .db import MemoryStore
from .metrics import measure_savings
from .obsidian import ingest_obsidian


TOOLS = [
    {
        "name": "memory_search",
        "description": "Search the local MemOS-style memory store.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_context",
        "description": "Build a compressed memory pack for a task.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                "max_chars": {"type": "integer", "minimum": 1000, "maximum": 20000},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_add",
        "description": "Add a durable trace, policy, world model, or general memory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string"},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "summary": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["kind", "title", "body"],
        },
    },
    {
        "name": "memory_measure_savings",
        "description": "Estimate token savings from compressed memory context versus raw recalled memory text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                "raw_limit": {"type": "integer", "minimum": 1, "maximum": 50},
                "max_chars": {"type": "integer", "minimum": 1000, "maximum": 20000},
                "chars_per_token": {"type": "number", "minimum": 0.5, "maximum": 8.0},
            },
            "required": ["query"],
        },
    },
    {
        "name": "skill_add",
        "description": "Add or update a reusable skill.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "trigger": {"type": "string"},
                "procedure": {"type": "string"},
                "verification": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["name", "trigger", "procedure"],
        },
    },
    {
        "name": "obsidian_ingest",
        "description": "Index Markdown notes from the configured Obsidian vault.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "memory_capture_task",
        "description": "Write a completed task trace into the configured AgentMemory vault and SQLite memory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string"},
                "agent": {"type": "string"},
                "outcome": {"type": "string", "enum": ["success", "partial", "failed"]},
                "problem": {"type": "string"},
                "action": {"type": "string"},
                "result": {"type": "string"},
                "verification": {"type": "string"},
                "lessons": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "sync": {"type": "boolean"},
            },
            "required": ["task"],
        },
    },
    {
        "name": "memory_evolve",
        "description": "Induce policies and candidate skills from accumulated AgentMemory traces.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_support": {"type": "integer", "minimum": 1, "maximum": 20},
                "skill_support": {"type": "integer", "minimum": 1, "maximum": 20},
                "sync": {"type": "boolean"},
            },
        },
    },
    {
        "name": "memory_sync_agent_memory",
        "description": "Re-index the configured AgentMemory vault.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


class McpServer:
    def __init__(self, store: MemoryStore, vault_path=None):
        self.store = store
        self.vault_path = vault_path

    def serve(self) -> None:
        stdin = sys.stdin.buffer
        stdout = sys.stdout.buffer
        while True:
            message = read_message(stdin)
            if message is None:
                break
            response = self.handle(message)
            if response is not None:
                write_message(stdout, response)

    def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        request_id = message.get("id")
        if method == "notifications/initialized":
            return None
        try:
            if method == "initialize":
                return result(
                    request_id,
                    {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "memos-obsidian-bridge", "version": "0.1.0"},
                    },
                )
            if method == "ping":
                return result(request_id, {})
            if method == "tools/list":
                return result(request_id, {"tools": TOOLS})
            if method == "tools/call":
                params = message.get("params") or {}
                return result(request_id, self.call_tool(params.get("name"), params.get("arguments") or {}))
            return error(request_id, -32601, f"Unknown method: {method}")
        except Exception as exc:  # noqa: BLE001 - MCP must return protocol errors.
            return error(request_id, -32000, str(exc))

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "memory_search":
            hits = self.store.search(str(args["query"]), limit=int(args.get("limit") or 8))
            text = json.dumps([hit.as_dict() for hit in hits], ensure_ascii=False, indent=2)
            return tool_text(text)
        if name == "memory_context":
            text = build_context_pack(
                self.store,
                str(args["query"]),
                limit=int(args.get("limit") or 8),
                max_chars=int(args.get("max_chars") or 6000),
            )
            return tool_text(text)
        if name == "memory_add":
            memory_id = self.store.upsert_memory(
                kind=str(args["kind"]),
                title=str(args["title"]),
                body=str(args["body"]),
                summary=str(args.get("summary") or ""),
                tags=args.get("tags") or [],
            )
            return tool_text(f"Stored memory {memory_id}")
        if name == "memory_measure_savings":
            report = measure_savings(
                self.store,
                str(args["query"]),
                limit=int(args.get("limit") or 8),
                raw_limit=int(args["raw_limit"]) if args.get("raw_limit") else None,
                max_chars=int(args.get("max_chars") or 6000),
                chars_per_token=float(args.get("chars_per_token") or 3.6),
            )
            return tool_text(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
        if name == "skill_add":
            skill_id = self.store.add_skill(
                name=str(args["name"]),
                trigger=str(args["trigger"]),
                procedure=str(args["procedure"]),
                verification=str(args.get("verification") or ""),
                tags=args.get("tags") or [],
            )
            return tool_text(f"Stored skill {skill_id}")
        if name == "obsidian_ingest":
            if not self.vault_path:
                raise ValueError("No vault path configured")
            stats = ingest_obsidian(self.store, self.vault_path)
            return tool_text(json.dumps(stats.as_dict(), ensure_ascii=False, indent=2))
        if name == "memory_capture_task":
            if not self.vault_path:
                raise ValueError("No AgentMemory vault path configured")
            written = write_trace(
                self.store,
                self.vault_path,
                task=str(args["task"]),
                agent=str(args.get("agent") or "agent"),
                outcome=str(args.get("outcome") or "success"),
                problem=str(args.get("problem") or ""),
                action=str(args.get("action") or ""),
                result=str(args.get("result") or ""),
                verification=str(args.get("verification") or ""),
                lessons=str(args.get("lessons") or ""),
                tags=args.get("tags") or [],
                source="mcp",
            )
            sync_stats = sync_agent_memory(self.store, self.vault_path) if args.get("sync") else None
            return tool_text(
                json.dumps(
                    {"path": str(written.path), "memory_id": written.memory_id, "sync": sync_stats},
                    ensure_ascii=False,
                    indent=2,
                )
            )
        if name == "memory_evolve":
            if not self.vault_path:
                raise ValueError("No AgentMemory vault path configured")
            evolved = evolve_agent_memory(
                self.store,
                self.vault_path,
                min_support=int(args.get("min_support") or 2),
                skill_support=int(args.get("skill_support") or 3),
            )
            payload = evolved.as_dict()
            payload["sync"] = sync_agent_memory(self.store, self.vault_path) if args.get("sync") else None
            return tool_text(json.dumps(payload, ensure_ascii=False, indent=2))
        if name == "memory_sync_agent_memory":
            if not self.vault_path:
                raise ValueError("No AgentMemory vault path configured")
            return tool_text(json.dumps(sync_agent_memory(self.store, self.vault_path), ensure_ascii=False, indent=2))
        raise ValueError(f"Unknown tool: {name}")


def result(request_id: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": payload}


def error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def tool_text(text: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": False}


def read_message(stdin: BinaryIO) -> dict[str, Any] | None:
    first = stdin.readline()
    if not first:
        return None
    stripped = first.strip()
    if stripped.startswith(b"{"):
        return json.loads(stripped.decode("utf-8"))
    headers: dict[str, str] = {}
    line = first
    while line.strip():
        if b":" in line:
            key, value = line.decode("ascii", errors="ignore").split(":", 1)
            headers[key.lower()] = value.strip()
        line = stdin.readline()
        if not line:
            return None
    length = int(headers.get("content-length", "0"))
    if length <= 0:
        return None
    body = stdin.read(length)
    return json.loads(body.decode("utf-8"))


def write_message(stdout: BinaryIO, message: dict[str, Any]) -> None:
    body = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    stdout.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii"))
    stdout.write(body)
    stdout.flush()
