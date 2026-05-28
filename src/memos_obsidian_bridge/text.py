from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Iterable

TOKEN_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_\-]{1,}|[\u4e00-\u9fff]")
CJK_RE = re.compile(r"^[\u4e00-\u9fff]$")


def tokenize(text: str, max_tokens: int = 4096) -> list[str]:
    tokens: list[str] = []
    cjk_run: list[str] = []

    def flush_cjk() -> None:
        if not cjk_run:
            return
        if len(cjk_run) == 1:
            tokens.append(cjk_run[0])
        else:
            tokens.extend("".join(cjk_run[i : i + 2]) for i in range(len(cjk_run) - 1))
            if len(cjk_run) >= 3:
                tokens.extend("".join(cjk_run[i : i + 3]) for i in range(len(cjk_run) - 2))
        cjk_run.clear()

    for match in TOKEN_RE.finditer(text or ""):
        item = match.group(0).lower()
        if CJK_RE.match(item):
            cjk_run.append(item)
        else:
            flush_cjk()
            tokens.append(item)
        if len(tokens) >= max_tokens:
            break
    flush_cjk()
    return tokens[:max_tokens]


def token_counter(text: str) -> Counter[str]:
    return Counter(tokenize(text))


def sparse_hash_vector(text: str, dim: int = 2048) -> dict[str, float]:
    counts: dict[int, float] = {}
    for token, count in token_counter(text).items():
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if digest[4] & 1 else -1.0
        counts[index] = counts.get(index, 0.0) + sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(value * value for value in counts.values()))
    if norm == 0:
        return {}
    return {str(index): value / norm for index, value in counts.items() if value}


def cosine_sparse(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    return sum(value * b.get(key, 0.0) for key, value in a.items())


def lexical_overlap(query_tokens: Iterable[str], doc_tokens: Iterable[str]) -> float:
    q = Counter(query_tokens)
    d = Counter(doc_tokens)
    if not q or not d:
        return 0.0
    overlap = sum(min(q[token], d[token]) for token in q.keys() & d.keys())
    return overlap / math.sqrt(sum(q.values()) * sum(d.values()))


def make_summary(text: str, max_chars: int = 320) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= max_chars:
        return clean
    stop = clean.rfind("。", 0, max_chars)
    if stop < max_chars * 0.45:
        stop = clean.rfind(".", 0, max_chars)
    if stop < max_chars * 0.45:
        stop = max_chars
    return clean[:stop].rstrip(" ,，。.") + "…"


def make_snippet(text: str, query: str, max_chars: int = 420) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= max_chars:
        return clean
    terms = tokenize(query, max_tokens=24)
    lowered = clean.lower()
    positions = [lowered.find(term.lower()) for term in terms if len(term) >= 2]
    positions = [pos for pos in positions if pos >= 0]
    if not positions:
        return make_summary(clean, max_chars)
    center = min(positions)
    start = max(0, center - max_chars // 3)
    end = min(len(clean), start + max_chars)
    prefix = "…" if start else ""
    suffix = "…" if end < len(clean) else ""
    return prefix + clean[start:end].strip() + suffix
