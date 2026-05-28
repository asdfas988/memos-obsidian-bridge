from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .text import cosine_sparse, lexical_overlap, make_snippet, sparse_hash_vector, tokenize
from .utils import content_hash, dumps, loads_list, now_ms, parse_tags, stable_id


SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS memories (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  title TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL DEFAULT '',
  summary TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT '',
  source_type TEXT NOT NULL DEFAULT '',
  tags_json TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'active',
  importance REAL NOT NULL DEFAULT 0.0,
  confidence REAL NOT NULL DEFAULT 1.0,
  usage_count INTEGER NOT NULL DEFAULT 0,
  last_accessed_at INTEGER,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  content_hash TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
USING fts5(id UNINDEXED, title, summary, body, tags);

CREATE TABLE IF NOT EXISTS memory_vectors (
  id TEXT PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
  dim INTEGER NOT NULL,
  vector_json TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS skills (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  trigger TEXT NOT NULL DEFAULT '',
  procedure TEXT NOT NULL DEFAULT '',
  verification TEXT NOT NULL DEFAULT '',
  source_memory_ids_json TEXT NOT NULL DEFAULT '[]',
  tags_json TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'active',
  support INTEGER NOT NULL DEFAULT 1,
  gain REAL NOT NULL DEFAULT 0.0,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts INTEGER NOT NULL,
  actor TEXT NOT NULL,
  kind TEXT NOT NULL,
  target TEXT NOT NULL,
  detail_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_memories_kind ON memories(kind);
CREATE INDEX IF NOT EXISTS idx_memories_source ON memories(source_type, source);
CREATE INDEX IF NOT EXISTS idx_memories_updated ON memories(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_skills_status ON skills(status);
"""


@dataclass(frozen=True)
class SearchHit:
    id: str
    kind: str
    title: str
    score: float
    snippet: str
    source: str
    tags: list[str]
    summary: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "score": round(self.score, 6),
            "snippet": self.snippet,
            "source": self.source,
            "tags": self.tags,
            "summary": self.summary,
        }


class MemoryStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self.conn.close()

    def initialize(self) -> None:
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def audit(self, kind: str, target: str, detail: dict[str, Any] | None = None) -> None:
        self.conn.execute(
            "INSERT INTO audit_events(ts, actor, kind, target, detail_json) VALUES(?,?,?,?,?)",
            (now_ms(), "system", kind, target, dumps(detail or {})),
        )

    def upsert_memory(
        self,
        *,
        kind: str,
        title: str,
        body: str,
        summary: str = "",
        source: str = "",
        source_type: str = "manual",
        tags: Iterable[str] | None = None,
        memory_id: str | None = None,
        importance: float = 0.0,
        confidence: float = 1.0,
        status: str = "active",
    ) -> str:
        self.initialize()
        clean_tags = parse_tags(list(tags or []))
        seed = memory_id or stable_id(kind, source or f"{title}\n{body}")
        ts = now_ms()
        digest = content_hash(kind, title, body, summary, source, dumps(clean_tags))
        existing = self.conn.execute("SELECT created_at, content_hash FROM memories WHERE id=?", (seed,)).fetchone()
        created_at = int(existing["created_at"]) if existing else ts
        if existing and existing["content_hash"] == digest:
            return seed
        self.conn.execute(
            """
            INSERT INTO memories(
              id, kind, title, body, summary, source, source_type, tags_json, status,
              importance, confidence, created_at, updated_at, content_hash
            )
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
              kind=excluded.kind,
              title=excluded.title,
              body=excluded.body,
              summary=excluded.summary,
              source=excluded.source,
              source_type=excluded.source_type,
              tags_json=excluded.tags_json,
              status=excluded.status,
              importance=excluded.importance,
              confidence=excluded.confidence,
              updated_at=excluded.updated_at,
              content_hash=excluded.content_hash
            """,
            (
                seed,
                kind,
                title,
                body,
                summary,
                source,
                source_type,
                dumps(clean_tags),
                status,
                importance,
                confidence,
                created_at,
                ts,
                digest,
            ),
        )
        tag_text = " ".join(clean_tags)
        self.conn.execute("DELETE FROM memories_fts WHERE id=?", (seed,))
        self.conn.execute(
            "INSERT INTO memories_fts(id, title, summary, body, tags) VALUES(?,?,?,?,?)",
            (seed, title, summary, body, tag_text),
        )
        vector = sparse_hash_vector("\n".join([title, summary, body, tag_text]))
        self.conn.execute(
            """
            INSERT INTO memory_vectors(id, dim, vector_json, updated_at)
            VALUES(?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
              dim=excluded.dim,
              vector_json=excluded.vector_json,
              updated_at=excluded.updated_at
            """,
            (seed, 2048, dumps(vector), ts),
        )
        self.audit("memory.upsert", seed, {"kind": kind, "source": source})
        self.conn.commit()
        return seed

    def add_skill(
        self,
        *,
        name: str,
        trigger: str,
        procedure: str,
        verification: str = "",
        tags: Iterable[str] | None = None,
        source_memory_ids: Iterable[str] | None = None,
        status: str = "active",
        support: int = 1,
        gain: float = 0.0,
    ) -> str:
        self.initialize()
        skill_id = stable_id("skill", name)
        ts = now_ms()
        existing = self.conn.execute("SELECT created_at FROM skills WHERE id=?", (skill_id,)).fetchone()
        created_at = int(existing["created_at"]) if existing else ts
        clean_tags = parse_tags(list(tags or []))
        source_ids = list(source_memory_ids or [])
        self.conn.execute(
            """
            INSERT INTO skills(
              id, name, trigger, procedure, verification, source_memory_ids_json,
              tags_json, status, support, gain, created_at, updated_at
            )
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
              name=excluded.name,
              trigger=excluded.trigger,
              procedure=excluded.procedure,
              verification=excluded.verification,
              source_memory_ids_json=excluded.source_memory_ids_json,
              tags_json=excluded.tags_json,
              status=excluded.status,
              support=excluded.support,
              gain=excluded.gain,
              updated_at=excluded.updated_at
            """,
            (
                skill_id,
                name,
                trigger,
                procedure,
                verification,
                dumps(source_ids),
                dumps(clean_tags),
                status,
                support,
                gain,
                created_at,
                ts,
            ),
        )
        body = "\n".join(
            [
                f"Skill: {name}",
                f"Trigger: {trigger}",
                f"Procedure: {procedure}",
                f"Verification: {verification}",
            ]
        )
        self.upsert_memory(
            kind="skill",
            title=name,
            summary=trigger,
            body=body,
            source=f"skill:{name}",
            source_type="skill",
            tags=["skill", *clean_tags],
            memory_id=skill_id,
            importance=min(1.0, max(0.0, gain)),
            confidence=0.9,
            status=status,
        )
        self.audit("skill.upsert", skill_id, {"name": name})
        self.conn.commit()
        return skill_id

    def get_skill(self, skill_id: str) -> sqlite3.Row | None:
        self.initialize()
        return self.conn.execute("SELECT * FROM skills WHERE id=? OR name=?", (skill_id, skill_id)).fetchone()

    def list_skills(self, *, limit: int = 20, status: str | None = None) -> list[sqlite3.Row]:
        self.initialize()
        if status:
            return list(
                self.conn.execute(
                    "SELECT * FROM skills WHERE status=? ORDER BY gain DESC, updated_at DESC LIMIT ?",
                    (status, limit),
                )
            )
        return list(
            self.conn.execute(
                "SELECT * FROM skills ORDER BY status='active' DESC, gain DESC, updated_at DESC LIMIT ?",
                (limit,),
            )
        )

    def search(
        self,
        query: str,
        *,
        limit: int = 8,
        kinds: Iterable[str] | None = None,
        tags: Iterable[str] | None = None,
    ) -> list[SearchHit]:
        self.initialize()
        q_tokens = tokenize(query, max_tokens=128)
        q_vector = sparse_hash_vector(query)
        kind_filter = set(kinds or [])
        tag_filter = set(parse_tags(list(tags or [])))
        fts_ids = self._fts_candidate_ids(q_tokens)

        rows = list(self.conn.execute("SELECT * FROM memories WHERE status='active'"))
        scored: list[SearchHit] = []
        for row in rows:
            if kind_filter and row["kind"] not in kind_filter:
                continue
            row_tags = loads_list(row["tags_json"])
            if tag_filter and not tag_filter.intersection(row_tags):
                continue
            text = "\n".join([row["title"], row["summary"], row["body"], " ".join(row_tags)])
            doc_tokens = tokenize(text)
            title_lexical = lexical_overlap(q_tokens, tokenize(row["title"]))
            summary_lexical = lexical_overlap(q_tokens, tokenize(row["summary"]))
            lexical = lexical_overlap(q_tokens, doc_tokens)
            vector_row = self.conn.execute("SELECT vector_json FROM memory_vectors WHERE id=?", (row["id"],)).fetchone()
            vector_score = 0.0
            if vector_row:
                try:
                    vector_score = cosine_sparse(q_vector, json.loads(vector_row["vector_json"]))
                except json.JSONDecodeError:
                    vector_score = 0.0
            fts_bonus = 0.12 if row["id"] in fts_ids else 0.0
            quality = 0.06 * float(row["importance"]) + 0.04 * float(row["confidence"])
            kind_bonus = {
                "skill": 0.08,
                "policy": 0.07,
                "world_model": 0.07,
                "trace": 0.03,
            }.get(row["kind"], 0.0)
            score = max(
                0.0,
                0.24 * lexical
                + 0.12 * title_lexical
                + 0.10 * summary_lexical
                + 0.42 * vector_score
                + fts_bonus
                + quality
                + kind_bonus,
            )
            if score <= 0 and q_tokens:
                continue
            scored.append(
                SearchHit(
                    id=row["id"],
                    kind=row["kind"],
                    title=row["title"],
                    score=score,
                    snippet=make_snippet(row["body"] or row["summary"], query),
                    source=row["source"],
                    tags=row_tags,
                    summary=row["summary"],
                )
            )
        scored.sort(key=lambda hit: hit.score, reverse=True)
        hits = scored[:limit]
        if hits:
            ts = now_ms()
            self.conn.executemany(
                "UPDATE memories SET usage_count=usage_count+1, last_accessed_at=? WHERE id=?",
                [(ts, hit.id) for hit in hits],
            )
            self.conn.commit()
        return hits

    def delete_source_prefix(self, source_prefix: str) -> int:
        self.initialize()
        prefix = str(source_prefix).rstrip("\\/")
        rows = list(
            self.conn.execute(
                "SELECT id, source FROM memories WHERE source_type='obsidian' AND source <> ''"
            )
        )
        ids = [
            row["id"]
            for row in rows
            if str(row["source"]).rstrip("\\/") == prefix
            or str(row["source"]).startswith(prefix + "\\")
            or str(row["source"]).startswith(prefix + "/")
        ]
        if not ids:
            return 0
        self.conn.executemany("DELETE FROM memories_fts WHERE id=?", [(item,) for item in ids])
        self.conn.executemany("DELETE FROM memory_vectors WHERE id=?", [(item,) for item in ids])
        self.conn.executemany("DELETE FROM memories WHERE id=?", [(item,) for item in ids])
        self.audit("memory.delete_source_prefix", prefix, {"deleted": len(ids)})
        self.conn.commit()
        return len(ids)

    def _fts_candidate_ids(self, tokens: list[str]) -> set[str]:
        terms = [token for token in tokens if re_safe_fts_token(token)]
        if not terms:
            return set()
        query = " OR ".join(terms[:12])
        try:
            rows = self.conn.execute(
                "SELECT id FROM memories_fts WHERE memories_fts MATCH ? LIMIT 80",
                (query,),
            )
            return {str(row["id"]) for row in rows}
        except sqlite3.Error:
            return set()

    def stats(self) -> dict[str, Any]:
        self.initialize()
        by_kind = {
            row["kind"]: row["count"]
            for row in self.conn.execute("SELECT kind, COUNT(*) AS count FROM memories GROUP BY kind")
        }
        skill_count = self.conn.execute("SELECT COUNT(*) AS count FROM skills").fetchone()["count"]
        return {
            "db_path": str(self.path),
            "memory_count": sum(by_kind.values()),
            "by_kind": by_kind,
            "skill_count": skill_count,
            "db_bytes": self.path.stat().st_size if self.path.exists() else 0,
        }


def re_safe_fts_token(token: str) -> bool:
    return token.replace("-", "").replace("_", "").isalnum() and len(token) >= 2
