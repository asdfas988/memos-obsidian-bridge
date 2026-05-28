from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .utils import resolve_path


@dataclass(frozen=True)
class Settings:
    db_path: Path
    vault_path: Path | None = None
    default_limit: int = 8
    context_max_chars: int = 6000


def find_default_vault() -> Path | None:
    candidates = [
        Path.home() / "AgentMemory",
        Path.home() / "Documents" / "Obsidian",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def load_settings(
    *,
    config_path: str | None = None,
    db_path: str | None = None,
    vault_path: str | None = None,
    default_limit: int | None = None,
    context_max_chars: int | None = None,
) -> Settings:
    config_base = Path.cwd()
    data: dict[str, object] = {}
    if config_path:
        config_file = Path(config_path).expanduser().resolve()
        config_base = config_file.parent
        with config_file.open("r", encoding="utf-8") as fh:
            data = json.load(fh)

    env_db = os.environ.get("MEMOS_DB")
    env_vault = os.environ.get("MEMOS_VAULT")

    raw_db = db_path or env_db or str(data.get("db_path") or ".memoryos/memory.db")
    raw_vault = vault_path or env_vault or data.get("vault_path")

    resolved_db = resolve_path(str(raw_db), config_base)
    assert resolved_db is not None

    resolved_vault = resolve_path(str(raw_vault), config_base) if raw_vault else find_default_vault()
    return Settings(
        db_path=resolved_db,
        vault_path=resolved_vault,
        default_limit=int(default_limit or data.get("default_limit") or 8),
        context_max_chars=int(context_max_chars or data.get("context_max_chars") or 6000),
    )
