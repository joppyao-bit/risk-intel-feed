# Risk Intel CLI / Skill v1 — 使用文档

> 版本：v1 | 日期：2026-06-05 | 状态：`scripts/ri.py`

---

## 一、概述

Risk Intel CLI 是 Risk Intel Editor 的命令行接口，无需浏览器即可完成每日情报采集、候选管理、编辑建议、发布和导出操作。

### 定位

- **不是 Web Editor 的替代品** — 复杂操作（AI 分析、人工评审）仍需 Web UI
- **不是 WeChat API** — 导出内容到 stdout，手动复制到微信公众号/朋友圈
- **覆盖 90% 日常操作** — status/import/list/show/review/publish/export/weekly/daily/wizard

### 入口

```bash
# 完整路径
python3 scripts/ri.py <command> [options]

# 或使用 bin/ri 快捷脚本（推荐）
bin/ri <command> [options]
```

### ri 别名设置（推荐）

在 `~/.zshrc` 或 `~/.bashrc` 中添加：

```bash
alias ri="cd /path/to/agent-site && bin/ri"
```

之后可直接使用：

```bash
ri status
ri daily
ri wizard
```

> **注意：** 如果工作目录本身就是 `agent-site`，可以省略路径部分，直接 `bin/ri <command>`。

---

## 二、命令参考

### 2.1 `status` — DB 健康检查 + 统计

**用途：** 快速查看 Editor 数据库状态、候选分布、最近操作日志。

```bash
python3 scripts/ri.py status
```

**输出示例：**
```
Risk Intel Editor — Status
  DB:   /path/to/editor/editor.db
  Size: 44.0 KB

Candidate Counts:
  📥 candidate       2  ██
  🔍 analyzed        0
  ✏️ reviewed        0
  ✅ published       1  █
  ❌ rejected        0
  ────────────────────────
  TOTAL              3

Recent Activity (status_logs, last 7):
  [2026-06-04 08:30:10] #1 ✏️ → ✅  HKMA updates stablecoin reserve...
```

---

### 2.2 `import` — 采集候选导入

**用途：** 将 Agent 采集的 JSONL 文件导入 Editor 候选池。复用 `scripts/import_candidates.py` 的全部逻辑。

```bash
# 自动检测今天的文件 (candidates/import_YYYYMMDD.jsonl)
python3 scripts/ri.py import

# 指定文件
python3 scripts/ri.py import candidates/import_20260605.jsonl

# 试运行（不写入 DB）
python3 scripts/ri.py import candidates/import_20260605.jsonl --dry-run
```

**说明：** 内部通过 subprocess 调用 `import_candidates.py`，包含 URL 去重、标题模糊匹配、自动分类。

---

### 2.3 `list` — 候选列表

**用途：** 以表格形式列出候选条目，支持按状态/分类筛选。

```bash
# 全部候选
python3 scripts/ri.py list

# 按状态筛选
python3 scripts/ri.py list --status candidate
python3 scripts/ri.py list --status published

# 按分类筛选
python3 scripts/ri.py list --category aml

# 限制数量
python3 scripts/ri.py list --limit 10
```

**输出列：** ID、Status、Category、Score、Title、Date

---

### 2.4 `show <id>` — 候选详情

**用途：** 查看单个候选的完整信息，包括元数据、原文、AI 分析、评审记录、状态历史。

```bash
python3 scripts/ri.py show 1
```

**输出包括：**
- 基本信息（标题、来源、分类、评分、标签、实体）
- 原文（前 500 字）
- AI 分析摘要 + 风险等级 + 提取条目
- 人工评审记录（如有）
- 完整状态流转历史

---

### 2.5 `review <id>` — 编辑建议

**用途：** 基于 Editorial Framework v1 的评分阈值，给出非交互式的渠道发布建议。

```bash
python3 scripts/ri.py review 2
```

**输出包括：**
- 五维 Relevance Score 估算（Source Credibility / Industry Impact / China Relevance / Business Impact / Discussion Value）
- 总分（/50）
- 栏目归属（基于 Editorial Framework 六栏体系）
- 各渠道通过/不通过判断（公众号/周报/知识库/朋友圈/忽略）
- 最终建议操作

> **注意：** Relevance Score 为基于关键词 + 元数据的启发式估算，不是人工评审的替代品。人工判断始终可以覆盖。

---

### 2.6 `publish <id>` — 发布

**用途：** 将已有人工评审通过（human_verdict='accept'）的候选发布为正式文章。

```bash
# 试运行
python3 scripts/ri.py publish 1 --dry-run

# 正式发布
python3 scripts/ri.py publish 1
```

**流程：**
1. 验证存在 `human_verdict='accept'` 的评审记录
2. 构建 post JSON 和 Markdown 文件 → `posts/{slug}.json|.md`
3. 运行 `scripts/build_site.py` 触发静态站构建
4. 生成多通道输出 → `outputs/{slug}/agent.json|wechat.md|moments.txt`
5. 更新候选状态为 `published`

**前置条件：** 该候选必须在 Web Editor 中完成 AI 分析和人工评审（`human_verdict='accept'`）。仅靠 CLI 无法创建评审。

---

### 2.7 `export <id> [channel]` — 导出

**用途：** 读取已发布候选的多通道输出文件，打印到 stdout（供手动复制）。

```bash
# 导出全部通道
python3 scripts/ri.py export 1 all

# 导出指定通道
python3 scripts/ri.py export 1 agent
python3 scripts/ri.py export 1 wechat
python3 scripts/ri.py export 1 moments
```

**通道说明：**
| 通道 | 文件 | 用途 |
|------|------|------|
| `agent` | `agent.json` | 结构化知识，用于 Agent 检索和 QA |
| `wechat` | `wechat.md` | 微信公众号 800 字行业观察文章 |
| `moments` | `moments.txt` | 朋友圈 300 字短帖 |

---

### 2.8 `weekly` — 周报建议

**用途：** 对当前候选池中的所有活跃（未发布/未拒绝）候选做批量编辑建议，输出 Top 3、渠道分布和周报候选列表。

```bash
python3 scripts/ri.py weekly
python3 scripts/ri.py weekly --limit 30
```

**输出包括：**
- Top 3 候选（按 Relevance Score 排序）
- 完整候选表格
- 渠道分布统计
- 推荐进入周报的候选列表
- 需要人工评审的公众号级候选

---

### 2.9 `daily` — 一键摘要

**用途：** 当前状态 + 最新采集 + 活跃候选评分 + 各渠道候选推荐 + 下一步建议。适合每天早上第一条命令。

```bash
python3 scripts/ri.py daily
```

**输出包括：**
- DB 状态摘要（候选数量分布、DB 大小）
- 最新导入文件信息（如有）
- 活跃候选评分表格（ID、标题、分类、总分、各渠道状态）
- 公众号 Top 3 候选（按总分排序）
- 周报 Top 5 候选（按总分排序）
- 推荐后续操作

---

### 2.10 `wizard` — 交互式半自动工作流

**用途：** 交互式引导完成候选评审发布流程。适合集中处理一批候选。

```bash
# 正常交互模式
python3 scripts/ri.py wizard

# 管道输入模拟（测试用）
printf '10\n25\n全部\n1\n1\n\nq\n' | python3 scripts/ri.py wizard
```

**交互流程：**

```text
Step 1: DB 状态展示
  → 显示候选总数、未处理候选数

Step 2: 设置偏好
  → min_score (默认 25) — 候选筛选最低分
  → max_candidates (默认 10) — 每次最多处理数
  → category_filter (默认 "全部") — 按分类筛选

Step 3: 候选列表
  → 按评分排序展示符合条件的候选
  → 选择候选 ID 进入详情

Step 4: 候选详情 + 行动菜单
  [1] Run Review (编辑建议)
  [2] Open in Web Editor (URL 提示)
  [3] Dry-Run Publish
  [4] Publish (需要已通过评审)
  [5] Export WeChat
  [6] Export Moments
  [7] Export Agent
  [s] Skip — 返回候选列表
  [q] Quit — 退出

Step 5: 循环处理下一个候选
```

> **注意：** 管道输入时，空输入会触发返回/退出逻辑。`_wizard_input()` 函数处理 EOFError 自动退出。

---

### 2.11 配置驱动阈值

`review` 和 `weekly` 命令的评分阈值从 `config/editorial_thresholds.json` 读取：

```json
{
    "default_limit": 10,
    "min_total_score": 25,
    "china_relevance_min": 5,
    "channel_defaults": "全部",
    "channel_thresholds": {
        "公众号": { "total": 38, "China Relevance": 7, "Discussion Value": 7 },
        "周报":   { "total": 32, "Source Credibility": 7 },
        "知识库": { "total": 25, "Source Credibility": 6 },
        "朋友圈": { "total": 36, "Discussion Value": 8, "Business Impact": 7 }
    },
    "ignore_rules": {
        "total_below": 25,
        "china_relevance_max": 4,
        "industry_impact_max": 5
    }
}
```

**配置项说明：**
| 字段 | 说明 |
|------|------|
| `default_limit` | list/daily 默认显示条数 |
| `min_total_score` | review 最低总分阈值 |
| `china_relevance_min` | 中国相关性最低分 |
| `channel_defaults` | 默认渠道筛选 |
| `channel_thresholds` | 各渠道的总分/维度最低分 |
| `ignore_rules` | 自动忽略规则阈值 |

`load_thresholds()` 函数在 `scripts/ri.py` 中实现，自动合并 `THRESHOLD_DEFAULTS`（代码内建默认值）与 JSON 配置。若配置文件不存在或解析失败，自动降级到内建默认值。

---

## 三、快速入门

### 每日流程

```bash
# 0. 快速查看概况（推荐每天第一条）
python3 scripts/ri.py daily
#    — 状态 + 最新导入 + 候选评分 + 渠道推荐 + 下一步建议

# 1. 查看当前状态
python3 scripts/ri.py status

# 2. 导入 Agent 采集的候选
python3 scripts/ri.py import

# 3. 查看新导入的候选
python3 scripts/ri.py list --status candidate

# 4. 获取编辑建议
python3 scripts/ri.py review 2

# 5. 批量周报建议
python3 scripts/ri.py weekly

# — 或使用交互式工作流一步到位 —
python3 scripts/ri.py wizard
```

### 一键摘要工作流（推荐）

```bash
# 每天早上
ri daily

# 若看到待处理候选
ri wizard
#   → 交互式完成 review → publish → export
```

### 发布流程

```bash
# 1. 在 Web Editor 中完成评审（AI 分析 + 人工审批）
# 2. 验证候选已通过评审
python3 scripts/ri.py show 1

# 3. 试发布
python3 scripts/ri.py publish 1 --dry-run

# 4. 正式发布
python3 scripts/ri.py publish 1

# 5. 导出各渠道内容
python3 scripts/ri.py export 1 wechat   # 复制到公众号
python3 scripts/ri.py export 1 moments  # 复制到朋友圈
python3 scripts/ri.py export 1 agent    # 归档到知识库
```

---

## 四、架构说明

### DB 访问模型

- 所有读操作：直接 sqlite3 连接（read-only），`sqlite3.Row` 作为行工厂
- import 操作：subprocess 调用 `scripts/import_candidates.py`
- publish 操作：直接写入 DB（写操作控制在最小范围）

### 与 Web Editor 的关系

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Web Editor     │     │  Risk Intel CLI   │     │  Agent          │
│  (app.py)       │     │  (ri.py)          │     │  (采集任务)      │
│                 │     │                   │     │                 │
│  - Dashboard    │     │  - status         │     │  - JSONL 输出   │
│  - AI Analysis  │     │  - list / show    │     │                 │
│  - Human Review │     │  - review(heuristic)│   │                 │
│  - Publish(web) │     │  - publish(CLI)   │     │                 │
│  - Import(form) │     │  - import(subproc)│     │                 │
│                 │     │  - export         │     │                 │
│                 │     │  - weekly         │     │                 │
│                 │     │  - daily          │     │                 │
│                 │     │  - wizard(interactive)│  │                 │
└─────────────────┘     └──────────────────┘     └─────────────────┘
         │                      │                        │
         └──────────────────────┴────────────────────────┘
                              │
                     ┌────────┴────────┐
                     │   editor.db     │
                     │  (sqlite3)      │
                     └─────────────────┘
                     ┌────────────────────────┐
                     │  config/editorial_      │
                     │  thresholds.json        │
                     └────────────────────────┘
```

### 文件依赖

| 文件 | 用途 |
|------|------|
| `scripts/ri.py` | CLI 入口（本文件） |
| `scripts/import_candidates.py` | import 子命令调用的导入脚本 |
| `bin/ri` | 快捷启动脚本（`cd + exec python3 scripts/ri.py`） |
| `config/editorial_thresholds.json` | 评分阈值配置文件（review/weekly/daily 读取） |
| `editor/app.py` | publish 子命令导入的多通道输出生成器 |
| `editor/editor.db` | sqlite3 数据库 |
| `editor/templates/editor/` | Web UI 模板（CLI 不直接依赖） |

---

## 五、已知限制

1. **publish 需要预先在 Web Editor 中提交 human review** — CLI 不提供交互式编辑
2. **review 评分是启发式估算** — 不是人工评审的替代品
3. **export 只读已生成文件** — 不重新生成内容（如需重新生成请用 publish）
4. **Python 3.9 兼容** — 不使用 `dict \| None` / `list[str]` 语法
5. **无 WeChat API 集成** — 导出内容需手动复制到对应平台
6. **wizard 不提供内嵌编辑** — 创建/修改 review 仍需 Web Editor
7. **daily 不执行 import** — 如果今天未导入，daily 不会触发自动导入

---

## 六、测试记录

| 命令 | 结果 | 说明 |
|------|------|------|
| `status` | ✅ | 显示 3 条候选、最近 7 条操作日志 |
| `list` | ✅ | 按创建时间倒序，支持 --status/--category/--limit |
| `show 1` | ✅ | 完整显示候选+分析+评审+状态历史 |
| `review 2` | ✅ | 估算 33/50 分，建议周报+知识库 |
| `review 1` | ✅ | 使用 config 阈值估算 |
| `daily` | ✅ | 显示状态+最新导入+候选评分+渠道推荐+下一步 |
| `wizard` (piped) | ✅ | 交互式流程：status→偏好→列表→选择→详情→菜单→退出 |
| `bin/ri status` | ✅ | 快捷脚本正确转发到 ri.py |
| `import --dry-run` | ✅ | 8 条候选通过验证，URL/标题去重正常 |
| `import` (real) | ✅ | 通过 subprocess 成功导入测试条目 |
| `publish 2` | ✅ | 正确提示"无 accepted review" |
| `publish 1 --dry-run` | ✅ | 正确展示将创建的 slug 和文件路径 |
| `export 1 agent` | ✅ | 输出 agent.json 完整内容 |
| `export 1 wechat` | ✅ | 输出 wechat.md 800 字文章 |
| `export 1 moments` | ✅ | 输出 moments.txt 300 字短帖 |
| `export 1 all` | ✅ | 按顺序输出所有通道 |
| `weekly` | ✅ | 展示 Top 3、渠道分布、周报候选 |
