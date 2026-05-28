# MemOS Obsidian Bridge

本项目是一个面向 Claude Code 和 Codex 的本地记忆库原型，参考
MemTensor/MemOS 的分层记忆思想，把本地 Obsidian vault 变成可检索、
可压缩、可持续演化的 agent memory。

它不会修改你的 Obsidian 笔记正文。默认只读取 Markdown，写入自己的
SQLite 数据库。

## 能力

- 超持久记忆：SQLite 保存 Obsidian 笔记、任务 trace、policy、world model、skill。
- 混合检索：关键词重叠、SQLite FTS5、离线哈希向量相似度融合排序。
- 跨任务 Skill 复用：把稳定做法写成 `skill`，在上下文打包时优先召回。
- Claude/Codex 可接入：提供 CLI、stdio MCP server、Agent Skill 指令片段。
- Token 控制：`context` 命令只注入压缩后的证据片段，而不是整篇 vault 内容。
  MemOS README 中的 35.24% memory token saving 可作为目标指标，本地实际节省率需要用你的任务集评测。

## 快速开始

```powershell
python -m pip install -e .
powershell -ExecutionPolicy Bypass -File scripts\bootstrap-agent-memory.ps1 `
  -AgentMemoryPath "D:\AgentMemory" `
  -IndexVaults
```

默认数据库在当前工作目录的 `.memoryos/memory.db`。

如果你已经有 Obsidian vault，可作为只读知识源一起索引：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\bootstrap-agent-memory.ps1 `
  -AgentMemoryPath "D:\AgentMemory" `
  -SourceVaultPath "D:\MyObsidianVault" `
  -IndexVaults
```

## 常用命令

```powershell
# 增加任务经验
python -m memos_obsidian_bridge add --kind trace --title "修复前端构建失败" --tags codex,debug --body "问题、行动、结果..."

# 增加可复用技能
python -m memos_obsidian_bridge add-skill `
  --name obsidian-vault-safe-edit `
  --trigger "需要读写本地 Obsidian vault 时" `
  --procedure "先读 CLAUDE.md/SCHEMA.md；notes/ 正文不改；wiki 更新后同步 INDEX。" `
  --verification "检查 frontmatter、tags、INDEX 和未授权正文修改。"

# 生成可注入 Claude/Codex 的压缩上下文
python -m memos_obsidian_bridge context "整理 MemOS 架构并写入项目文档" --max-chars 6000

# 启动 MCP stdio server
python -m memos_obsidian_bridge --vault "D:\AgentMemory" mcp
```

## MCP 配置示例

可参考 [integrations/mcp.generic.example.json](integrations/mcp.generic.example.json)，把 `<DB_PATH>` 和
`<AGENT_MEMORY_PATH>` 替换为本机路径。

## 设计说明

详细架构见 [docs/architecture.md](docs/architecture.md)。

## 分享给别人

不要分享你的 `.memoryos/`、个人 Obsidian vault 或已经使用过的 AgentMemory vault。
给别人使用时，只分享代码、脚本、模板和文档。详见
[docs/share-with-others.md](docs/share-with-others.md)。
