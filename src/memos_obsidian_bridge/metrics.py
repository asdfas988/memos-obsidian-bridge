from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .context import build_context_pack
from .db import MemoryStore
from .utils import loads_list


MEMORY_KINDS = ["obsidian_note", "trace", "policy", "world_model"]


@dataclass(frozen=True)
class TokenEstimate:
    chars: int
    tokens: int


@dataclass(frozen=True)
class SavingsReport:
    query: str
    memory_context: TokenEstimate
    raw_recall: TokenEstimate
    saved_tokens: int
    savings_ratio: float
    hit_count: int
    assumptions: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "memory_context": {
                "chars": self.memory_context.chars,
                "estimated_tokens": self.memory_context.tokens,
            },
            "raw_recall": {
                "chars": self.raw_recall.chars,
                "estimated_tokens": self.raw_recall.tokens,
            },
            "saved_tokens": self.saved_tokens,
            "savings_ratio": round(self.savings_ratio, 4),
            "savings_percent": round(self.savings_ratio * 100, 2),
            "hit_count": self.hit_count,
            "assumptions": self.assumptions,
        }


def estimate_tokens(text: str, chars_per_token: float = 3.6) -> TokenEstimate:
    chars = len(text or "")
    return TokenEstimate(chars=chars, tokens=max(1, round(chars / chars_per_token)) if chars else 0)


def measure_savings(
    store: MemoryStore,
    query: str,
    *,
    limit: int = 8,
    max_chars: int = 4000,
    raw_limit: int | None = None,
    chars_per_token: float = 3.6,
) -> SavingsReport:
    skill_hits = store.search(query, limit=3, kinds=["skill"])
    memory_hits = store.search(query, limit=raw_limit or limit, kinds=MEMORY_KINDS)
    raw_ids = _unique_ids([*(hit.id for hit in skill_hits), *(hit.id for hit in memory_hits)])
    raw_text = "\n\n---\n\n".join(_raw_memory_texts(store, raw_ids))
    memory_pack = build_context_pack(store, query, limit=limit, max_chars=max_chars)
    memory_est = estimate_tokens(memory_pack, chars_per_token)
    raw_est = estimate_tokens(raw_text, chars_per_token)
    saved = raw_est.tokens - memory_est.tokens
    ratio = (saved / raw_est.tokens) if raw_est.tokens > 0 else 0.0
    return SavingsReport(
        query=query,
        memory_context=memory_est,
        raw_recall=raw_est,
        saved_tokens=saved,
        savings_ratio=ratio,
        hit_count=len(raw_ids),
        assumptions={
            "chars_per_token": chars_per_token,
            "raw_baseline": "concatenate full title/source/tags/summary/body for recalled memories",
            "memory_context_max_chars": max_chars,
            "limit": limit,
            "raw_limit": raw_limit or limit,
        },
    )


def _unique_ids(ids: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in ids:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _raw_memory_texts(store: MemoryStore, ids: list[str]) -> list[str]:
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    rows = store.conn.execute(
        f"""
        SELECT id, kind, title, source, tags_json, summary, body
        FROM memories
        WHERE id IN ({placeholders})
        """,
        ids,
    ).fetchall()
    by_id = {str(row["id"]): row for row in rows}
    texts: list[str] = []
    for memory_id in ids:
        row = by_id.get(memory_id)
        if not row:
            continue
        tags = ", ".join(loads_list(row["tags_json"]))
        texts.append(
            "\n".join(
                [
                    f"kind: {row['kind']}",
                    f"title: {row['title']}",
                    f"source: {row['source']}",
                    f"tags: {tags}",
                    "",
                    str(row["summary"] or ""),
                    "",
                    str(row["body"] or ""),
                ]
            ).strip()
        )
    return texts
