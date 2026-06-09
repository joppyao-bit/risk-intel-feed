# Agent-assisted Ingestion v1 — 采集任务协议

> 日期：2026-06-05
> 适用对象：OpenClaw Agent / Claude Agent / 任何参与候选信号采集的 AI Agent

---

## 一、架构总览

```
Agent / OpenClaw Cron
    │
    │  1. 阅读目标网页 / RSS / API
    │  2. 语义筛选（是否与跨境支付合规相关）
    │  3. 生成事件摘要 + 初步判断
    │  4. 输出 JSONL
    │
    ▼
candidates/import_YYYYMMDD.jsonl      ← Agent 输出落在这里
    │
    ▼
scripts/import_candidates.py           ← Python: 读取 → 去重 → 写入 DB
    │
    ▼
Editor Candidate Pool (SQLite)         ← 人工审稿
    │
    ▼
Review → Publish → 多渠道输出
```

### 职责边界

| 角色 | 职责 | 不做 |
|------|------|------|
| **Agent (AI)** | 网页阅读、语义筛选、事件摘要、relevance 判断 | 不直接写 DB、不自动发布 |
| **Python** | 稳定管道、格式化、去重、DB 写入 | 不承担网页理解、不做语义判断 |
| **OpenClaw** | 未来 cron 调度、agent 生命周期管理 | 不做内容判断 |
| **Editor (Human)** | 人工审核、编辑、发布决策 | 不做原始采集 |

### 核心原则

1. **Agent 只输出文件，不直接写数据库。** Agent 的工作产物是 `candidates/import_YYYYMMDD.jsonl`，由 Python 脚本负责安全导入。
2. **Agent 负责语义理解，Python 负责结构安全。** Agent 判断"这个新闻是否相关、为什么相关"，Python 保证格式正确、不重复、不破坏数据。
3. **人工是最终 gate。** 所有 Agent 采集的候选信号进入 Editor Pool 后，必须经过人工 Review 才能发布。没有自动发布。

---

## 二、JSONL 字段规范

每条 JSONL 代表一条候选信号。文件命名为 `import_YYYYMMDD.jsonl`，放在项目根目录的 `candidates/` 下。

### 必填字段

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `title` | string | 信号标题，30-80 字，信息密度高 | `"HKMA Publishes Updated Stablecoin Reserve Requirements"` |
| `source` | string | 发布来源机构名 | `"HKMA"` |
| `source_url` | string | 原文 URL，必须是可直接访问的链接 | `"https://hkma.gov.hk/..."` |

### 建议字段

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `source_type` | string | 来源类型枚举 | `"regulatory_website"` / `"card_network"` / `"news_aggregator"` / `"rss"` / `"regulatory_filing"` |
| `region` | string[] | 涉及地域 | `["HK"]` / `["US", "global"]` / `["Unknown"]` |
| `published_at` | string | 原文发布时间，ISO 8601 | `"2026-06-05T09:00:00+08:00"` |
| `collected_at` | string | Agent 采集时间，ISO 8601 | `"2026-06-05T10:30:00+08:00"` |
| `raw_summary` | string | Agent 生成的事件摘要，100-500 字，包含足够上下文供人工判断 | 见下方质量要求 |
| `relevance_reason` | string | **这句最重要。** 说明为什么这条信号与我们有关（具体到业务影响，不是套话） | `"Direct regulatory update from primary HK regulator — stablecoin reserve rules materially impact all Hong Kong-licensed stablecoin issuers and their banking partners."` |
| `source_weight` | float | 来源可信度 0.0-1.0 | `0.95` |
| `initial_score` | float | Agent 对信号重要性的评分 0.0-10.0 | `8.5` |
| `tags` | string[] | 标签，用于分类和检索 | `["stablecoin", "regulation", "reserve-requirements", "HK"]` |
| `entities` | object[] | 涉及的组织/人物/产品 | `[{"name": "HKMA", "type": "regulator", "role": "publisher"}]` |

### 字段质量要求

**raw_summary** 不是简单的原文前几句。它应该：
- 包含核心事实（谁 + 做了什么 + 何时生效 + 影响谁）
- 保留关键数据（金额、比例、时间节点）
- 100-500 字，用英文（系统当前主语言）
- 不添加 Agent 自己的评论或建议

**relevance_reason** 是 Agent 筛选中最重要的输出。它应该：
- 具体到业务影响，不说套话
- 说明"这条信号为什么和我们的业务（跨境支付/合规/收单）有关"
- 点名受影响的业务方或环节
- 例如 ✅ `"Visa chargeback reason code update requires system changes for all acquirers — new DGD codes for digital goods disputes"`
- 例如 ❌ `"This is relevant to our business"`

### source_weight 参考表

| 来源类型 | source_weight | 示例 |
|----------|--------------|------|
| 官方监管网站（HKMA/FATF/FCA） | 0.95 | hkma.gov.hk, fatf-gafi.org |
| 卡组织官方（Visa/Mastercard） | 0.90 | usa.visa.com |
| 行业权威媒体（Reuters/Bloomberg) | 0.75 | reuters.com |
| 行业博客/分析 | 0.50 | finextra.com, theblock.co |
| 社交媒体/X | 0.20 | x.com |
| 未经验证的来源 | 0.10 | — |

### initial_score 评分标准

| 评分 | 含义 | 判断依据 |
|------|------|---------|
| 8.0-10.0 | **高价值** — 直接影响业务合规或运营的事件 | 监管规则变更、制裁名单更新、卡组织规则修改、直接影响交易流程的新规 |
| 5.0-7.9 | **中等价值** — 行业趋势或值得关注的变化 | 行业报告、市场趋势分析、非约束性指引、征求意见稿 |
| 2.0-4.9 | **低价值** — 仅供参考 | 一般性新闻、无关行业的政策、重复已有信息的汇总 |
| 0.0-1.9 | **应排除** — 不应出现在 feed 中 | 完全无关的内容 |

### 具体来说，什么样的信号应该被接受？

**应该采集的（relevance = YES）：**
- ✅ 监管机构（HKMA/FCA/MAS/FATF/FinCEN）发布的与支付/合规/数字资产相关的规则、指引、处罚
- ✅ 卡组织（Visa/Mastercard/UnionPay）的运营规则更新、费改、新 reason code
- ✅ 跨境支付/汇款相关的牌照制度变化、海关规定
- ✅ AML/制裁相关的黑名单更新、执法行动、重要判例
- ✅ KYB/KYC 相关的尽调标准变化
- ✅ 稳定币/数字资产相关的储备、审计、监管进展
- ✅ 与现有业务直接相关的法律诉讼、监管处罚案例

**不应该采集的（relevance = NO）：**
- ❌ 加密货币价格分析、市场行情
- ❌ NFT 艺术/收藏品新闻（除非涉及监管定性）
- ❌ 与支付/合规无关的科技新闻
- ❌ 地缘政治新闻（除非直接影响制裁政策）
- ❌ 已经录入过的重复信号
- ❌ 来源不明、无法核实的信息

---

## 三、去重规则（Python 负责）

`scripts/import_candidates.py` 在写入 DB 前执行两层去重：

1. **URL 精确去重**：如果 `source_url` 非空且已在 DB 中存在，跳过
2. **标题模糊去重**：如果新标题与已有标题词重叠率 ≥ 60%，跳过

Agent 不需要自己做去重，但建议 Agent 在一天内同一来源的多个信号中，优先选最重要的，不要同一 topic 出多篇。

---

## 四、Agent 产出的每日预期

### 输出频率

- **建议频率**：每天 1 次，产出 1 个 `candidates/import_YYYYMMDD.jsonl`
- **每条文件建议**：3-8 条候选信号（过多会降低人工审稿质量）
- **时间**：建议在人工工作日开始前完成（比如 UTC+8 08:00 前）

### 信号质量标准

一条好的候选信号，人工审稿者拿到后应该能在 30 秒内理解：
- 发生了什么
- 谁发布的
- 为什么与我们有关
- 大致的重要程度

如果人工需要额外搜索才能理解一条信号，说明 raw_summary 或 relevance_reason 不够好。

### 负面例子和正面例子

**负面例子（relevance_reason 太笼统）：**
```json
{
  "relevance_reason": "This is relevant to compliance.",
  "initial_score": 6.0
}
```

**正面例子：**
```json
{
  "relevance_reason": "Visa chargeback reason code update requires system changes for all acquirers — new DGD codes for digital goods disputes. Our merchant portfolio includes ~40% digital goods merchants who will be affected by the shortened 20-day response window for cross-border transactions.",
  "initial_score": 7.0
}
```

---

## 五、工作流程示例

### Agent 视角的完整工作流

```
1. 每日定时（或 OpenClaw cron 触发）
   │
2. 访问目标来源列表：
   ├── HKMA press releases
   ├── FATF publications
   ├── Visa rule updates
   ├── FCA news
   └── (后续可扩展)
   │
3. 对每条新内容做 relevance 判断
   │
4. 通过判断的 → 生成 raw_summary + relevance_reason + score
   │
5. 写入 candidates/import_YYYYMMDD.jsonl
   │
6. 结束（不写 DB、不发通知、不自动发布）
```

### 人工视角的后续流程

```
1. 运行 import_candidates.py → 候选信号进入 Editor Pool
   │
2. 打开 Editor → Candidates 列表 → 看到 Agent 采集的信号
   │
3. 审稿：调整标题、补充内容、确认风险等级
   │
4. 通过或拒绝
   │
5. 通过的 → 发布 → 多渠道输出
```

---

## 六、OpenClaw 集成规划（未来）

当前阶段 Agent 手动或定时产出 JSONL 文件。未来通过 OpenClaw 集成：

```
openclaw cron job:
  schedule: 0 7 * * 1-5        # 工作日早 7 点
  agent: my-risk-intel-agent     # 采集 agent
  output: candidates/import_*.jsonl
  posthook: python3 scripts/import_candidates.py --verbose
```

当前不实现 OpenClaw 集成，只定义 JSONL 协议。当 OpenClaw cron 就绪时，按照本协议配置即可。

---

*本协议对应 v1 版本，后续需求建议更新本文件而不是另开文档。*
