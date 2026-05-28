# MemOS Local Memory

Before starting work that may benefit from prior context, run:

```powershell
python -m memos_obsidian_bridge context "<task description>" --db ".memoryos/memory.db" --vault "<AGENT_MEMORY_PATH>"
```

Use the returned pack as grounded memory, not as proof that current files are
unchanged. For code, verify against the live repository before editing.

After finishing a task, save durable learnings:

```powershell
python -m memos_obsidian_bridge add --kind trace --title "<short result>" --tags claude,task --body "<problem, action, result, verification>"
```

When a reusable workflow emerges, promote it:

```powershell
python -m memos_obsidian_bridge add-skill --name "<slug>" --trigger "<when to use>" --procedure "<steps>" --verification "<checks>"
```
