# Automatic Evolution

MCP and Skills alone do not create automatic memory evolution. They give an
agent tools and instructions, but the memory system only becomes automatic when
the agent lifecycle is connected to memory lifecycle events.

MemOS local plugin does this through host adapters:

```text
turn start -> retrieve and inject memory
tool outcome -> record success/failure signals
turn end -> capture the assistant response and tool trace
episode finalized -> create L1 traces
capture.done -> score reward and backprop value
reward.updated -> induce L2 policies
L2 policy events -> abstract L3 world models and crystallize skills
next turn start -> retrieve the new skills/policies/traces
```

This project now exposes the local building blocks for the same shape:

```text
context              # pre-task memory pack
measure-savings     # estimate injected-token reduction
capture-task         # post-task trace write-back
evolve               # trace -> policy -> candidate skill
sync-agent-memory    # refresh SQLite index from AgentMemory Markdown
```

## Manual Cycle

```powershell
python -m memos_obsidian_bridge --db ".memoryos\memory.db" --vault "D:\AgentMemory" context "Fix a failing test"

python -m memos_obsidian_bridge --db ".memoryos\memory.db" --vault "D:\AgentMemory" `
  measure-savings "Fix a failing test" `
  --max-chars 4000

python -m memos_obsidian_bridge --db ".memoryos\memory.db" --vault "D:\AgentMemory" capture-task `
  --agent-memory "D:\AgentMemory" `
  --task "Fix a failing test" `
  --agent codex `
  --outcome success `
  --result "Tests passed" `
  --verification "python -m unittest discover -s tests -v" `
  --lessons "Read exact assertions before broad edits." `
  --tags python,tests `
  --sync

python -m memos_obsidian_bridge --db ".memoryos\memory.db" --vault "D:\AgentMemory" evolve `
  --agent-memory "D:\AgentMemory" `
  --sync
```

## Claude Wrapper

For non-interactive Claude Code tasks, use:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\claude-memory-task.ps1 `
  -AgentMemoryPath "D:\AgentMemory" `
  -DbPath ".memoryos\memory.db" `
  -Prompt "Fix the failing tests" `
  -Evolve
```

The wrapper:

1. Builds a context pack.
2. Runs `claude -p` with that memory context.
3. Captures the task result as an AgentMemory trace.
4. Optionally runs `evolve` and re-indexes AgentMemory.

## MCP Tools

When MCP is configured, the server exposes:

- `memory_search`
- `memory_context`
- `memory_add`
- `memory_measure_savings`
- `skill_add`
- `obsidian_ingest`
- `memory_capture_task`
- `memory_evolve`
- `memory_sync_agent_memory`

The final three tools are the important ones for automatic evolution. A host
hook or wrapper should call `memory_capture_task` after task completion and call
`memory_evolve` periodically or when enough related traces exist.

## What Is Still Not Fully Automatic

This project does not yet patch Claude Code or Codex internals. For fully
MemOS-like automation, each host needs an adapter that can observe:

- user turn start
- assistant turn end
- tool call success/failure
- explicit user feedback
- session shutdown

The wrapper is the first practical bridge. A native Claude/Codex adapter would
be the next step.
