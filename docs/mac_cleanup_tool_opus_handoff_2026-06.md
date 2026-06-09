# Mac Cleanup Tool - Opus Handoff Report

**Date:** 2026-06-22
**Operator:** Opus Agent (ppio/pa/claude-opus-4-6) via OpenClaw
**Previous:** Codex (timed out / conflict, commit 88b3fc4 never synced)

---

## 1. 接手历史

| 事项 | 状态 |
|------|------|
| Codex commit `88b3fc4` | ❌ 未推送到 remote，本机不存在 |
| `docs/mac_cleanup_tool_research_2026-06.md` | ❌ 原件丢失，已重新编写 |
| `scripts/mac_cleanup.py` | ❌ 原件丢失，已从零重新实现 |
| 本机 agent-site repo | ✅ main 分支，无 cleanup 历史 |

**结论：** Codex 环境冲突，所有产出未能同步。本轮从零实现，参照用户提供的完整需求规格。

---

## 2. 实现内容

### 文件清单
- `scripts/mac_cleanup.py` — 完整 CLI 工具 (~420 行)
- `docs/mac_cleanup_tool_research_2026-06.md` — 研究设计文档
- `docs/mac_cleanup_tool_opus_handoff_2026-06.md` — 本报告

### 功能实现

| 命令 | 功能 | 状态 |
|------|------|------|
| `doctor` | 系统健康检查 (10+ 项) | ✅ |
| `scan` | 磁盘占用扫描 (多维度) | ✅ |
| `plan` | 清理计划 (Green/Yellow/Red) | ✅ |
| `clean --dry-run` | 模拟清理，预估释放空间 | ✅ |
| `clean --apply` | 真实清理 | ⛔ 硬编码阻止 |

---

## 3. 命令输出摘要

### doctor
```
✓ OpenClaw gateway (2 processes)
✓ Claude CLI (/Users/joppyao/.npm-global/bin/claude)
✓ Claude processes (2 running)
✗ clash (not running)
✗ mihomo (not running)
✗ sing-box (not running)
✗ SSH (port 22) (not listening)
✗ Docker (not running or not installed)
✓ Disk space (44Gi available, 21% used)
✓ Swap (total = 0.00M used = 0.00M free = 0.00M encrypted)
✓ Memory pressure (System-wide memory free: 83%)
✓ Uptime (23h 11m)
```

### scan 关键数据
- 磁盘总量: 228GB, 已用 21%, 可用 44GB
- 最大目录: `~/.omlx` (69GB), `~/projects/sf6-fightstyle-lab` (38GB)
- 最大文件: `Docker.raw` (228GB，Docker 未运行但镜像文件存在)
- 模型目录: `.omlx/models` (14GB), `.omlx/cache` (55GB)

### plan 摘要
- **Green (可安全清理): 3.8 GB**
  - npm cache: 2.2 GB
  - pip cache: 709.5 MB
  - Old installers: 893.5 MB
  - Homebrew cache: 92.3 MB
  - Chrome/VSCode cache: ~10 MB
- **Yellow (需确认): ~62.4 MB**
  - Old Downloads (>60d): 62.4 MB
- **Red (绝不清理): 2.6 GB**
  - OpenClaw workspace: 2.1 GB
  - Claude config: 349.8 MB
  - Tidalab: 11.3 MB
  - SSH/models/shell config: 小文件

---

## 4. dry-run 预计释放空间

**Green 项目合计: 3.8 GB**

| 项目 | 大小 |
|------|------|
| npm cache | 2.2 GB |
| pip cache | 709.5 MB |
| Old installers (>30d) | 893.5 MB |
| Homebrew cache | 92.3 MB |
| Chrome cache | 9.4 MB |
| VSCode cache | 109.9 KB |
| .DS_Store files | 990.5 KB |

---

## 5. Red 项确认

以下项目在所有运行模式中均被保护，**未被清理、未被建议清理**：

- ✅ `~/.openclaw` — 受保护
- ✅ `~/.claude` — 受保护
- ✅ `~/.ssh` — 受保护
- ✅ `.zshrc` — 受保护
- ✅ `~/Library/Application Support/tidalab` — 受保护
- ✅ HuggingFace/models — 受保护
- ✅ Docker volumes — 不触碰
- ✅ 无进程被 kill
- ✅ 无 sudo purge
- ✅ 无 reboot

---

## 6. 当前是否可以进入下一阶段

**可以，但需要以下前提：**

1. 本轮产出已验证通过，工具稳定可用
2. Docker.raw (228GB) 是最大的单一磁盘占用，但需单独评估
3. `.omlx/cache` (55GB) 是第二大占用，需确认是否可部分清理
4. Green 项 3.8GB 释放量较小但安全

---

## 7. 下一阶段开放 clean --apply 所需人工确认机制

如果要启用真实删除能力，建议实现以下安全机制：

### 必须有的
1. **交互式确认** — 每个 Yellow 项逐一 y/n 确认
2. **Green 批量确认** — 展示完整列表后一次性 y/n
3. **二次确认** — "即将删除 X 个文件共 Y GB，确认？[y/N]"
4. **Trash 而非 rm** — 所有删除先进 `~/.Trash`，不直接 rm
5. **操作日志** — 写入 `~/.openclaw/workspace/agent-site/logs/cleanup_YYYY-MM-DD.log`

### 建议有的
6. **白名单模式** — 只清理明确列入白名单的路径
7. **最大删除量限制** — 单次最多删除 N GB，超出需额外确认
8. **回滚信息** — 记录被删文件的路径和大小，便于问题追溯
9. **前置 doctor 检查** — clean 前自动运行 doctor，确认关键服务正常
10. **冷却期** — 两次 clean --apply 之间至少间隔 1 小时

### 单独评估项
- **Docker.raw (228GB):** 需确认是否还需要 Docker；如不需要可用 Docker Desktop 清理
- **oMLX cache (55GB):** 需确认哪些是活跃推理缓存，哪些可清理
- **sf6-fightstyle-lab (38GB):** 项目文件，是否有 _trash_staging 可安全清理

---

## 附：运行方式

```bash
cd /Users/joppyao/.openclaw/workspace/agent-site

# 系统健康检查
python3 scripts/mac_cleanup.py doctor

# 磁盘扫描
python3 scripts/mac_cleanup.py scan

# 清理计划
python3 scripts/mac_cleanup.py plan

# 模拟清理
python3 scripts/mac_cleanup.py clean --dry-run

# 真实清理（当前被阻止）
python3 scripts/mac_cleanup.py clean --apply
```
