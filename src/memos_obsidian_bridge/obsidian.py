from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .db import MemoryStore
from .text import make_summary
from .utils import parse_tags, stable_id

SKIP_DIRS = {".obsidian", ".git", ".trash", "node_modules", "__pycache__"}


@dataclass(frozen=True)
class IngestStats:
    scanned: int = 0
    indexed: int = 0
    skipped: int = 0
    errors: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "scanned": self.scanned,
            "indexed": self.indexed,
            "skipped": self.skipped,
            "errors": self.errors,
        }


def iter_markdown(vault: Path) -> list[Path]:
    files: list[Path] = []
    for path in vault.rglob("*.md"):
        if any(part in SKIP_DIRS or part.startswith(".") for part in path.relative_to(vault).parts[:-1]):
            continue
        files.append(path)
    return files


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, flags=re.S)
    if not match:
        return {}, text
    raw = match.group(1)
    body = text[match.end() :]
    data: dict[str, Any] = {}
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            items = [item.strip().strip("\"'") for item in value[1:-1].split(",") if item.strip()]
            data[key] = items
        else:
            data[key] = value.strip("\"'")
    return data, body


def frontmatter_tags(value: Any) -> list[str]:
    if isinstance(value, list):
        return parse_tags([str(item) for item in value])
    if isinstance(value, str):
        if value.startswith("[") and value.endswith("]"):
            return parse_tags(value[1:-1])
        return parse_tags(value.replace(" ", ","))
    return []


def ingest_obsidian(
    store: MemoryStore,
    vault: Path,
    *,
    max_bytes: int = 1_200_000,
    dry_run: bool = False,
    replace_vault: bool = False,
) -> IngestStats:
    scanned = indexed = skipped = errors = 0
    vault = vault.resolve()
    if replace_vault and not dry_run:
        store.delete_source_prefix(str(vault))
    for path in iter_markdown(vault):
        scanned += 1
        try:
            if path.stat().st_size > max_bytes:
                skipped += 1
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            frontmatter, body = parse_frontmatter(text)
            rel = path.relative_to(vault).as_posix()
            folder = rel.split("/", 1)[0] if "/" in rel else "root"
            title = str(frontmatter.get("title") or path.stem)
            summary = str(frontmatter.get("summary") or make_summary(body))
            note_type = str(frontmatter.get("type") or "")
            tags = ["obsidian", f"folder:{folder}"]
            tags.extend(frontmatter_tags(frontmatter.get("tags")))
            if note_type:
                tags.append(f"type:{note_type}")
            memory_id = stable_id("obsidian", f"{vault.as_posix()}::{rel.lower()}")
            if not dry_run:
                store.upsert_memory(
                    kind="obsidian_note",
                    title=title,
                    summary=summary,
                    body=body,
                    source=str(path),
                    source_type="obsidian",
                    tags=tags,
                    memory_id=memory_id,
                    confidence=0.95,
                )
            indexed += 1
        except OSError:
            errors += 1
    return IngestStats(scanned=scanned, indexed=indexed, skipped=skipped, errors=errors)
