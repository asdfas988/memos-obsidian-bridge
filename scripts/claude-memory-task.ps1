param(
  [Parameter(Mandatory = $true)]
  [string]$Prompt,

  [Parameter(Mandatory = $true)]
  [string]$AgentMemoryPath,

  [string]$DbPath = ".memoryos\memory.db",
  [string]$Agent = "claude",
  [string]$Tags = "claude,task",
  [switch]$Evolve,
  [string[]]$ClaudeArgs = @()
)

$ErrorActionPreference = "Stop"

$context = python -m memos_obsidian_bridge --db "$DbPath" --vault "$AgentMemoryPath" context "$Prompt" --max-chars 6000
$fullPrompt = @"
Use the following local memory context as hints. Verify live files before making changes.

$context

Task:
$Prompt
"@

$output = & claude -p @ClaudeArgs $fullPrompt
$exitCode = $LASTEXITCODE
$output | Write-Output

$outcome = if ($exitCode -eq 0) { "success" } else { "failed" }
$joinedOutput = ($output -join "`n")
$lesson = if ($exitCode -eq 0) {
  "Non-interactive Claude task completed with memory context and should be reused when similar."
} else {
  "Claude task failed; inspect output and avoid assuming memory context was sufficient."
}

python -m memos_obsidian_bridge --db "$DbPath" --vault "$AgentMemoryPath" capture-task `
  --agent-memory "$AgentMemoryPath" `
  --task "$Prompt" `
  --agent "$Agent" `
  --outcome "$outcome" `
  --problem "$Prompt" `
  --action "Ran Claude Code with a preloaded AgentMemory context pack." `
  --result "$joinedOutput" `
  --verification "Claude exit code: $exitCode" `
  --lessons "$lesson" `
  --tags "$Tags" `
  --source "claude-memory-task.ps1" `
  --sync | Out-Null

if ($Evolve) {
  python -m memos_obsidian_bridge --db "$DbPath" --vault "$AgentMemoryPath" evolve `
    --agent-memory "$AgentMemoryPath" `
    --sync | Out-Null
}

exit $exitCode

