# Mac Cleanup Skill

## 目标

安全诊断和清理 Mac mini 生产环境的磁盘空间，防止磁盘压力导致服务异常。

## 何时使用

- 用户说"磁盘不够" / "清理一下" / "disk full" / "空间不足"
- 定期巡检（每周一次）
- 系统出现异常卡顿时首先排查磁盘
- 新模型/agent 接手后需要了解磁盘状况

## 标准命令

```bash
# 一键诊断（推荐）
bash ~/cleanup.sh

# 单独命令
cd /Users/joppyao/.openclaw/workspace/agent-site
python3 scripts/mac_cleanup.py doctor    # 系统健康
python3 scripts/mac_cleanup.py scan      # 磁盘扫描
python3 scripts/mac_cleanup.py plan      # 清理计划
python3 scripts/mac_cleanup.py explain   # 自然语言解释
python3 scripts/mac_cleanup.py growth    # 30天增长分析
python3 scripts/mac_cleanup.py clean --dry-run  # 模拟清理
```

## 清理规则

### Green（安全清理，无需确认）
- npm cache (`~/.npm/_cacache`)
- pip cache (`~/Library/Caches/pip`)
- Homebrew cache (`~/Library/Caches/Homebrew`)
- VSCode/Chrome cache
- `.DS_Store` files
- macOS Trash (`~/.Trash`)
- `*.dmg/*.zip/*.pkg` in Downloads older than 30 days
- `*.incomplete` download files in oMLX
- `__pycache__` directories
- Logs older than 30 days

### Yellow（需人工确认）
- Downloads files > 60 days old
- Docker dangling images
- Large log files (> 100MB)
- Old exported videos
- Desktop clutter

### Red（绝不清理）
- `~/.openclaw` — OpenClaw 运行时
- `~/.claude` — Claude CLI 配置和会话
- `~/.ssh` — SSH 密钥
- Shell rc files (`.zshrc`, `.bashrc`, `.profile`)
- API keys / `.env` files
- `~/Library/Application Support/tidalab` — Clash/土星通信
- Docker.raw — sparse file, 不能按逻辑大小判断！
- `~/.omlx/models` — 活跃模型权重
- `~/.omlx/cache` — 推理缓存（默认不清）
- Active project folders
- Docker volumes

## 禁止事项

1. **禁止 kill 进程**: openclaw, claude, clash, mihomo, sing-box
2. **禁止 sudo purge**: 可能导致系统不稳定
3. **禁止 reboot**: 生产环境
4. **禁止删除 Red 路径**: 无论磁盘多满
5. **禁止按 Docker.raw 逻辑大小 (228GB) 判断**: 实际只占 ~2GB
6. **禁止不经确认执行 clean --apply**: 当前版本硬编码阻止
7. **禁止修改 shell rc 文件**: 除非用户明确要求

## 事故经验

### 2026-06: Docker.raw 误判
- `ls -lh` 显示 228GB，实际 `du -sh` 只有 2GB
- 原因: APFS sparse file, logical size ≠ disk usage
- 教训: 永远用 `du -sh` 或 `stat st_blocks * 512` 判断真实占用

### 2026-06: df -h / 误报
- `df -h /` 显示 21% used (只报 system snapshot)
- 实际 `/System/Volumes/Data` 是 79% used
- 教训: macOS APFS 必须查 Data volume

### 2026-06: 清理导致链路异常
- 此前清理过程导致 OpenClaw/Claude 链路异常
- 教训: 保守操作，先 dry-run，再人工确认

### 2026-06: oMLX cache 增长
- oMLX cache 30 天增长 ~59GB
- 是磁盘压力主要来源
- 但不能默认删除（影响推理性能）
