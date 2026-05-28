from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from memos_obsidian_bridge.context import build_context_pack
from memos_obsidian_bridge.db import MemoryStore
from memos_obsidian_bridge.metrics import measure_savings
from memos_obsidian_bridge.obsidian import ingest_obsidian
from memos_obsidian_bridge.agent_memory import evolve_agent_memory, sync_agent_memory, write_trace


class BridgeTests(unittest.TestCase):
    def test_ingest_search_and_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault = root / "vault"
            vault.mkdir()
            note = vault / "memos.md"
            note.write_text(
                """---
title: MemOS Hybrid Retrieval
tags: [ai, programming]
created: 2026-05-28
type: permanent
summary: MemOS uses memory layers and hybrid retrieval.
---
L1 traces, L2 policies, L3 world models, and Skills reduce repeated context.
""",
                encoding="utf-8",
            )
            store = MemoryStore(root / "memory.db")
            stats = ingest_obsidian(store, vault)
            self.assertEqual(stats.indexed, 1)
            other_vault = root / "other-vault"
            other_vault.mkdir()
            (other_vault / "memos.md").write_text(
                """---
title: Other Vault Note
tags: [ai]
summary: Same relative path in another vault.
---
This note should not replace the first vault note.
""",
                encoding="utf-8",
            )
            ingest_obsidian(store, other_vault)
            hits = store.search("hybrid retrieval skills", limit=3)
            self.assertTrue(hits)
            self.assertEqual(hits[0].kind, "obsidian_note")
            self.assertEqual(store.stats()["by_kind"]["obsidian_note"], 2)
            removed = store.delete_source_prefix(str(vault.resolve()))
            self.assertEqual(removed, 1)
            pack = build_context_pack(store, "reuse skills for retrieval", max_chars=2000)
            self.assertIn("Local Memory Pack", pack)
            store.close()

    def test_skill_is_searchable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(Path(tmp) / "memory.db")
            skill_id = store.add_skill(
                name="obsidian-safe-edit",
                trigger="editing protected Obsidian vault notes",
                procedure="Read CLAUDE.md and SCHEMA.md before changing generated wiki files.",
                verification="No protected notes body changed without confirmation.",
                tags=["obsidian", "codex"],
            )
            hits = store.search("protected Obsidian notes", kinds=["skill"])
            self.assertEqual(hits[0].id, skill_id)
            store.close()

    def test_measure_savings_estimates_compressed_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault = root / "vault"
            vault.mkdir()
            (vault / "long-memory.md").write_text(
                """---
title: Long Hybrid Retrieval Note
tags: [memory, retrieval]
summary: Long note about hybrid retrieval.
---
"""
                + ("Hybrid retrieval uses traces, policies, world models, and reusable skills.\n" * 120),
                encoding="utf-8",
            )
            store = MemoryStore(root / "memory.db")
            try:
                ingest_obsidian(store, vault)
                report = measure_savings(
                    store,
                    "hybrid retrieval reusable skills",
                    limit=1,
                    max_chars=1000,
                    chars_per_token=4.0,
                )
                self.assertGreater(report.raw_recall.tokens, report.memory_context.tokens)
                self.assertGreater(report.saved_tokens, 0)
                self.assertGreater(report.as_dict()["savings_percent"], 0)
            finally:
                store.close()

    def test_agent_memory_capture_evolve_and_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault = root / "AgentMemory"
            store = MemoryStore(root / "memory.db")
            try:
                for index in range(3):
                    written = write_trace(
                        store,
                        vault,
                        task=f"Fix pytest failure {index}",
                        agent="codex",
                        outcome="success",
                        problem="Tests failed after a small code change.",
                        action="Read the failing test, patched the implementation, and reran unittest.",
                        result="The test suite passed.",
                        verification="python -m unittest discover -s tests -v",
                        lessons="When tests fail, inspect the exact assertion before changing broad code.",
                        tags=["python", "tests"],
                    )
                    self.assertTrue(written.path.exists())
                result = evolve_agent_memory(store, vault, min_support=2, skill_support=3)
                self.assertEqual(result.traces_seen, 3)
                self.assertEqual(result.policies_written, 1)
                self.assertEqual(result.skills_written, 1)
                self.assertTrue((vault / "policies" / "auto-python.md").exists())
                self.assertTrue((vault / "skills" / "auto-python.md").exists())
                self.assertIsNotNone(store.get_skill("auto-python"))
                stats = sync_agent_memory(store, vault)
                self.assertGreaterEqual(stats["indexed"], 1)
                hits = store.search("python tests assertion", limit=8)
                self.assertTrue(
                    any(hit.kind in {"policy", "trace", "obsidian_note", "skill"} for hit in hits)
                )
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
