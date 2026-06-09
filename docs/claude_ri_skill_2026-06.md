# /ri Skill — Claude Code 快捷命令使用手册

> 版本：v1 | 日期：2026-06-05 | 状态：已部署

---

## 一、概述

`/ri` 是 Claude Code 的自定义 Skill（斜杠命令），用于在 Claude Code 会话中直接调用 Risk Intel CLI。

### 工作机制

```
用户在 Claude Code 输入 /ri <subcommand>
        │
        ▼
Claude Code 加载 .claude/skills/ri/SKILL.md
        │
        ▼
SKILL.md 告诉 Claude 如何解释子命令
        │
        ▼
Claude 执行对应的 python3 scripts/ri.py 命令
        │
        ▼
输出结果展示给用户
```

### 安装状态

| 项目 | 状态 |
|------|------|
| Skill 文件位置 | `~/.claude/skills/ri/SKILL.md` |
| 操作员脚本 | `~/.claude/skills/ri/scripts/ri_operator.sh` |
| 是否可用 | ✅ 已部署（立即生效，无需重启） |
| 首次触发方式 | 在 Claude Code 中输入 `/ri status` |

---

## 二、安装（首次部署）

### 2.1 自动安装

Skill 文件已就位。在 Claude Code 中输入 `/ri status` 即可自动触发加载。

### 2.2 手动检查

```bash
# 确认文件存在
ls -la ~/.claude/skills/ri/SKILL.md
ls -la ~/.claude/skills/ri/scripts/ri_operator.sh

# 确认项目 CLI 正常
cd /Users/joppyao/.openclaw/workspace/agent-site && bin/ri status

# 或直接使用 python3
cd /Users/joppyao/.openclaw/workspace/agent-site && python3 scripts/ri.py status
```

---

## 三、命令参考

### 3.1 状态与健康检查

#### `/ri status`

显示 Risk Intel Editor 数据库状态和候选统计。

```
执行: python3 scripts/ri.py status
输出: DB 大小、候选计数（candidate/analyzed/reviewed/published/rejected）
```

每列含义：
- `📥 candidate` — 待处理的候选
- `🔍 analyzed` — 已完成分析的
- `✏️ reviewed` — 已完成人工审查的
- `✅ published` — 已发布的
- `❌ rejected` — 已拒绝的

---

### 3.2 日常操作

#### `/ri daily`

运行每日摘要。

```
执行: python3 scripts/ri.py daily --limit 10
输出: DB状态 + 最新导入 + 活跃候选列表 + 公众号/周报推荐
输出中包含 Recommended Next Steps
```

---

#### `/ri weekly`

运行每周推荐。

```
执行: python3 scripts/ri.py weekly --limit 20
输出: 按 Relevance Score 排序的候选列表 + 渠道分布 + 周报推荐
```

---

#### `/ri list`

列出所有候选。

```
执行: python3 scripts/ri.py list
输出: 候选 ID、得分、类别、状态、标题
```

---

### 3.3 候选处理

#### `/ri show <id>`

查看候选详细信息。

```
执行: python3 scripts/ri.py show <id>
参数: <id> — Candidate ID（整数）
输出: 完整候选信息（标题、来源、摘要、评分、分类等）

示例:
  /ri show 1    → 查看 Candidate #1 详情
```

---

#### `/ri review <id>`

执行编辑审查。

```
执行: python3 scripts/ri.py review <id>
输出: 编辑建议、评分分析、渠道推荐

⚠️ 此操作不会修改 DB，仅展示审查建议。
```

---

#### `/ri wizard`

启动交互式审查工作流。

```
执行: python3 scripts/ri.py wizard
注意: 这是交互式命令，会提示用户输入。在 Claude Code 中可能不如直接使用
      /ri show + /ri review + /ri extract 组合方便。
```

---

### 3.4 知识抽取

#### `/ri extract <id>`

从候选提取结构化知识事件。

```
执行: python3 scripts/ri.py extract <id>
输出: 知识事件 JSON → knowledge/events/ 目录

文件路径: /Users/joppyao/.openclaw/workspace/agent-site/knowledge/events/<source>_RIE-*.json

⚠️ 抽取结果需要人工验证 event_type、jurisdiction 等字段是否准确。
```

---

#### `/ri knowledge-list`

列出所有已抽取的知识事件。

```
执行: python3 scripts/ri.py knowledge-list
输出: 文件名、事件类型、来源、日期
```

---

#### `/ri knowledge-show <id>`

查看知识事件详细信息。

```
执行: python3 scripts/ri.py knowledge-show <id>
参数: <id> — 事件文件名或部分匹配
输出: 完整事件 JSON

示例:
  /ri knowledge-show ofac    → 匹配 ofac_RIE-*.json
  /ri knowledge-show RIE-123 → 匹配 RIE-123
```

---

#### `/ri knowledge-llm <id>`

生成 LLM 知识抽取提示（v2 混合模式）。

```
执行: python3 scripts/ri.py knowledge-llm <id>
输出: prompt.md + baseline.json + llm_expected_schema.json

文件路径: knowledge/events_llm_poc/<id>/
```

---

### 3.5 情报生成

#### `/ri intelligence <id>`

从知识事件生成全部 4 种情报格式。

```
执行: python3 scripts/ri.py intelligence <id>
输出: 4 种格式到 intelligence/outputs/ 目录
  - analyst_note (分析师简报)
  - executive_brief (行政摘要)
  - weekly_insight (周报洞察)
  - wechat_draft (公众号草稿)

文件路径: /Users/joppyao/.openclaw/workspace/agent-site/intelligence/outputs/<source>_*.md
```

---

#### `/ri intelligence-weekly`

从近期知识事件生成周报洞察摘要。

```
执行: python3 scripts/ri.py intelligence-weekly --limit 10
输出: 本周合规动态摘要
```

---

#### `/ri intelligence-show <id>`

查看已生成的情报 JSON。

```
执行: python3 scripts/ri.py intelligence-show <id>
参数: <id> — 文件名前缀（如 ofac、fincen）
输出: 摘要信息 + 各格式字数统计

示例:
  /ri intelligence-show ofac    → 查看 OFAC 情报摘要
```

---

### 3.6 导出

#### `/ri export wechat <id>`

导出公众号稿。

```
执行: python3 scripts/ri.py export <id> wechat
输出: 预览输出路径

文件路径: /Users/joppyao/.openclaw/workspace/agent-site/outputs/<id>_wechat.md

⚠️ 不会自动发布到微信公众号，仅导出 Markdown 文件。
```

---

#### `/ri export moments <id>`

导出朋友圈文案。

```
执行: python3 scripts/ri.py export <id> moments
输出: 预览输出路径

文件路径: /Users/joppyao/.openclaw/workspace/agent-site/outputs/<id>_moments.md
```

---

#### `/ri export agent <id>`

导出 Agent 格式。

```
执行: python3 scripts/ri.py export <id> agent
输出: 结构化 JSON（适合 Agent 消费）
```

---

## 四、操作员模式（/ri operator）

### 4.1 完整流程

操作员模式是 Risk Intel 的旗舰工作流，将日常操作串联为完整的"信息采集→分析→处理→输出"流水线。

```
Step 1: 每日摘要         → ri daily --limit 10
Step 2: 每周推荐         → ri weekly --limit 20
Step 3: 综合推荐 Top 3   → Claude 分析前两步结果，推荐最高分的 3 个候选
Step 4: 用户选择 ID      → 由你选择要处理的 Candidate
Step 5: 按序执行工作流    → show → review → extract → intelligence → export
Step 6: 完成             → 操作汇总
```

### 4.2 每步需要你确认的内容

| 步骤 | 问你 | 回答 |
|------|------|------|
| Step 1 后 | 确认每日摘要是否完成 | y / n |
| Step 2 后 | 确认每周推荐是否完成 | y / n |
| Step 3 后 | 选择要处理哪个 ID | 输入数字或 skip |
| Step 5a 后 | 需要继续审查此候选吗？ | y / n（n 则退回选择） |
| Step 5b 后 | 需要执行知识抽取吗？ | y / n |
| Step 5c 后 | 需要生成情报简报吗？ | y / n |
| Step 5d 后 | 需要导出公众号或朋友圈吗？ | y / n |
| 循环结束 | 还要继续处理吗？ | y / n |

### 4.3 约束（不可违反）

- ❌ 不会自动发布公众号
- ❌ 不会自动 git commit
- ❌ 不会自动 publish
- ❌ 不会跳过人工确认

---

## 五、输出文件路径速查

| 操作 | 输出路径 |
|------|---------|
| 知识抽取 | `knowledge/events/<source>_RIE-*.json` |
| LLM 抽取提示 | `knowledge/events_llm_poc/<id>/` |
| 情报 JSON | `intelligence/outputs/<source>_intelligence.json` |
| 分析师简报 | `intelligence/outputs/<source>_analyst_note.md` |
| 行政摘要 | `intelligence/outputs/<source>_executive_brief.md` |
| 周报洞察 | `intelligence/outputs/<source>_weekly_insight.md` |
| 公众号草稿 | `intelligence/outputs/<source>_wechat_draft.md` |
| 公众号导出 | `outputs/<candidate_id>_wechat.md` |
| 朋友圈导出 | `outputs/<candidate_id>_moments.md` |
| 候选导入 | `candidates/import_*.jsonl` |

---

## 六、Fallback 方案

如果 `/ri` 命令在 Claude Code 中不生效（比如新会话未自动识别），使用以下后备方式：

### 6.1 直接运行 python3

```bash
cd /Users/joppyao/.openclaw/workspace/agent-site && python3 scripts/ri.py <subcommand> [args]
```

### 6.2 使用 bin/ri 包装脚本

```bash
cd /Users/joppyao/.openclaw/workspace/agent-site && bin/ri <subcommand> [args]
```

### 6.3 在 Claude Code 中自然语言描述

如果你不记得命令，可以直接用中文说：

> "运行 daily 摘要"
> "查看 Candidate 1 的详情"
> "对 Candidate 2 做知识抽取"
> "生成 OFAC 事件的情报简报"
> "导出 Candidate 3 的公众号稿"

Claude 会理解并执行对应的 `python3 scripts/ri.py` 命令。

---

## 七、常见问题

### Q: /ri 命令没有被识别？

A: 尝试：
1. 输入 `/ri status` 直接触发加载（首次可能需要多输入一次）
2. 如果仍然不生效，使用 Fallback 方式（见第六章）

### Q: 操作员模式中途想退出？

A: 在任何提问环节输入 `n` 或 `skip` 可以退出当前流程。最终会问是否继续处理下一个，回答 `n` 结束。

### Q: 命令执行出错？

A: 错误可能来自：
1. 项目路径不正确 — Claude Code 的工作目录可能在别处，确保在 agent-site 目录执行
2. 依赖缺失 — 项目需要 python3 和必要的 pip 包
3. Candidate ID 不存在 — 使用 `/ri list` 先确认有效 ID

### Q: 如何确认知识抽取质量？

A: 抽取后执行：
1. `/ri knowledge-show <id>` 查看事件 JSON
2. 重点关注: event_type、jurisdiction、affected_parties、business_impact 字段
3. 如发现错误，使用 `/ri knowledge-llm <id>` 生成 LLM 优化提示

### Q: 如何快速判断今天有没有需要处理的事情？

A: 输入：
> `/ri operator`

即使没有紧急事项，也会看到每日摘要和每周推荐，快速了解当前状态。

---

## 八、完整命令速查表

```
# 状态与健康
/ri status                        DB 状态 + 候选统计

# 日常操作
/ri daily                         每日摘要
/ri weekly                        每周推荐
/ri list                          候选列表
/ri show <id>                     候选详情
/ri review <id>                   编辑审查
/ri wizard                        交互式审查工作流

# 知识抽取
/ri extract <id>                  知识抽取 → knowledge/events/
/ri knowledge-list                列出知识事件
/ri knowledge-show <id>           查看知识事件
/ri knowledge-llm <id>            LLM 抽取提示生成

# 情报生成
/ri intelligence <id>             生成全部 4 种情报格式
/ri intelligence-weekly           周报洞察摘要
/ri intelligence-show <id>        查看已生成的情报

# 导出
/ri export wechat <id>            导出公众号稿
/ri export moments <id>           导出朋友圈文案
/ri export agent <id>             导出 Agent 格式

# 操作员模式
/ri operator                      完整工作流（推荐）
```
