# Intelligence Generation Layer v1 — Design Document

> 版本：v1 | 日期：2026-06-05 | 状态：已实现

---

## 目录

1. [背景与目标](#一背景与目标)
2. [架构设计](#二架构设计)
3. [模板策略](#三模板策略)
4. [字段覆盖分析](#四字段覆盖分析)
5. [V1 事件 Fallback 策略](#五v1-事件-fallback-策略)
6. [CLI 命令参考](#六cli-命令参考)
7. [PoC 结果](#七poc-结果)
8. [质量回放分析](#八质量回放分析)
9. [限制与后续改进](#九限制与后续改进)
10. [文件清单](#十文件清单)

---

## 一、背景与目标

### 1.1 为什么需要 Intelligence Layer

Knowledge Extraction Layer 将原始监管文章转化为结构化 Knowledge Events (JSON)。但结构化 JSON 不是人类直接阅读的格式。用户需要的是：

- "这件事情为什么重要？" → 为什么重要
- "谁被影响？" → 受影响方
- "我们该做什么？" → 行动建议

Intelligence Generation Layer 负责将 Knowledge Events → 4 种人类可读的情报简报格式。

### 1.2 设计原则

1. **No LLM API** — 全部基于规则模板填充，结构化事件数据是事实来源
2. **V1/V2 兼容** — 同时支持纯规则 V1 事件和 Hybrid V2 事件（V2 有更丰富的 semantic fields）
3. **可扩展格式** — 4 种预设格式 + 可添加新模板
4. **可审计** — 每个 Intelligence 记录来源 Event ID，可追溯
5. **幂等** — 同一事件多次生成产生相同内容

### 1.3 与 Knowledge Extraction 的关系

```
原始监管文章
    │
    ▼
[Knowledge Extraction v1/v2]
    │
    ├── knowledge/events/*.json  (结构化数据)
    │
    ▼
[Intelligence Generation v1]  ← 当前层
    │
    ├── intelligence/outputs/*.json  (结构化情报)
    └── intelligence/outputs/*.md    (人类可读简报)
```

---

## 二、架构设计

### 2.1 总体流程

```
knowledge/events/*.json
        │
        ▼
scripts/generate_intelligence.py
        │
        ├── 1. load_event(path) → dict
        ├── 2. _build_context(event) → context dict
        │       ├── 从 event 提取 {headline, what_happened, ...}
        │       ├── 映射枚举值到中文标签
        │       └── 对空字段调用 _synthesize_missing_field()
        ├── 3. generate_intelligence(event) → intelligence dict
        │       ├── 构造统一 schema JSON
        │       └── 对每个 format 调用 fill_template()
        ├── 4. fill_template(template_name, context) → markdown str
        └── 5. save_intelligence(intelligence, output_dir)
                ├── intelligence JSON
                └── 每个格式的独立 .md 文件
```

### 2.2 目录结构

```
intelligence/
├── schema/
│   └── intelligence_v1.json      # 统一情报 Schema（~80 行）
├── templates/
│   ├── analyst_note.md           # 分析师简报模板（~35 行）
│   ├── executive_brief.md        # 行政摘要模板（~8 行）
│   ├── weekly_insight.md         # 周报洞察模板（~15 行）
│   └── wechat_draft.md           # 公众号草稿模板（~65 行）
├── examples/
│   ├── ofac_intelligence.json     # OFAC 制裁示例（完整 JSON）
│   ├── ofac_analyst_note.md       # OFAC 分析师简报
│   ├── ofac_executive_brief.md    # OFAC 行政摘要
│   ├── ofac_weekly_insight.md     # OFAC 周报洞察
│   ├── ofac_wechat_draft.md       # OFAC 公众号草稿
│   ├── fincen_*                   # FinCEN GENIUS Act 示例
│   └── rbi_*                      # RBI 汇款框架示例
├── outputs/                       # 运行时生成目录
└── README.md
```

### 2.3 核心函数

| 函数 | 位置 | 功能 |
|------|------|------|
| `generate_intelligence(event)` | generate_intelligence.py | 主入口：生成完整 Intelligence JSON |
| `fill_template(template_name, context)` | generate_intelligence.py | 使用 string.format 填充模板 |
| `export_format(intelligence, format)` | generate_intelligence.py | 导出单格式 markdown |
| `_build_context(event)` | generate_intelligence.py | 从 event 构建模板上下文（~60 个占位符） |
| `_synthesize_missing_field(event, field)` | generate_intelligence.py | V1 事件空字段的 fallback |
| `_map_affected_parties(enums)` | generate_intelligence.py | 枚举值 → 中文标签 |
| `_derive_monitoring_points(event)` | generate_intelligence.py | 从事件类型推导关注点 |

---

## 三、模板策略

### 3.1 4 种格式规格

| 格式 | 目标字数 | 实际字数(PoC) | 适用场景 |
|------|---------|--------------|----------|
| 分析师简报 | 300-500 | 277-408 | 内部合规团队详细分析 |
| 行政摘要 | 100-200 | 159-176 | 管理层快速决策参考 |
| 周报洞察 | 200-400 | 234-247 | 每周行业动态汇总 |
| 公众号草稿 | 600-1000 | 528-633 | 对外发布/客户沟通 |

### 3.2 占位符来源映射

| 占位符 | 来源 Event Path | V1 Fallback |
|--------|----------------|-------------|
| `{headline}` | meta.title_cn / title_en | 截断长标题 |
| `{what_happened}` | event_type + topic + source 合成 | — |
| `{why_it_matters}` | urgency + risk_type 合成 | — |
| `{business_impact}` | impact.business_impact | 从 event_type + source + affected 合成 |
| `{compliance_impact}` | impact.compliance_impact | 从 action_type 合成 |
| `{china_relevance_detail}` | impact.china_relevance_detail | 按 china_relevance 级别生成默认文本 |
| `{who_affected}` | affected_parties.directly_affected | "相关行业主体" |
| `{actions}` | action.action_type + owner | "暂无具体行动建议" |
| `{monitoring}` | 从 event_type + topic 推导 | 见 _derive_monitoring_points() |
| `{deadline_text}` | action.effective_date + deadline | 使用 published_at |

### 3.3 模板填充方式

使用 Python `string.format()`，在 `_build_context()` 中将所有占位符预计算为扁平字典：

```python
context = {
    "headline": "OFAC 制裁四家伊朗加密货币交易所",
    "what_happened": "OFAC（美国）发布了一项关于制裁的执法行动。",
    "why_it_matters": "此事件被标记为「紧急」，涉及监管处罚风险、牌照限制风险。",
    ...
}
result = template.format(**context)
```

安全机制：仅替换存在的占位符，不存在的占位符保留原样（通过逐个替换实现）。

---

## 四、字段覆盖分析

### 4.1 V1 事件（纯规则，smart fields 为空）

以 OFAC 制裁事件 (`ofac_RIE-20260605-2931.json`) 为例：

| Intelligence 字段 | Source Event 填充 | 质量评估 |
|-------------------|-------------------|----------|
| headline | title_en（截短） | 中 — 英文标题，有 "Title:" 前缀需清理 |
| executive_summary | 合成 | 低 — 仅为拼接 sentence |
| why_it_matters | urgency + risk_type | 中 — 正确识别紧急度，但细节有限 |
| business_impact | **空 → fallback 合成** | 低 — 通用描述，无具体业务影响 |
| compliance_impact | **空 → fallback 合成** | 低 — 通用描述，无具体合规要求 |
| china_relevance | china_relevance | 中 — 依赖 V1 的判断准确度 |
| who_affected | directly_affected 枚举 | 高 — 准确映射到中文标签 |
| actions | action_type + owner | 高 — 准确列出行动项 |
| monitoring | 推导 | 中 — 泛化但覆盖主要关注点 |

### 4.2 V2 Hybrid 事件（含 LLM smart fields）

以 PoC 合并结果 (`merged_sample.json`) 为例：

| Intelligence 字段 | Source Event 填充 | 质量评估 |
|-------------------|-------------------|----------|
| headline | title_cn (LLM) | 高 — 有中文标题 |
| business_impact | LLM 生成 | 高 — 具体到交易所名称和行动要求 |
| compliance_impact | LLM 生成 | 高 — 具体到筛查名单更新和交易监控规则 |
| china_relevance | LLM 修正 | 高 — 从 "low" 修正为 "indirect" + 详细说明 |
| effective_date | LLM 提取 | 高 — 准确提取 2026-06-02 |

### 4.3 对比总结

```
                    V1 纯规则        V2 Hybrid
headline             中               高（中文标题）
executive_summary    低               中
why_it_matters       中               高
business_impact      低（fallback）    高（LLM 填充）
compliance_impact    低（fallback）    高（LLM 填充）
china_relevance      中               高
who_affected         高               高
actions              高               高
monitoring           中               中
```

**关键发现**：Intelligence Generation 本身没有信息瓶颈 — 它能完全利用所有可用字段。瓶颈在源事件的质量：
- V1 事件：business_impact 和 compliance_impact 只能 fallback 到通用描述
- V2 事件：这两个关键字段由 LLM 填充，Intelligence 质量大幅提升

---

## 五、V1 事件 Fallback 策略

当源事件的 smart fields 为空时，使用以下合成策略：

### 5.1 business_impact fallback

```python
f"本次{事件类型}来自{来源}（管辖{管辖}），影响{受影响方}。"
f"建议相关企业评估自身业务是否涉及受监管范围。"
```

### 5.2 compliance_impact fallback

```python
f"合规团队需关注本次事件涉及的{行动类型}相关领域。"
f"建议及时更新内部合规政策和流程。"
```

### 5.3 china_relevance_detail fallback

根据 china_relevance 级别：
- **direct**: "该事件对中国支付行业有直接影响，建议密切跟踪。"
- **indirect**: "该事件可能间接影响中国支付行业的海外业务或跨境支付活动。"
- **low**: "该事件对中国支付行业影响有限，但仍需保持关注。"
- **none**: "该事件与中国支付行业无直接关联。"

### 5.4 monitoring_points 推导

根据 event_type + topic + urgency 组合生成：

| 事件类型 | 关注点 |
|---------|--------|
| rulemaking / consultation | 最终规则发布、行业反馈分析 |
| enforcement_action | 类似执法行动、行业连锁反应 |
| guidance / supervisory_statement | 监管检查重点 |
| sanctions 主题 | 制裁名单更新 |
| stablecoin / crypto 主题 | 其他司法管辖区反应 |
| urgency=immediate | 短期实施准备 |

---

## 六、CLI 命令参考

### 6.1 ri.py 命令

```bash
# 生成全部 4 种格式
python3 scripts/ri.py intelligence <event_id>

# 生成单种格式
python3 scripts/ri.py intelligence <event_id> --format analyst_note
python3 scripts/ri.py intelligence <event_id> --format executive_brief
python3 scripts/ri.py intelligence <event_id> --format weekly_insight
python3 scripts/ri.py intelligence <event_id> --format wechat_draft

# 从近期事件生成周报
python3 scripts/ri.py intelligence-weekly [--limit N]

# 查看已生成的 Intelligence JSON
python3 scripts/ri.py intelligence-show <id> [--verbose]

# 导出单种格式 Markdown
python3 scripts/ri.py intelligence-export <id> analyst
python3 scripts/ri.py intelligence-export <id> executive
python3 scripts/ri.py intelligence-export <id> weekly
python3 scripts/ri.py intelligence-export <id> wechat
```

### 6.2 直接调用

```bash
# 生成全部格式
python3 scripts/generate_intelligence.py --event <path> --all

# 单格式输出到 stdout
python3 scripts/generate_intelligence.py --event <path> --format analyst_note

# 指定输出目录
python3 scripts/generate_intelligence.py --event <path> --all --output-dir <dir>

# 以 JSON 形式输出完整 Intelligence
python3 scripts/generate_intelligence.py --event <path> --json-output
```

---

## 七、PoC 结果

### 7.1 测试方法

使用 3 个 Knowledge Events 进行 PoC 测试：

1. **OFAC** — 制裁 4 家伊朗加密货币交易所（V1，event_type=enforcement_action）
2. **FinCEN** — GENIUS Act 稳定币合规规则（V1，event_type=误判为 enforcement_action）
3. **RBI** — 非银行机构外汇汇款框架（V1，event_type=market_structure）

全部基于 V1 事件（smart fields 为空），用于验证 fallback 策略的有效性。

### 7.2 字数统计

| 事件 | 分析师简报 | 行政摘要 | 周报洞察 | 公众号草稿 |
|------|-----------|---------|---------|-----------|
| OFAC | 384 | 163 | 234 | 617 |
| FinCEN | 402 | 176 | 242 | 633 |
| RBI | 277 | 159 | 247 | 528 |
| **目标** | **300-500** | **100-200** | **200-400** | **600-1000** |
| **达成率** | 3/3 | 3/3 | 3/3 | 2/3 (RBI 偏短) |

### 7.3 内容质量评估

```
字段                 OFAC     FinCEN    RBI
─────────────────────────────────────────────
headline             中       中        中
what_happened        中       低①      中
why_it_matters       中       中        中
business_impact      低②     低②       低②
compliance_impact    低②     低②       低②
china_relevance      中③     中③       中
who_affected         高       高        高
actions              高       高        高
monitoring           高       中①       低④
──────
① FinCEN GENIUS Act 是 NPRM（征求意见稿），但 V1 分类为 enforcement_action
   导致 "执法行动" 描述不准确。这是源事件质量问题。
② V1 事件 smart fields 为空，使用 fallback 合成，内容偏通用
③ OFAC/FinCEN 的 china_relevance 为 "low"，但实际有间接影响
④ RBI 事件 urgency=medium_term，关注点少（非紧急事件不需要太多关注点）
```

### 7.4 核心发现

1. **V1 fallback 可用但不够好** — business_impact 和 compliance_impact 的通用描述能填充结构，但缺乏深度
2. **event_type 准确性直接影响 Intelligence** — FinCEN 的误分类导致 "what_happened" 描述错误
3. **紧急事件 vs 非紧急事件质量差异** — immediate 事件获得更多 monitoring_points，输出更丰富
4. **RBI 事件字数偏低** — 因为 action_required=false 且 china_relevance=indirect，部分段落被简化

---

## 八、质量回放分析

### 8.1 系统性质量问题

| ID | 问题 | 严重度 | 根因 | 影响范围 |
|---|------|--------|------|---------|
| I1 | business_impact 描述偏通用 | 中 | V1 事件空字段 → fallback 合成 | 所有 V1 事件 |
| I2 | compliance_impact 描述偏通用 | 中 | V1 事件空字段 → fallback 合成 | 所有 V1 事件 |
| I3 | 事件类型误判影响整体 | 高 | Intelligence 继承 V1 的分类错误 | 分类错误的事件 |
| I4 | 非紧急事件输出偏短 | 低 | 关注点推导逻辑优先紧急事件 | medium_term 事件 |
| I5 | 头衔处理有残留 | 低 | title_en 包含 "Title:" 前缀（已修复） | 所有 V1 事件 |

### 8.2 与 Knowledge Extraction 质量关系

```
Knowledge Event 质量
    │
    ├── event_type 准确 → Intelligence "what_happened" 准确
    ├── business_impact 有值 → Intelligence 分析有深度
    ├── compliance_impact 有值 → Intelligence 建议具体
    ├── china_relevance 准确 → Intelligence "中国相关性" 有价值
    └── action_type 准确 → Intelligence "行动建议" 可执行
```

**结论**: Intelligence Generation 本身没有引入新的质量问题。输出质量完全由源 Knowledge Event 的质量决定。提升 Intelligence 质量的最佳路径是提升 Knowledge Extraction 质量（即 v2 Hybrid）。

### 8.3 改进建议

| 优先级 | 改进项 | 预期效果 |
|--------|--------|---------|
| P0 | 采用 V2 Hybrid 事件（LLM 填充 smart fields） | business_impact/compliance_impact 质量大幅提升 |
| P1 | 增加自定义模板参数（--extra-context） | 用户可注入业务特定上下文 |
| P2 | 为 monitoring_points 添加更多规则 | 非紧急事件也能获得丰富关注点 |
| P3 | 支持多事件合并 Intelligence | 关联事件提升分析深度 |

---

## 九、限制与后续改进

### 9.1 当前限制

1. **V1 事件深度不足** — fallback 描述满足结构要求但缺乏业务洞察
2. **单事件输入** — 每个 Intelligence 由一个 Event 生成，缺乏跨事件关联
3. **无 LLM 增强** — 模板填充受限，不能像人工分析师那样推理
4. **公众号草稿偏短** — RBI 事件仅 528 字，低于 600 字目标
5. **标题处理** — V1 事件无中文标题，需用英文截断

### 9.2 后续改进路线

```
v1（当前） → v2（V2 事件） → v3（多事件） → v4（LLM 增强）
 规则填充     更丰富的字段     关联事件       人工级质量
```

- **v2**: 优先使用 V2 Hybrid 事件（已有 LLM 填充的 smart fields）
- **v3**: 支持多事件合并 Intelligence（如同主题 enforcement_action + guidance）
- **v4**: 可选 LLM 辅助增强（--llm-refine 模式）

---

## 十、文件清单

```
intelligence/
├── README.md
├── schema/
│   └── intelligence_v1.json
├── templates/
│   ├── analyst_note.md
│   ├── executive_brief.md
│   ├── weekly_insight.md
│   └── wechat_draft.md
├── examples/
│   ├── ofac_intelligence.json
│   ├── ofac_analyst_note.md
│   ├── ofac_executive_brief.md
│   ├── ofac_weekly_insight.md
│   ├── ofac_wechat_draft.md
│   ├── fincen_intelligence.json
│   ├── fincen_analyst_note.md
│   ├── fincen_executive_brief.md
│   ├── fincen_weekly_insight.md
│   ├── fincen_wechat_draft.md
│   ├── rbi_intelligence.json
│   ├── rbi_analyst_note.md
│   ├── rbi_executive_brief.md
│   ├── rbi_weekly_insight.md
│   └── rbi_wechat_draft.md
└── outputs/
    └── (运行时生成)

scripts/
├── generate_intelligence.py   (~450 行)
└── ri.py                       (+ ~150 行 intelligence commands)

docs/
└── intelligence_generation_layer_v1_2026-06.md  (本文)
```
