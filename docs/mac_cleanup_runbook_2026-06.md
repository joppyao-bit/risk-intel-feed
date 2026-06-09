# Mac Mini 清理运维手册 (Runbook)

**最后更新:** 2026-06-09
**适用环境:** Mac mini M4, macOS, APFS 245.1 GB

---

## 日常一键运行

```bash
# 最简单的方式
bash ~/cleanup.sh

# 或添加 alias 到 .zshrc（可选，需手动）:
# alias cleanup='bash ~/cleanup.sh'
```

`cleanup.sh` 会依次运行 doctor → plan → dry-run，不会删除任何文件。

---

## 每周巡检流程

1. **运行诊断:**
   ```bash
   bash ~/cleanup.sh
   ```

2. **查看增长趋势:**
   ```bash
   python3 /Users/joppyao/.openclaw/workspace/agent-site/scripts/mac_cleanup.py growth
   ```

3. **判断是否需要清理:**
   - Free > 50 GB: 无需操作
   - Free 20-50 GB: 关注增长趋势，清理 Green 项
   - Free < 20 GB: 立即清理 Green + 评估 Yellow
   - Free < 10 GB: 紧急处理，考虑 oMLX cache 清理

4. **如需清理:**
   - 先确认 dry-run 输出
   - Green 项可直接用对应命令清理
   - Yellow 项逐项确认

---

## 磁盘阈值

| 可用空间 | 状态 | 建议动作 |
|----------|------|----------|
| > 50 GB | 健康 | 无需操作 |
| 20-50 GB | 关注 | 清理 Green 项 |
| 10-20 GB | 警告 | Green + Yellow 清理 |
| < 10 GB | 紧急 | 考虑 oMLX cache partial clear |

---

## 哪些项可以清

### 随时可清 (Green)
```bash
npm cache clean --force                    # npm cache
pip cache purge                            # pip cache
brew cleanup --prune=0                     # Homebrew cache
rm -rf ~/Library/Caches/Google/Chrome/*    # Chrome cache
rm -rf ~/Library/Application\ Support/Code/Cache/*  # VSCode cache
find ~/ -name ".DS_Store" -delete          # .DS_Store
rm -rf ~/.Trash/*                          # Trash
```

### 需确认 (Yellow)
```bash
# 旧安装包（逐个确认）
ls -lh ~/Downloads/*.dmg ~/Downloads/*.zip ~/Downloads/*.pkg
# Docker dangling
docker image prune
# 旧日志
find ~/Library/Logs -size +100M -mtime +30
```

---

## 哪些项不能动

| 路径 | 原因 |
|------|------|
| `~/.openclaw` | OpenClaw 运行时，删了服务挂 |
| `~/.claude` | Claude 配置和会话历史 |
| `~/.ssh` | SSH 密钥，删了无法远程 |
| `~/.zshrc` 等 | Shell 配置 |
| `~/Library/Application Support/tidalab` | Clash/土星通信数据 |
| `Docker.raw` | Sparse file, 实际只占 2GB |
| `~/.omlx/models` | 活跃推理模型 |
| `~/.omlx/cache` | 推理缓存（除非紧急）|

---

## 如何把报告发给下一个模型

当模型失忆或切换时，给新模型的 prompt:

```
请先阅读以下文件了解磁盘状况：
1. /Users/joppyao/.openclaw/workspace/agent-site/.claude/skills/mac-cleanup/SKILL.md
2. /Users/joppyao/.openclaw/workspace/agent-site/.claude/skills/mac-cleanup/RUNBOOK.md

然后运行：
bash ~/cleanup.sh

基于输出判断是否需要清理。遵循 Green/Yellow/Red 规则。
```

或者更简单：
```
运行 bash ~/cleanup.sh，然后参考 .claude/skills/mac-cleanup/ 中的规则处理。
```

---

## 避免再次误判

### Docker.raw
```bash
# 错误做法（会显示 228GB）:
ls -lh ~/Library/Containers/com.docker.docker/Data/vms/0/data/Docker.raw

# 正确做法（显示真实 ~2GB）:
du -sh ~/Library/Containers/com.docker.docker/Data/vms/0/data/Docker.raw
```

### 磁盘统计
```bash
# 错误做法（只显示系统快照卷 21%）:
df -h /

# 正确做法（显示用户数据卷 真实占用）:
df -h /System/Volumes/Data
```

### oMLX cache
- 55GB cache 是正常的（视觉特征 + KV cache）
- 30 天可增长 ~59GB
- 不能默认删除
- 紧急时可部分清理: `rm -rf ~/.omlx/cache/vision_features/*`（影响 VL 推理）

---

## 快速参考

```bash
# 一键诊断
bash ~/cleanup.sh

# 单命令
python3 ~/…/agent-site/scripts/mac_cleanup.py doctor
python3 ~/…/agent-site/scripts/mac_cleanup.py scan
python3 ~/…/agent-site/scripts/mac_cleanup.py plan
python3 ~/…/agent-site/scripts/mac_cleanup.py explain
python3 ~/…/agent-site/scripts/mac_cleanup.py growth
python3 ~/…/agent-site/scripts/mac_cleanup.py clean --dry-run

# 真实磁盘空间
df -h /System/Volumes/Data

# 检查 sparse file
du -sh <file>  # vs  ls -lh <file>
```
