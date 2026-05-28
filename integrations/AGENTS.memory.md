# MemOS Local Memory

Use the local memory bridge when a task may depend on prior Obsidian notes,
project history, or reusable skills.

```powershell
python -m memos_obsidian_bridge context "<task description>" --db ".memoryos/memory.db" --vault "<AGENT_MEMORY_PATH>"
```

Treat memory results as hints with source paths. Verify live code and current
documents before making changes.

Estimate context savings when needed:

```powershell
python -m memos_obsidian_bridge measure-savings "<task description>" --db ".memoryos/memory.db" --vault "<AGENT_MEMORY_PATH>" --max-chars 4000
```

Persist useful outcomes after completion:

```powershell
python -m memos_obsidian_bridge capture-task --agent-memory "<AGENT_MEMORY_PATH>" --task "<task>" --result "<result>" --verification "<checks>" --lessons "<lesson>" --tags codex,task --sync
```

Periodically induce policies and candidate skills:

```powershell
python -m memos_obsidian_bridge evolve --agent-memory "<AGENT_MEMORY_PATH>" --sync
```
