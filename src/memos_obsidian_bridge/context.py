from __future__ import annotations

from .db import MemoryStore, SearchHit
from .utils import clip


def build_context_pack(
    store: MemoryStore,
    query: str,
    *,
    limit: int = 8,
    max_chars: int = 6000,
) -> str:
    skill_hits = store.search(query, limit=3, kinds=["skill"])
    memory_hits = store.search(
        query,
        limit=limit,
        kinds=["obsidian_note", "trace", "policy", "world_model"],
    )

    lines: list[str] = [
        "# Local Memory Pack",
        "",
        f"Task: {query}",
        "Use this as compressed context. Verify live files before changing code or notes.",
    ]

    if skill_hits:
        lines.extend(["", "## Tier 1 Skills"])
        for hit in skill_hits:
            lines.extend(format_hit(hit, body_chars=520))

    if memory_hits:
        lines.extend(["", "## Tier 2 Memories"])
        for hit in memory_hits:
            candidate = lines + format_hit(hit, body_chars=520)
            if len("\n".join(candidate)) > max_chars:
                break
            lines = candidate

    if not skill_hits and not memory_hits:
        lines.extend(["", "No relevant local memories found."])

    packed = "\n".join(lines)
    return packed if len(packed) <= max_chars else packed[: max_chars - 1].rstrip() + "…"


def format_hit(hit: SearchHit, *, body_chars: int) -> list[str]:
    tags = ", ".join(hit.tags[:8])
    source = hit.source or hit.id
    snippet = clip(hit.summary or hit.snippet, body_chars)
    if hit.summary and hit.snippet and hit.snippet != hit.summary:
        snippet = clip(f"{hit.summary} | {hit.snippet}", body_chars)
    return [
        f"- [{hit.kind}:{hit.id}] {hit.title} (score={hit.score:.3f})",
        f"  source: {source}",
        f"  tags: {tags}",
        f"  note: {snippet}",
    ]

