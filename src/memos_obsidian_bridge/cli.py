from __future__ import annotations

import argparse
import json
import sys

from .config import load_settings
from .context import build_context_pack
from .db import MemoryStore
from .mcp import McpServer
from .obsidian import ingest_obsidian
from .utils import parse_tags


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="memos-memory")
    add_runtime_options(parser)
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="Create or migrate the local memory database")
    add_runtime_options(init, suppress=True)

    ingest = sub.add_parser("ingest-obsidian", help="Index Markdown notes from Obsidian")
    add_runtime_options(ingest, suppress=True)
    ingest.add_argument("--max-bytes", type=int, default=1_200_000)
    ingest.add_argument("--dry-run", action="store_true")
    ingest.add_argument("--replace-vault", action="store_true", help="Remove old index rows for this vault before ingesting")

    add = sub.add_parser("add", help="Add a generic memory item")
    add_runtime_options(add, suppress=True)
    add.add_argument("--kind", default="trace", choices=["trace", "policy", "world_model", "note", "memory"])
    add.add_argument("--title", required=True)
    add.add_argument("--summary", default="")
    add.add_argument("--body", help="Body text. Reads stdin when omitted.")
    add.add_argument("--tags", default="")
    add.add_argument("--source", default="")

    search = sub.add_parser("search", help="Search memory")
    add_runtime_options(search, suppress=True)
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=None)
    search.add_argument("--kind", action="append", dest="kinds")
    search.add_argument("--tags", default="")
    search.add_argument("--json", action="store_true")

    context = sub.add_parser("context", help="Build a compressed context pack")
    add_runtime_options(context, suppress=True)
    context.add_argument("query")
    context.add_argument("--limit", type=int, default=None)
    context.add_argument("--max-chars", type=int, default=None)

    skill = sub.add_parser("add-skill", help="Add or update a reusable skill")
    add_runtime_options(skill, suppress=True)
    skill.add_argument("--name", required=True)
    skill.add_argument("--trigger", required=True)
    skill.add_argument("--procedure", required=True)
    skill.add_argument("--verification", default="")
    skill.add_argument("--tags", default="")
    skill.add_argument("--support", type=int, default=1)
    skill.add_argument("--gain", type=float, default=0.0)

    stats = sub.add_parser("stats", help="Print database statistics")
    add_runtime_options(stats, suppress=True)
    doctor = sub.add_parser("doctor", help="Check local configuration")
    add_runtime_options(doctor, suppress=True)
    mcp = sub.add_parser("mcp", help="Run stdio MCP server")
    add_runtime_options(mcp, suppress=True)
    return parser


def add_runtime_options(parser: argparse.ArgumentParser, *, suppress: bool = False) -> None:
    default = argparse.SUPPRESS if suppress else None
    parser.add_argument("--config", default=default, help="JSON config path")
    parser.add_argument("--db", default=default, help="SQLite database path")
    parser.add_argument("--vault", default=default, help="Obsidian vault path")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = load_settings(config_path=args.config, db_path=args.db, vault_path=args.vault)
    store = MemoryStore(settings.db_path)
    try:
        if args.command == "init":
            store.initialize()
            print(f"initialized: {settings.db_path}")
            return 0
        if args.command == "ingest-obsidian":
            require_vault(settings.vault_path)
            stats = ingest_obsidian(
                store,
                settings.vault_path,
                max_bytes=args.max_bytes,
                dry_run=args.dry_run,
                replace_vault=args.replace_vault,
            )
            print(json.dumps(stats.as_dict(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "add":
            body = args.body if args.body is not None else sys.stdin.read()
            memory_id = store.upsert_memory(
                kind=args.kind,
                title=args.title,
                summary=args.summary,
                body=body,
                source=args.source,
                tags=parse_tags(args.tags),
            )
            print(memory_id)
            return 0
        if args.command == "search":
            hits = store.search(
                args.query,
                limit=args.limit or settings.default_limit,
                kinds=args.kinds,
                tags=parse_tags(args.tags),
            )
            if args.json:
                print(json.dumps([hit.as_dict() for hit in hits], ensure_ascii=False, indent=2))
            else:
                for i, hit in enumerate(hits, start=1):
                    print(f"{i}. [{hit.kind}:{hit.id}] {hit.title} score={hit.score:.3f}")
                    print(f"   source: {hit.source}")
                    print(f"   {hit.snippet}")
            return 0
        if args.command == "context":
            print(
                build_context_pack(
                    store,
                    args.query,
                    limit=args.limit or settings.default_limit,
                    max_chars=args.max_chars or settings.context_max_chars,
                )
            )
            return 0
        if args.command == "add-skill":
            skill_id = store.add_skill(
                name=args.name,
                trigger=args.trigger,
                procedure=args.procedure,
                verification=args.verification,
                tags=parse_tags(args.tags),
                support=args.support,
                gain=args.gain,
            )
            print(skill_id)
            return 0
        if args.command == "stats":
            print(json.dumps(store.stats(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "doctor":
            store.initialize()
            print(f"db: {settings.db_path}")
            print(f"db_exists: {settings.db_path.exists()}")
            print(f"vault: {settings.vault_path or '(not configured)'}")
            print(f"vault_exists: {bool(settings.vault_path and settings.vault_path.exists())}")
            print(json.dumps(store.stats(), ensure_ascii=False, indent=2))
            return 0
        if args.command == "mcp":
            store.initialize()
            McpServer(store, settings.vault_path).serve()
            return 0
    finally:
        store.close()
    return 1


def require_vault(vault_path) -> None:
    if not vault_path or not vault_path.exists():
        raise SystemExit("Obsidian vault not found. Pass --vault or set MEMOS_VAULT.")


if __name__ == "__main__":
    raise SystemExit(main())
