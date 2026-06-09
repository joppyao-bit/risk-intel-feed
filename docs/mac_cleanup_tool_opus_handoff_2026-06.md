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


---

## 8. Accuracy Fix (2026-06-09)

### 问题复核

两个重大疑点已确认并修复：

#### 疑点 1: Docker.raw 228GB

**结论：虚假占用，sparse file。**

| 指标 | 值 |
|------|------|
| `ls -lh` (逻辑大小) | 228 GB |
| `du -sh` (实际磁盘) | **2.0 GB** |
| `stat st_blocks * 512` | 2,155,085,824 B (≈2.0 GB) |
| 类型 | APFS sparse file |
| Docker daemon | 未运行 |

**原因：** macOS APFS 的 Docker.raw 是 sparse file。`os.path.getsize()` 和 `ls -l` 返回逻辑大小（文件最大可能用到的空间），但实际分配的磁盘块只有 2GB。原代码使用 `stat().st_size` 导致误报 228GB "可释放"空间。

#### 疑点 2: 磁盘统计不一致

**结论：`df -h /` 报告的是 system snapshot volume，不是用户数据。**

| 卷 | Device | Used | Avail | Capacity |
|----|--------|------|-------|----------|
| / (system snapshot) | disk3s1s1 | 11Gi | 44Gi | 21% |
| /System/Volumes/Data | disk3s5 | **162Gi** | 44Gi | **79%** |

macOS APFS 架构：
- `/` 是 sealed read-only system snapshot（仅含系统文件 ~12GB）
- `/System/Volumes/Data` 是用户数据卷（174.4 GB consumed）
- 两者共享同一个 APFS container，free space = **47.2 GB**（container级别）
- `df` 对两者都报 "44Gi available"（因为 free space 是共享的）

原代码使用 `df -h /` 得到 "21% used" 是正确的——但只针对系统卷。
**用户关心的磁盘压力应该看 Data volume: 79% used, 44Gi free。**

### 修复内容

1. **`get_data_volume_info()`** — 新增函数，优先使用 `/System/Volumes/Data` 的统计
2. **`file_disk_usage()` / `file_logical_size()` / `is_sparse_file()`** — 新增 sparse file 检测工具
3. **doctor 命令** — 磁盘空间现在报告 Data volume (79% used, 44GB free)
4. **scan 命令** — 磁盘概览显示 Data volume + container summary
5. **scan 大文件列表** — 按实际磁盘占用排序，sparse file 显示 `disk / logical (sparse)`
6. **scan Docker 部分** — 明确显示 Docker.raw 的 logical vs disk usage
7. **Red 项** — Docker.raw 加入保护列表，仅展示 disk usage (2GB) 不列入可释放空间

### 修复后结果

| 指标 | 修复前 | 修复后 |
|------|--------|--------|
| 磁盘剩余 | "44Gi available, 21% used" | "44.0 GB free, 162.4 GB used, 79% capacity" |
| Docker.raw 显示 | 228.3 GB (误导) | "disk: 2.0 GB, logical: 228.3 GB - SPARSE" |
| Green 可释放 | 3.8 GB | 3.8 GB (不变，原本不含 Docker.raw) |
| 大文件排序 | 按逻辑大小 | 按实际磁盘占用 |

### 验证通过

```
✅ py_compile — 通过
✅ doctor — 正确报告 Data volume (79%, 44GB free)
✅ scan — Docker.raw 正确显示 2GB disk / 228GB logical (sparse)
✅ plan — Docker.raw 在 Red 区域，不计入可释放
✅ clean --dry-run — Green 3.8GB 未受影响
```

---

## 9. 修正后结论

| 项目 | 值 |
|------|------|
| APFS Container 总量 | 245.1 GB (228 GiB) |
| 当前真实可用磁盘 | **47.2 GB** (container free, df 报 44 GiB) |
| Data volume 已用 | 174.4 GB (79%) |
| Docker.raw 真实占用 | **2.0 GB** (非 228GB) |
| Green 可安全释放 | **3.8 GB** |
| Yellow 需确认释放 | ~62.4 MB |
| 磁盘压力评估 | 中等 (79% used, 47GB free) |

### 是否建议继续实现 clean --apply

**建议暂缓。** 理由：

1. 当前 44GB 可用空间在 Mac mini 生产环境中尚可接受
2. Green 项 3.8GB 释放量相对温和，不紧急
3. 更大的回收潜力在 oMLX cache (55GB) 和 sf6 project trash staging，但这些需要人工判断
4. Docker.raw 虽然逻辑 228GB 但实际只占 2GB，不是磁盘压力源
5. 在当前磁盘压力不严重的情况下，保持只读诊断模式更安全

**如果需要开放 clean --apply 的触发条件建议：**
- 可用空间降至 20GB 以下
- 或用户明确需要批量清理
- 前提是实现交互式确认 + Trash-first + 操作日志（见第 7 节）
