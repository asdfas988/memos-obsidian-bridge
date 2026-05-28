param(
  [Parameter(Mandatory = $true)]
  [string]$AgentMemoryPath,

  [string]$SourceVaultPath = "",
  [string]$DbPath = "$env:LOCALAPPDATA\memos-obsidian-bridge\memory.db",
  [switch]$IndexVaults,
  [switch]$InstallPackage,
  [switch]$DryRun
)

$ErrorActionPreference = "Stop"

function Ensure-Dir {
  param([string]$Path)
  if ($DryRun) {
    Write-Host "DIR  $Path"
    return
  }
  if (-not (Test-Path -Path $Path)) {
    New-Item -ItemType Directory -Force -Path $Path | Out-Null
  }
}

function Write-TextIfMissing {
  param(
    [string]$Path,
    [string]$Content
  )
  if ($DryRun) {
    Write-Host "FILE $Path"
    return
  }
  if (-not (Test-Path -Path $Path)) {
    $parent = Split-Path -Parent $Path
    Ensure-Dir $parent
    Set-Content -Path $Path -Value $Content -Encoding UTF8
  }
}

$projectRoot = Split-Path -Parent $PSScriptRoot
$dirs = @(
  "inbox",
  "traces",
  "policies",
  "skills",
  "world-models",
  "feedback",
  "archive",
  "templates"
)

Ensure-Dir $AgentMemoryPath
foreach ($dir in $dirs) {
  Ensure-Dir (Join-Path $AgentMemoryPath $dir)
}
Ensure-Dir (Split-Path -Parent $DbPath)

$today = Get-Date -Format "yyyy-MM-dd"

Write-TextIfMissing (Join-Path $AgentMemoryPath "README.md") @"
---
title: AgentMemory Vault
type: manual
tags: [agent-memory, vault, manual]
created: $today
updated: $today
status: active
summary: Claude Code 和 Codex 的独立长期记忆 vault。
source: local
confidence: 1.0
---

# AgentMemory Vault

这个 vault 专门存放 AI 代理的长期工作记忆。

- 主 vault：可信源材料，默认只读。
- AgentMemory vault：任务轨迹、自动归纳经验、技能和反馈。
- SQLite database：快速检索索引。

## Areas

- [[inbox/INDEX|inbox]]
- [[traces/INDEX|traces]]
- [[policies/INDEX|policies]]
- [[skills/INDEX|skills]]
- [[world-models/INDEX|world-models]]
- [[feedback/INDEX|feedback]]
- [[archive/INDEX|archive]]
- [[templates/INDEX|templates]]
"@

Write-TextIfMissing (Join-Path $AgentMemoryPath "CLAUDE.md") @"
---
title: AgentMemory 操作手册
type: manual
tags: [agent-memory, claude, codex, rules]
created: $today
updated: $today
status: active
summary: AI 代理读写 AgentMemory vault 的操作边界。
source: local
confidence: 1.0
---

# AgentMemory 操作手册

AgentMemory vault:

```text
$AgentMemoryPath
```

运行时数据库:

```text
$DbPath
```

## Rules

- 可以写入 AgentMemory vault。
- 主 Obsidian vault 默认只读，除非用户明确授权。
- 不记录隐藏推理过程，只记录任务、行动、结果、验证和教训。
- 任务前召回记忆，任务后写入 trace。
- 成熟 trace 归纳为 policy，稳定 policy 升级为 skill。
"@

Write-TextIfMissing (Join-Path $AgentMemoryPath "SCHEMA.md") @"
---
title: AgentMemory Schema
type: manual
tags: [agent-memory, schema]
created: $today
updated: $today
status: active
summary: AgentMemory 文件结构和 frontmatter 规范。
source: local
confidence: 1.0
---

# AgentMemory Schema

## Required Frontmatter

```yaml
---
title:
type: trace | policy | skill | world-model | feedback | index | template | manual
tags: []
created: YYYY-MM-DD
updated: YYYY-MM-DD
status: inbox | candidate | active | mature | retired | archived | rejected
summary:
source:
confidence: 0.0
---
```

## Trace Body

```markdown
## Problem
## Action
## Result
## Verification
## Lessons
```

## Policy Body

```markdown
## Trigger
## Procedure
## Boundary
## Evidence
## Update Log
```

## Skill Body

```markdown
## When To Use
## Procedure
## Verification
## Failure Modes
## Evidence
```
"@

Write-TextIfMissing (Join-Path $AgentMemoryPath "INDEX.md") @"
---
title: AgentMemory Index
type: index
tags: [agent-memory, index]
created: $today
updated: $today
status: active
summary: AgentMemory vault 总索引。
source: local
confidence: 1.0
---

# AgentMemory Index

- [[README]]
- [[CLAUDE]]
- [[SCHEMA]]
- [[inbox/INDEX|Inbox]]
- [[traces/INDEX|Traces]]
- [[policies/INDEX|Policies]]
- [[skills/INDEX|Skills]]
- [[world-models/INDEX|World Models]]
- [[feedback/INDEX|Feedback]]
- [[archive/INDEX|Archive]]
- [[templates/INDEX|Templates]]
"@

foreach ($dir in $dirs) {
  $title = (Get-Culture).TextInfo.ToTitleCase($dir.Replace("-", " "))
  Write-TextIfMissing (Join-Path (Join-Path $AgentMemoryPath $dir) "INDEX.md") @"
---
title: $title Index
type: index
tags: [agent-memory, $dir, index]
created: $today
updated: $today
status: active
summary: $title memory area.
source: local
confidence: 1.0
---

# $title

This folder is managed by AgentMemory.
"@
}

Write-TextIfMissing (Join-Path $AgentMemoryPath "templates\trace-template.md") @"
---
title: Trace Template
type: template
tags: [agent-memory, template, trace]
created: $today
updated: $today
status: active
summary: 任务轨迹模板。
source: local
confidence: 1.0
---

# {{title}}

## Problem

## Action

## Result

## Verification

## Lessons
"@

if ($InstallPackage) {
  if ($DryRun) {
    Write-Host "RUN  python -m pip install -e `"$projectRoot`""
  } else {
    python -m pip install -e "$projectRoot"
  }
}

if ($IndexVaults) {
  if ($DryRun) {
    Write-Host "RUN  python -m memos_obsidian_bridge --db `"$DbPath`" --vault `"$AgentMemoryPath`" ingest-obsidian --replace-vault"
  } else {
    python -m memos_obsidian_bridge --db "$DbPath" --vault "$AgentMemoryPath" ingest-obsidian --replace-vault
  }

  if ($SourceVaultPath -ne "") {
    if ($DryRun) {
      Write-Host "RUN  python -m memos_obsidian_bridge --db `"$DbPath`" --vault `"$SourceVaultPath`" ingest-obsidian --replace-vault"
    } else {
      python -m memos_obsidian_bridge --db "$DbPath" --vault "$SourceVaultPath" ingest-obsidian --replace-vault
    }
  }
}

Write-Host "AgentMemory initialized: $AgentMemoryPath"
Write-Host "Database path: $DbPath"

