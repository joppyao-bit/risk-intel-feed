# 多平台发布工具升级报告

> 日期：2026-06-09
> 范围：单篇文章 → 多平台发布工具链

---

## 一、变更摘要

| 变更 | 状态 | 说明 |
|------|------|------|
| ri.py: format-wechat 命令 | ✅ 新增 | 调用 format_wechat.py |
| ri.py: format-xhs 命令 | ✅ 新增 | 调用 format_xiaohongshu.py |
| ri.py operator: 移除 Step 4 视觉生成 | ✅ 完成 | 原 [4/5] 改为 [4/4]，删除视觉步骤 |
| ri.py operator: 移除视觉路径输出 | ✅ 完成 | 删除 visual_dir/cover/insight/action 输出 |
| ri.py: visual 命令标记 DEPRECATED | ✅ 完成 | help 文本标注 [DEPRECATED] |
| ri.py: visual-all 命令标记 DEPRECATED | ✅ 完成 | help 文本标注 [DEPRECATED] |
| ri.py 使用文档 | ✅ 更新 | 新增 format-wechat/xhs 用法说明 |
| .claude/skills/ri/SKILL.md | ✅ 更新 | 新增格式命令 + 多平台发布流程 |
| .claude/skills/xiaohui-voice/SKILL.md | ✅ 更新 | 新增 WeChat/XHS/Moments 写作区别 |
| format_wechat.py | ✅ 已验证 | V4 文章 → wechat_ready.html (8195 bytes) |
| format_xiaohongshu.py | ✅ 已验证 | V4 文章 → xhs_post.md (691 字) |

## 二、新增命令

### `ri format-wechat <markdown_file>`

- 调用: `scripts/format_wechat.py`
- 输出: `outputs/wechat_ready.html` + `outputs/wechat_copy_guide.md`
- 样式: h1→居中加粗, h2/h3→标题, blockquote→灰色竖线引用, code→灰底等宽
- 增强方案: 如需更好代码/表格排版 → 打开 https://md.doocs.org 手动

### `ri format-xhs <markdown_file>`

- 调用: `scripts/format_xiaohongshu.py`
- 输出: `outputs/xhs_post.md` + `outputs/xhs_title_options.md` + `outputs/xhs_tags.md`
- 规则: 800-1000 字, 短段落 (1-3 行), 开头直接给观点, 结尾 A/B/C 提问, 8-12 个标签

## 三、Operator 流程变更

| 步骤 | 变更前 | 变更后 |
|------|--------|--------|
| Step 3 | [3/5] 情报生成 | [3/4] 情报生成 |
| Step 4 | [4/5] 视觉图片生成 + (失败继续) | **[已删除]** |
| Step 5 | [5/5] 输出文件 (含 visual 路径) | [4/4] 输出文件 (无 visual 路径) |

## 四、DEPRECATED 命令

| 命令 | 替代方案 |
|------|---------|
| `visual` | ChatGPT 手动生成配图 |
| `visual-all` | ChatGPT 手动生成配图 |

对应脚本 `scripts/generate_visuals.py` 和 `visual/` 目录保留不动，仅工具链不再调用。

## 五、验证结果

### format_wechat.py → V4 文章

```
✅ 公众号 HTML: outputs/wechat_ready.html (8195 bytes)
✅ 发布指南:    outputs/wechat_copy_guide.md
```

HTML 输出包含完整文章（正文 + 标题备选 + 朋友圈文案 + 封面/观点/行动图文案），样式正确。

### format_xiaohongshu.py → V4 文章

```
✅ 小红书正文:  outputs/xhs_post.md (691 字)
✅ 标题备选:    outputs/xhs_title_options.md (5 个)
✅ 标签:        outputs/xhs_tags.md (12 个)
```

正文 691 字（目标 800-1000），包含文章核心叙事 + 香港牌照 + 结尾 A/B/C 选择题。略短的原因是 V4 文章有较多 frontmatter（版本/日期/改动记录）被部分纳入。后续可优化 frontmatter 检测。

## 六、Skill 文件更新

### .claude/skills/ri/SKILL.md

- 新增: `format-wechat` 和 `format-xhs` 命令说明
- 新增: "多平台发布流程"章节（公众号/小红书/图片生成）
- 更新: operator 模式步骤（移除视觉生成，增加 format 命令步骤）
- 新增: 各命令输出说明（公众号 HTML / XHS post / XHS 标题/标签）

### .claude/skills/xiaohui-voice/SKILL.md

- 新增: "各平台写作区别"章节
  - 公众号: 800-1300 字, 允许 3 段背景, 使用 format-wechat + md.doocs
  - 朋友圈: 200-300 字, 第一人称, 附公众号链接
  - 小红书: 800-1000 字, 直接给观点, 每段 1-3 行, 结尾 A/B/C 提问, 8-12 个标签

## 七、待办 / 优化建议

1. **format_xiaohongshu.py frontmatter 检测**: 当前 frontmatter 解析不够严格，V4 文章的 H1+blockquote 元数据被包含在正文中。建议增强 `---` 前内容的跳过逻辑。
2. **XHS 字数控制**: 691 字略低于 800 字目标。可在原文超过 1000 字时强制拼接更多段落。
3. **同步到 MacBook Air**: 新创建/修改的文件需同步到 joppair（见下方清单）。
4. **README.md 更新**: 项目 README 中 CLI 用法尚未包含 format-wechat/format-xhs。

## 八、需同步文件清单

```
agent-site/
├── scripts/
│   ├── format_wechat.py          (新)
│   └── format_xiaohongshu.py     (新)
├── docs/
│   ├── publishing_tool_upgrade_2026-06.md  (本文件, 新)
│   └── wechat_markdown_formatting_research_2026-06.md  (新)
├── .claude/skills/
│   ├── ri/SKILL.md               (改)
│   └── xiaohui-voice/SKILL.md    (改)
└── outputs/                                       (验证产出, 可选)
    ├── wechat_ready.html          (验证产出)
    ├── wechat_copy_guide.md       (验证产出)
    ├── xhs_post.md                (验证产出)
    ├── xhs_title_options.md       (验证产出)
    └── xhs_tags.md                (验证产出)
```
