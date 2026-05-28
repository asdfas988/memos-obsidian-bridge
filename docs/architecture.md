# Architecture

## Mapping From MemOS

This bridge keeps the MemOS mental model but narrows the runtime to a small,
local-first implementation that Claude Code and Codex can call directly.

| MemOS idea | Local implementation |
| --- | --- |
| MOS orchestration | CLI + MCP facade around one SQLite store |
| MemCube | One database per workspace or vault |
| L1 trace | `trace` memories added after tasks |
| L2 policy | `policy` memories for reusable task strategy |
| L3 world model | `world_model` memories for environment facts |
| Skill | Structured rows in `skills` plus searchable `skill` memories |
| Hybrid retrieval | lexical overlap + FTS5 + hashed vector cosine |
| Feedback loop | importance/confidence fields and skill support/gain counters |

## Storage

The database has four durable areas:

- `memories`: generic memory item table for notes, traces, policies, world models, and skills.
- `memories_fts`: SQLite FTS5 index used when available.
- `memory_vectors`: sparse hashed vectors for dependency-free semantic-ish retrieval.
- `skills`: structured skill registry used for first-tier context injection.

## Obsidian Contract

The Obsidian adapter reads Markdown files and parses simple frontmatter fields
such as `title`, `tags`, `summary`, `type`, and `sources`. It skips hidden
plugin folders and never writes to note bodies. This matches the local vault
rule that `notes/` content is protected unless the user explicitly confirms.

## Retrieval

Search combines three signals:

1. Lexical overlap between query tokens and title/summary/body/tags.
2. SQLite FTS5 candidates for exact text matches.
3. Sparse hashed vector cosine for approximate semantic similarity without an
   embedding service.

The context packer retrieves skills first, then memories, and truncates output
to a fixed character budget. This is the mechanism used to pursue the MemOS
token-saving objective: agents receive a compact evidence pack instead of raw
vault dumps. The exact savings must be measured on the user's own task set.

## Claude Code And Codex

Agents can use the bridge in three ways:

- CLI: run `python -m memos_obsidian_bridge context "<task>"`.
- MCP: add the stdio server from `integrations/mcp.example.json`.
- Agent Skill: install `integrations/skills/memos-memory/SKILL.md` into either
  `.claude/skills` or the Codex skills directory.

