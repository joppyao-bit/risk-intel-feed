# Mac Mini 清理执行报告

**日期:** 2026-06-09 13:43 CST
**操作者:** Opus Agent (ppio/pa/claude-opus-4-6)
**Git commit:** 见末尾

---

## 清理前后对比

| 指标 | 清理前 | 清理后 | 变化 |
|------|--------|--------|------|
| Data volume Used | 156 Gi | 131 Gi | **-25 Gi** |
| Data volume Free | 51 Gi | 76 Gi | **+25 Gi** |
| Capacity | 76% | 64% | -12% |

---

## 执行明细

| 项目 | 路径 | 释放量 | 命令 |
|------|------|--------|------|
| sf6 _trash_staging | ~/projects/sf6-fightstyle-lab/output/ep02_assets/_trash_staging_2026_05_ep02_cleanup | **22 GB** | rm -rf |
| oMLX incomplete | ~/.omlx/models/Qwen2.5-VL-7B-Instruct-4bit/.cache/…incomplete | **1.1 GB** | rm -f |
| npm cache | ~/.npm/_cacache | **2.2 GB** | npm cache clean --force |
| **合计释放** | | **~25.3 GB** | |

---

## 安全确认

- ✅ oMLX models — 未删除
- ✅ oMLX cache (55GB hex shards) — 未删除
- ✅ OpenClaw — 未删除
- ✅ Claude config — 未删除
- ✅ Docker.raw — 未删除
- ✅ 无进程被 kill
- ✅ 无 reboot

---

## 清理后当前 Top20 大目录

| # | 大小 | 路径 |
|---|------|------|
| 1 | 103 GB | ~/ (Home 总量) |
| 2 | 61 GB | ~/.omlx |
| 3 | 55 GB | ~/.omlx/cache |
| 4 | 16 GB | ~/projects/sf6-fightstyle-lab |
| 5 | 16 GB | ~/projects |
| 6 | 10 GB | ~/.omlx/cache/vision_features |
| 7 | 9.2 GB | ~/Library |
| 8 | 8.0 GB | ~/projects/sf6-fightstyle-lab/output |
| 9 | 6.2 GB | ~/.omlx/models |
| 10 | 5.3 GB | ~/.omlx/models/Qwen2.5-VL-7B-4bit |
| 11 | 4.0 GB | ~/projects/sf6-fightstyle-lab/data |
| 12 | 3.6 GB | ~/Downloads |
| 13 | 3.3 GB | ~/Library/Caches |
| 14 | 3.3 GB | ~/.omlx/cache/d |
| 15 | 3.1 GB | ~/.omlx/cache/5 |
| 16 | 3.0 GB | ~/.omlx/cache/0 |
| 17 | 3.0 GB | ~/.omlx/cache/8 |
| 18 | 3.0 GB | ~/.omlx/cache/f |
| 19 | 2.9 GB | ~/.omlx/cache/7 |
| 20 | 2.9 GB | ~/.omlx/cache/e |

---

## 清理后当前 Top20 大文件

| # | 大小 | 文件 | 备注 |
|---|------|------|------|
| 1 | 5.0 GB | ~/.omlx/models/Qwen2.5-VL-7B-4bit/model-00001.safetensors | 模型 |
| 2 | 2.3 GB | sf6…/highfreq_event_overlay_preview.mp4 | 项目输出 |
| 3 | 2.0 GB / 228 GB | Docker.raw | SPARSE |
| 4 | 1.9 GB | sf6…/data/local_recordings/test3/source.mp4 | 录制 |
| 5 | 1.8 GB | sf6…/data/local_recordings/test4/source.mp4 | 录制 |
| 6 | 961 MB | ~/.omlx/models/Hy-MT2-1.8B-4bit/model.safetensors | 模型 |
| 7 | 683 MB | ~/Library/…/Google/crx_cache/… | Chrome 扩展 |
| 8 | 445 MB | ~/Library/…/aerials/…mov | macOS 壁纸 |
| 9 | 352 MB | ~/Library/Caches/VSCode.ShipIt/…Electron | VSCode 更新 |
| 10 | 340 MB | ~/Downloads/Godot.app/…/Godot | Godot |
| 11 | 331 MB | ~/Downloads/外卡/[Huifu] IC+.mp4 | 培训视频 |
| 12 | 325 MB | sf6…/distance_overlay_preview.mp4 | 可视化 |
| 13 | 321 MB | sf6…/situation_overlay_preview.mp4 | 可视化 |
| 14 | 292 MB | ~/.omlx/models/Qwen2.5-VL-7B-4bit/model-00002.safetensors | 模型 |
| 15 | 241 MB | ~/Downloads/VSCode-darwin-universal.dmg | 安装包 |
| 16 | 233 MB | ~/.openclaw/…/sherpa-onnx-paraformer/model.int8.onnx | ASR 模型 |
| 17 | 232 MB | ~/Downloads/googlechrome.dmg | 安装包 |
| 18 | 228 MB | ~/.openclaw/…/sherpa-onnx-sense-voice/model.int8.onnx | ASR 模型 |
| 19 | 225 MB | ~/Downloads/Termius.dmg | 安装包 |
| 20 | 219 MB | ~/Downloads/openclaw/.git/…pack | OpenClaw 源码 |

---

## 当前磁盘状态

```
APFS Container: 245.1 GB
Data Volume:    131 GB used (64%)
Free Space:     76 GB
```

系统健康: OpenClaw ✓, Claude ✓, Memory 84% free, Swap 0

---

## 剩余可清理 (Green)

| 项目 | 大小 |
|------|------|
| pip cache | 710 MB |
| Old DMG/ZIP (>30d) | 894 MB |
| Homebrew cache | 92 MB |
| Chrome/VSCode cache | 10 MB |
| **合计** | **1.7 GB** |

如需进一步释放，oMLX cache (55 GB) 是最大目标，但清除会影响推理性能。
