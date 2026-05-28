# MemOS Local Memory

Before starting work that may benefit from prior context, run:

```powershell
python -m memos_obsidian_bridge context "<task description>" --db ".memoryos/memory.db" --vault "<AGENT_MEMORY_PATH>"
```

Use the returned pack as grounded memory, not as proof that current files are
unchanged. For code, verify against the live repository before editing.

To estimate context savings:

```powershell
python -m memos_obsidian_bridge measure-savings "<task description>" --db ".memoryos/memory.db" --vault "<AGENT_MEMORY_PATH>" --max-chars 4000
```

After finishing a task, save durable learnings:

```powershell
python -m memos_obsidian_bridge capture-task --agent-memory "<AGENT_MEMORY_PATH>" --task "<task>" --result "<result>" --verification "<checks>" --lessons "<lesson>" --tags claude,task --sync
```

When related traces accumulate, evolve them:

```powershell
python -m memos_obsidian_bridge evolve --agent-memory "<AGENT_MEMORY_PATH>" --sync
```
