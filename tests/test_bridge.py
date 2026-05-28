from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from memos_obsidian_bridge.context import build_context_pack
from memos_obsidian_bridge.db import MemoryStore
from memos_obsidian_bridge.obsidian import ingest_obsidian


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


if __name__ == "__main__":
    unittest.main()
