# MemOS Local Memory

Use the local memory bridge when a task may depend on prior Obsidian notes,
project history, or reusable skills.

```powershell
python -m memos_obsidian_bridge context "<task description>" --db ".memoryos/memory.db" --vault "<AGENT_MEMORY_PATH>"
```

Treat memory results as hints with source paths. Verify live code and current
documents before making changes.

Persist useful outcomes after completion:

```powershell
python -m memos_obsidian_bridge add --kind trace --title "<short result>" --tags codex,task --body "<problem, action, result, verification>"
```
