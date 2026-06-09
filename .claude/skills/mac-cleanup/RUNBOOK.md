# Mac Cleanup Runbook

## 历史事实

### 环境
- Mac mini M4, macOS, APFS 245.1 GB container
- 生产服务: OpenClaw, Claude Code, Risk Intel, oMLX, Docker (intermittent), 土星通信/Clash, SSH

### 2026-06 事件时间线
1. 50+ 天 uptime，磁盘从 ~50GB free 降至 ~44GB free
2. oMLX cache 30 天增长 59GB（视觉特征缓存 + KV cache）
3. sf6 项目 _trash_staging 积累 22GB 废弃视频
4. npm cache 积累 2.2GB
5. Codex 任务冲突，cleanup 工具开发转由 Opus 接手
6. 发现 Docker.raw 被错误报告为 228GB（实际 2GB sparse）
7. 发现 `df -h /` 报告 21%（只含 system snapshot），实际 79%
8. 安全清理 sf6 trash (22GB) + npm cache (2.2GB) + oMLX incomplete (1.1GB)
9. 释放 25GB，磁盘从 51Gi free → 76Gi free

### 已清理项
- sf6-fightstyle-lab/output/ep02_assets/_trash_staging_2026_05_ep02_cleanup (22 GB)
- ~/.npm/_cacache (2.2 GB)
- ~/.omlx/models/Qwen2.5-VL-7B-Instruct-4bit/.cache/.../...incomplete (1.1 GB)

### 不能清理的关键项
- oMLX cache (55GB) — 清除后推理需重建，耗时数天
- oMLX models (14GB) — 当前活跃使用中
- Docker.raw — sparse file, 实际 2GB, 不构成压力
- OpenClaw/Claude/SSH 配置 — 生产链路

## 错误风险提醒

| 风险 | 错误做法 | 正确做法 |
|------|----------|----------|
| Docker.raw 误判 | 看 ls -lh 228GB 就删 | 用 du -sh 确认 2GB |
| 磁盘统计误读 | 用 df -h / (21%) | 用 df -h /System/Volumes/Data (79%) |
| oMLX cache 清理 | 默认全删 55GB | 先确认是否影响推理任务 |
| 进程 kill | kill openclaw/claude | 绝不 kill |
| shell rc 修改 | 覆盖 .zshrc | 不修改 |

## 日常使用

### 一键巡检
```bash
bash ~/cleanup.sh
```

### 完整命令集
```bash
cd /Users/joppyao/.openclaw/workspace/agent-site
python3 scripts/mac_cleanup.py doctor     # 检查服务状态
python3 scripts/mac_cleanup.py scan       # 完整磁盘扫描
python3 scripts/mac_cleanup.py plan       # 清理计划
python3 scripts/mac_cleanup.py explain    # 自然语言说明
python3 scripts/mac_cleanup.py growth     # 30天增长
python3 scripts/mac_cleanup.py clean --dry-run  # 模拟
```

## 如何把报告发给下一个模型

如果当前模型会话结束或失忆，新模型接手时：

1. 告诉新模型先读取 skill:
   ```
   请阅读 /Users/joppyao/.openclaw/workspace/agent-site/.claude/skills/mac-cleanup/SKILL.md
   ```

2. 运行诊断:
   ```
   bash ~/cleanup.sh
   ```

3. 查看历史报告:
   ```
   ls /Users/joppyao/.openclaw/workspace/agent-site/docs/mac_cleanup_*.md
   cat docs/disk_forensics_2026-06.md
   ```

4. 如需清理，遵循 SKILL.md 中的 Green/Yellow/Red 规则

## 避免再次误判的检查清单

- [ ] 大文件是否为 sparse? → 用 `du -sh` 而非 `ls -lh`
- [ ] df 是否指向正确 volume? → 用 `/System/Volumes/Data`
- [ ] 目标路径是否在 PROTECTED_PATHS 中? → 检查 mac_cleanup.py
- [ ] 是否会影响运行中服务? → 先 doctor 确认
- [ ] 是否有 _trash_staging 标记? → 可安全删除
- [ ] 清理前是否 dry-run? → 必须先 dry-run
