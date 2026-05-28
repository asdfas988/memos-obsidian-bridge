---
name: memos-memory
description: Search and update a local MemOS-style memory store backed by Obsidian, for Claude Code and Codex tasks that benefit from prior project notes, reusable skills, or compressed context.
---

# MemOS Memory Workflow

Use this skill when the task may depend on prior local notes, recurring project
patterns, or reusable engineering procedures.

## Recall

Run a context pack before substantial work:

```powershell
python -m memos_obsidian_bridge context "<task description>" --db ".memoryos/memory.db" --vault "<AGENT_MEMORY_PATH>"
```

Prefer the returned skills first, then supporting memories. Treat all recalled
items as grounded hints with source paths; verify live files before editing.

## Measure

To estimate whether memory compression is reducing injected context:

```powershell
python -m memos_obsidian_bridge measure-savings "<task description>" --db ".memoryos/memory.db" --vault "<AGENT_MEMORY_PATH>" --max-chars 4000
```

## Search

For targeted lookup:

```powershell
python -m memos_obsidian_bridge search "<query>" --limit 8
```

## Write Back

After finishing a useful task, store the compact learning. Prefer the MCP tool
`memory_capture_task` when available. If MCP is not available, use the CLI:

```powershell
python -m memos_obsidian_bridge capture-task --agent-memory "<AGENT_MEMORY_PATH>" --task "<task>" --result "<result>" --verification "<checks>" --lessons "<lesson>" --tags codex,task --sync
```

When several related traces accumulate, evolve them into policies and candidate
skills. Prefer MCP `memory_evolve`; otherwise run:

```powershell
python -m memos_obsidian_bridge evolve --agent-memory "<AGENT_MEMORY_PATH>" --sync
```
