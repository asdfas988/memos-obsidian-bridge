param(
  [string]$VaultPath = "$env:USERPROFILE\AgentMemory",
  [string]$CodexSkillsPath = "$env:USERPROFILE\.codex\skills",
  [switch]$SkipClaude,
  [switch]$SkipCodex
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$skillSource = Join-Path $root "integrations\skills\memos-memory"

if (-not (Test-Path -LiteralPath $skillSource)) {
  throw "Skill source not found: $skillSource"
}

if (-not $SkipClaude) {
  $claudeTarget = Join-Path $VaultPath ".claude\skills\memos-memory"
  New-Item -ItemType Directory -Force -Path $claudeTarget | Out-Null
  Copy-Item -LiteralPath (Join-Path $skillSource "SKILL.md") -Destination (Join-Path $claudeTarget "SKILL.md") -Force
  Write-Host "Installed Claude skill: $claudeTarget"
}

if (-not $SkipCodex) {
  $codexTarget = Join-Path $CodexSkillsPath "memos-memory"
  New-Item -ItemType Directory -Force -Path $codexTarget | Out-Null
  Copy-Item -LiteralPath (Join-Path $skillSource "SKILL.md") -Destination (Join-Path $codexTarget "SKILL.md") -Force
  Write-Host "Installed Codex skill: $codexTarget"
}
