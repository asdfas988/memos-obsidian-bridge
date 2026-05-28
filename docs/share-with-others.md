# Share With Other Users

这套系统可以给别人用，但不要直接分享你的本地数据库或个人 vault。

## 不要分享

- `.memoryos/memory.db`：里面会有本地 vault 的索引内容。
- 个人 Obsidian vault：这是用户自己的知识源。
- 已经使用过的 AgentMemory vault：里面会包含任务记录和反馈。
- 任何包含本机绝对路径、API key、私人项目路径的配置文件。

## 应该分享

- 代码包：`src/memos_obsidian_bridge`、`pyproject.toml`、`README.md`。
- 空白 AgentMemory 模板：通过 `scripts/bootstrap-agent-memory.ps1` 在对方机器生成。
- MCP 示例：使用 `integrations/mcp.generic.example.json`，让对方替换路径。
- Agent Skill：`integrations/skills/memos-memory/SKILL.md`。

## 推荐分发方式

### 1. GitHub 仓库

把当前项目整理成一个公开或私有仓库。仓库中保留代码、模板、文档和脚本，忽略数据库与缓存。

需要保留：

```text
src/
tests/
docs/
integrations/
scripts/
config/
pyproject.toml
README.md
.gitignore
```

不要提交：

```text
.memoryos/
upstream/
*.db
个人 vault 内容
```

### 2. 安装步骤

对方克隆仓库后运行：

```powershell
python -m pip install -e .
powershell -ExecutionPolicy Bypass -File scripts\bootstrap-agent-memory.ps1 `
  -AgentMemoryPath "D:\AgentMemory" `
  -SourceVaultPath "D:\MyObsidianVault" `
  -IndexVaults
```

如果暂时没有主 Obsidian vault，可以省略 `-SourceVaultPath`：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\bootstrap-agent-memory.ps1 `
  -AgentMemoryPath "D:\AgentMemory"
```

### 3. Claude Code / Codex 接入

安装 Agent Skill：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-integrations.ps1 `
  -VaultPath "D:\AgentMemory"
```

MCP 配置参考：

```text
integrations/mcp.generic.example.json
```

把里面的 `<DB_PATH>` 和 `<AGENT_MEMORY_PATH>` 替换成对方机器上的实际路径。

## 数据模型

别人使用时会有自己的三层数据：

```text
他们的主 vault       # 可选，只读知识源
他们的 AgentMemory  # agent 可见长期记忆
他们的 memory.db    # 本地检索索引
```

每个人的数据都是本地独立的，不需要共享你的数据库。

## 产品化路线

如果要让更多非技术用户使用，下一步应该做：

1. 发布一个压缩包或 GitHub Release。
2. 把 `bootstrap-agent-memory.ps1` 做成交互式安装器。
3. 提供 Windows/macOS/Linux 三套安装脚本。
4. 做一个 `memos-memory doctor` 检查路径、Python、数据库、MCP 配置。
5. 后续再发布到 PyPI，让用户可以 `pip install memos-obsidian-bridge`。
