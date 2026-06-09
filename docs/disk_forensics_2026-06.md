# Mac Mini 磁盘归因分析

**日期:** 2026-06-09
**操作者:** Opus Agent
**环境:** Mac mini M4, macOS, APFS 245.1 GB container
**磁盘状态:** 162.4 GB used (79%), **44 GB free** (Data volume)

---

## 1. Home 目录 Top50 大目录 (du -d3, 实际磁盘块)

| # | 大小 | 路径 | 备注 |
|---|------|------|------|
| 1 | 135 GB | ~/  | Home 总量 |
| 2 | 69 GB | ~/.omlx | MLX 本地推理 |
| 3 | 55 GB | ~/.omlx/cache | 推理缓存 (hex sharded) |
| 4 | 38 GB | ~/projects/sf6-fightstyle-lab | SF6 项目 |
| 5 | 38 GB | ~/projects | 项目总量 |
| 6 | 30 GB | ~/projects/sf6…/output | SF6 输出 |
| 7 | 14 GB | ~/.omlx/models | MLX 模型权重 |
| 8 | 10 GB | ~/.omlx/cache/vision_features | 视觉特征缓存 |
| 9 | 9.2 GB | ~/Library | 系统库 |
| 10 | 6.4 GB | ~/.omlx/models/Qwen2.5-VL-7B-4bit | VL 模型 |
| 11 | 5.6 GB | ~/.omlx/models/Qwen3.5-9B-4bit | 文本模型 |
| 12 | 4.0 GB | ~/projects/sf6…/data | SF6 原始数据 |
| 13 | 3.6 GB | ~/Downloads | 下载 |
| 14 | 3.3 GB | ~/Library/Caches | 缓存总量 |
| 15 | 3.3 GB | ~/.omlx/cache/d | hex shard |
| 16 | 3.1 GB | ~/.omlx/cache/5 | hex shard |
| 17 | 3.0 GB | ~/.omlx/cache/0 | hex shard |
| 18 | 3.0 GB | ~/.omlx/cache/8 | hex shard |
| 19 | 3.0 GB | ~/.omlx/cache/f | hex shard |
| 20 | 2.9 GB | ~/.omlx/cache/7 | hex shard |
| 21 | 2.9 GB | ~/.omlx/cache/e | hex shard |
| 22 | 2.9 GB | ~/.omlx/cache/3 | hex shard |
| 23 | 2.8 GB | ~/.omlx/cache/a | hex shard |
| 24 | 2.7 GB | ~/Library/Containers | App containers |
| 25 | 2.7 GB | ~/.omlx/cache/1 | hex shard |
| 26 | 2.7 GB | ~/.omlx/cache/4 | hex shard |
| 27 | 2.6 GB | ~/.npm | npm 包管理 |
| 28 | 2.6 GB | ~/.omlx/cache/c | hex shard |
| 29 | 2.6 GB | ~/.omlx/cache/2 | hex shard |
| 30 | 2.6 GB | ~/.omlx/cache/6 | hex shard |
| 31 | 2.5 GB | ~/.omlx/cache/b | hex shard |
| 32 | 2.4 GB | ~/.omlx/cache/9 | hex shard |
| 33 | 2.3 GB | ~/Library/Application Support | |
| 34 | 2.3 GB | ~/projects/sf6…/.git | Git objects |
| 35 | 2.2 GB | ~/.npm/_cacache | npm cache |
| 36 | 2.2 GB | ~/.npm/_cacache/content-v2 | |
| 37 | 2.2 GB | ~/.openclaw | OpenClaw 总量 |
| 38 | 2.0 GB | ~/Library/Containers/com.docker.docker | Docker (sparse) |
| 39 | 1.7 GB | ~/Library/Application Support/Google | Chrome/Updater |
| 40 | 1.6 GB | ~/projects/sf6…/input | SF6 输入 |
| 41 | 1.5 GB | ~/ComfyUI-new | ComfyUI |
| 42 | 1.4 GB | ~/.pinchtab | Pinchtab browser |
| 43 | 1.4 GB | ~/.pinchtab/profiles/default | |
| 44 | 1.1 GB | ~/Downloads/openclaw | OpenClaw 源码 |
| 45 | 1.0 GB | ~/Library/Caches/com.microsoft.VSCode.ShipIt | VSCode 更新 |
| 46 | 974 MB | ~/.omlx/models/Hy-MT2-1.8B-4bit | 翻译模型 |
| 47 | 874 MB | ~/.cache | 通用缓存 |
| 48 | 818 MB | ~/Downloads/外卡 | 外卡培训视频 |
| 49 | 712 MB | ~/Library/Caches/pip | pip 缓存 |
| 50 | 683 MB | ~/Library/Application Support/Google/GoogleUpdater/crx_cache | Chrome 扩展缓存 |


---

## 2. Top50 大文件 (按实际磁盘占用)

| # | Disk | Logical | 文件 | 备注 |
|---|------|---------|------|------|
| 1 | **2.0 GB** | 228.3 GB | ~/Library/…/Docker.raw | SPARSE, 实占2G |
| 2 | 5.0 GB | 5.0 GB | ~/.omlx/models/Qwen3.5-9B-4bit/model-00001.safetensors | 模型权重 |
| 3 | 5.0 GB | 5.0 GB | ~/.omlx/models/Qwen2.5-VL-7B-4bit/model-00001.safetensors | 模型权重 |
| 4 | 2.3 GB | 2.3 GB | sf6…/highfreq_event_overlay_preview.mp4 | SF6 视频 |
| 5 | 1.9 GB | 1.9 GB | sf6…/data/local_recordings/test3/source.mp4 | SF6 源视频 |
| 6 | 1.8 GB | 1.8 GB | sf6…/data/local_recordings/test4/source.mp4 | SF6 源视频 |
| 7 | 1.2 GB | 1.2 GB | ~/.omlx/models/Qwen2.5-VL-7B-4bit/.cache/…incomplete | 下载中断 |
| 8 | 1.0 GB | 1.0 GB | ~/.omlx/models/Hy-MT2-1.8B-4bit/model.safetensors | 翻译模型 |
| 9 | 927 MB | 927 MB | sf6…/_trash_staging/…/base.mp4 (x2) | 废弃视频 |
| 10 | 778 MB | 778 MB | sf6…/_trash_staging/…/assembled.mp4 | 废弃视频 |
| 11 | 717 MB | 717 MB | ~/Library/…/Google/crx_cache/… | Chrome 扩展 |
| 12 | 707 MB | 707 MB | sf6…/_trash_staging/…/appreciation_video.mp4 | 废弃视频 |
| 13 | 707 MB | 707 MB | sf6…/_trash_staging/…/final_annotated.mp4 | 废弃视频 |
| 14 | 627 MB | 627 MB | sf6…/_trash_staging/…v3/appreciation_full.mp4 | 废弃视频 |
| 15 | 627 MB | 627 MB | sf6…/_trash_staging/…v3/.work/assembled_v3.mp4 | 废弃视频 |
| 16 | 571 MB | 571 MB | sf6…/_trash_staging/…v4/full_commentary.mp4 | 废弃视频 |
| 17 | 573 MB | 573 MB | ~/.omlx/models/Qwen3.5-9B-4bit/model-00002.safetensors | 模型权重 |
| 18 | 467 MB | 467 MB | ~/Library/…/aerials/videos/…mov | macOS 壁纸动画 |
| 19 | 387 MB | 387 MB | sf6…/_trash_staging/…seg_06.mp4 | 废弃视频 |
| 20 | 384 MB | 384 MB | sf6…/_trash_staging/ep02_assembly_test_v3.mp4 | 废弃视频 |
| 21 | 374 MB | 374 MB | sf6…/_trash_staging/ep02_assembly_test_v2.mp4 | 废弃视频 |
| 22 | 370 MB | 370 MB | sf6…/_trash_staging/ep02_assembly_test_v1.mp4 | 废弃视频 |
| 23 | 369 MB | 369 MB | ~/Library/Caches/VSCode.ShipIt/…Electron Framework | VSCode 更新 |
| 24 | 356 MB | 356 MB | ~/Downloads/Godot.app/…/Godot | Godot 引擎 |
| 25 | 347 MB | 347 MB | ~/Downloads/外卡/[Huifu] IC+ Financial.mp4 | 培训视频 |
| 26 | 341 MB | 341 MB | sf6…/distance_overlay_preview.mp4 | SF6 可视化 |
| 27 | 336 MB | 336 MB | sf6…/situation_overlay_preview.mp4 | SF6 可视化 |
| 28 | 334 MB | 334 MB | sf6…/_trash_staging/ep02_rough_cut_v1.mp4 | 废弃视频 |
| 29 | 325 MB | 325 MB | sf6…/_trash_staging/ep02_rough_cut_v1_1.mp4 | 废弃视频 |
| 30 | 321 MB | 321 MB | sf6…/_trash_staging/ep02_clean_rough_cut_v1.mp4 | 废弃视频 |
| 31-50 | 150-314 MB | ... | sf6 _trash_staging 中多个 mp4 + playwright + models | ... |

**关键发现:** Top50 大文件中，约 **25+ 个来自 sf6 _trash_staging** 目录（已标记为废弃）。


---

## 3. 最近30天增长最快目录

基于 `find -mtime -30` 统计新增/修改文件总量：

| # | 30天新增量 | 目录 | 备注 |
|---|-----------|------|------|
| 1 | ~59 GB | ~/.omlx | 推理缓存持续增长 |
| 2 | ~36 GB | ~/projects | sf6 输出 |
| 3 | 1.3 GB | ~/.pinchtab | 浏览器 profile |
| 4 | 494 MB | ~/Downloads | 新下载 |
| 5 | 346 MB | ~/.claude | Claude 会话日志 |
| 6 | 333 MB | ~/.npm | npm 包更新 |
| 7 | 320 MB | ~/.claude.bak… | Claude 备份 |
| 8 | 287 MB | ~/.openclaw | OpenClaw 运行数据 |
| 9 | 265 MB | ~/.npm-global | 全局 npm |
| 10 | 174 MB | ~/.n | node 版本 |

**结论:** oMLX cache 是近 30 天磁盘增长的主要来源 (59 GB)。

---

## 4. OpenClaw 占用明细 (2.2 GB)

| 路径 | 大小 | 说明 |
|------|------|------|
| ~/.openclaw/agents/minimax-agent | 1.5 GB | minimax agent (含 sherpa-onnx 模型) |
| ~/.openclaw/workspace/open-xiaoai-bridge | 1.2 GB | 小爱音箱桥接项目 |
| ~/.openclaw/browser/openclaw | 1.3 GB | 内置浏览器 profile |
| ~/.openclaw/agents/main | 280 MB | 主 agent |
| ~/.openclaw/workspace/agent-site | 51 MB | 当前站点 |
| ~/.openclaw/tmp | 22 MB | 编译缓存 |
| ~/.openclaw/media | 19 MB | 媒体文件 |
| ~/.openclaw/agents/ppio-codex-agent | 15 MB | |
| ~/.openclaw/agents/ppio-opus-agent | 7 MB | 当前 agent |
| 其他 | ~50 MB | |

**minimax-agent 详细:**
- workspace/projects/xiaomi-speaker-bridge/models: ~1.2 GB (sherpa-onnx ASR 模型)
- sessions/: 363 MB

---

## 5. oMLX 占用明细 (62 GB)

| 路径 | 大小 | 说明 |
|------|------|------|
| **cache/ (hex sharded)** | **55 GB** | 推理缓存，16 个 hex 目录 |
| cache/vision_features | 10 GB | VL 模型视觉特征 |
| cache/[0-f] (each) | 2.4-3.3 GB | hash 分片 KV 缓存 |
| **models/** | **14 GB** | |
| models/Qwen2.5-VL-7B-Instruct-4bit | 6.4 GB | 视觉语言模型 |
| models/Qwen3.5-9B-MLX-4bit | 5.6 GB | 文本模型 (当前使用) |
| models/Hy-MT2-1.8B-4bit | 974 MB | 翻译模型 |
| models/Qwen2.5-VL…/.cache/…incomplete | 1.2 GB | **下载中断残留** |
| models/mlx-community/ | 0 B | 空目录 |
| models/Hy-MT2-7B-oQ4 | 8 KB | 空/占位 |

**关键洞察:**
- cache/ 55 GB 是推理 KV cache，理论上可以重建但需时间
- 1.2 GB `.incomplete` 文件是失败的下载残留，**可安全删除**
- vision_features 10 GB 是视频分析缓存，清除后需重新推理

---

## 6. sf6-fightstyle-lab 占用明细 (38 GB)

| 路径 | 大小 | 说明 |
|------|------|------|
| **output/ep02_assets/_trash_staging** | **22 GB** | ⚠️ 已标记废弃 |
| output/ep02_assets/local_test4 | 1.5 GB | 当前测试 |
| output/situation_timeline | 5.7 GB | 形势时间线可视化 |
| output/context_clips | 2.0 GB | 上下文片段 |
| output/clips | 1.9 GB | 剪辑片段 |
| output/game_overlay_reader | 1.2 GB | 游戏覆盖层读取 |
| output/distance_timeline | 949 MB | 距离时间线 |
| output/video_exports | 908 MB | 导出视频 |
| data/local_recordings | 7.5 GB | 本地录制 (test3: 1.9G, test4: 1.8G) |
| input/ | 3.2 GB | 输入素材 |
| .git/objects | 2.3 GB | Git 历史 |

**_trash_staging 详细 (22 GB):**
| 子目录 | 大小 |
|--------|------|
| uncertain_review_2026_05 | 9.7 GB |
| ep02_rough_cut_v1 | 3.5 GB |
| ep02_rough_cut_v1_1 | 3.4 GB |
| ep02_rough_cut_v1_2 | 1.3 GB |
| ep02_packaging_handoff_v1 | 833 MB |
| ep02_assembly_test_v1/v2/v3/v3_2-v3_6 | ~4 GB |

**这 22 GB 的 _trash_staging 是此次分析中最确定的可释放空间。**


---

## 7. 可释放空间排序 (按确定性)

### Tier 1: 高确定性，可立即释放

| # | 项目 | 大小 | 风险 | 说明 |
|---|------|------|------|------|
| 1 | sf6 _trash_staging | **22 GB** | 低 | 已标记废弃，名称含 "trash" |
| 2 | npm cache (~/.npm/_cacache) | 2.2 GB | 无 | 可随时重新下载 |
| 3 | oMLX incomplete 下载 | 1.2 GB | 无 | 下载中断残留文件 |
| 4 | pip cache | 712 MB | 无 | 可随时重新下载 |
| 5 | VSCode ShipIt cache | 1.0 GB | 无 | 旧版更新缓存 |
| 6 | Homebrew cache | 97 MB | 无 | 可随时重新下载 |
| 7 | Old DMG/ZIP in Downloads (>30d) | 894 MB | 低 | googlechrome.dmg, Termius.dmg, VSCode.dmg |
| 8 | .claude.bak.20260601 | 311 MB | 低 | 手动备份，已有 .claude 正式版 |
| **合计** | | **~28.4 GB** | | |

### Tier 2: 需确认后释放

| # | 项目 | 大小 | 风险 | 说明 |
|---|------|------|------|------|
| 1 | oMLX cache (hex shards) | 55 GB | 中 | 清除后推理需重建缓存 |
| 2 | sf6 .git objects | 2.3 GB | 中 | git gc 可压缩，或浅克隆 |
| 3 | Playwright browsers | 528 MB | 低 | 如不再需要可删除 |
| 4 | Google crx_cache | 683 MB | 低 | Chrome 扩展缓存 |
| 5 | ~/Downloads/外卡 (培训视频) | 818 MB | 中 | 是否还需要？ |
| 6 | ~/Downloads/Godot.app | 356 MB | 低 | 如不使用可删除 |
| 7 | ~/Downloads/openclaw (git clone) | 1.1 GB | 低 | 可从 GitHub 重新 clone |
| 8 | ComfyUI-new/venv | 1.5 GB | 中 | 如不使用可删除 |
| 9 | macOS aerials wallpaper video | 467 MB | 低 | 系统壁纸视频 |
| 10 | minimax-agent sherpa-onnx models | 1.2 GB | 中 | 如 xiaomi bridge 不用可删 |
| **合计** | | **~64 GB** | | |

### Tier 3: 不可释放 (生产依赖)

| 项目 | 大小 | 原因 |
|------|------|------|
| oMLX models (活跃) | 12 GB | 当前推理使用中 |
| sf6 active output | 16 GB | 项目活跃产出 |
| sf6 source data | 8 GB | 原始录制素材 |
| OpenClaw core | 2.2 GB | 运行时依赖 |
| Docker.raw (sparse) | 2 GB (实占) | 如需 Docker 则保留 |
| .claude | 358 MB | Claude CLI 会话 |
| .ssh/.zshrc/etc | <1 MB | 配置 |

---

## 8. 总结

```
APFS Container:     245.1 GB
当前已用:           ~198 GB (80.7%)
当前可用:           ~47 GB (19.3%)

Tier 1 可立即释放:  ~28.4 GB  → 释放后可用 ~75 GB
Tier 2 确认后释放:  ~64 GB    → 全释放后可用 ~139 GB
Docker.raw 实占:    2 GB (非 228 GB)
```

### 磁盘压力核心来源

1. **oMLX cache: 55 GB** — 单一最大占用，持续增长 (30天+59GB)
2. **sf6 _trash_staging: 22 GB** — 已确认废弃，最明确的释放目标
3. **sf6 output (活跃): 16 GB** — 项目产出，暂不可释放
4. **oMLX models: 14 GB** — 运行时依赖
5. **各类 cache (npm/pip/brew/playwright/vscode): ~5 GB** — 低风险释放

### 建议优先操作顺序

1. 删除 sf6 `_trash_staging` (22 GB) — 最安全最大收益
2. 清除包管理 cache (npm/pip/brew: 3 GB)
3. 删除 oMLX incomplete 文件 (1.2 GB)
4. 删除旧 DMG/安装包 (894 MB)
5. 删除 .claude.bak (311 MB)
6. 删除 VSCode ShipIt cache (1 GB)
7. **评估** oMLX cache 是否可部分清理 (55 GB 但影响推理性能)
