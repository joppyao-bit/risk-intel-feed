# Intelligence Generation Layer v1

将结构化 Knowledge Events 转化为 4 种人类可读情报简报格式，使用基于规则（rule-based）的模板填充，无需 LLM API。

## 目录结构

```
intelligence/
├── schema/
│   └── intelligence_v1.json      # 统一情报 Schema
├── templates/
│   ├── analyst_note.md           # 分析师简报 (300-500字)
│   ├── executive_brief.md        # 行政摘要 (100-200字)
│   ├── weekly_insight.md         # 周报洞察 (200-400字)
│   └── wechat_draft.md           # 公众号草稿 (600-1000字)
├── examples/                     # PoC 示例输出
│   ├── ofac_intelligence.json
│   ├── ofac_analyst_note.md
│   ├── ofac_executive_brief.md
│   ├── ofac_weekly_insight.md
│   ├── ofac_wechat_draft.md
│   ├── fincen_intelligence.json
│   ├── fincen_analyst_note.md
│   ├── ...
├── outputs/                      # 运行时生成目录
└── README.md
```

## 4 种简报格式

| 格式 | 字数 | 适用场景 |
|------|------|----------|
| 分析师简报 | 300-500 | 内部合规团队详细分析 |
| 行政摘要 | 100-200 | 管理层快速决策参考 |
| 周报洞察 | 200-400 | 每周行业动态汇总 |
| 公众号草稿 | 600-1000 | 对外发布/客户沟通 |

## 使用方式

```bash
# 生成全部4种格式
python3 scripts/ri.py intelligence <event_id>

# 生成单种格式
python3 scripts/ri.py intelligence <event_id> --format analyst
python3 scripts/ri.py intelligence <event_id> --format executive
python3 scripts/ri.py intelligence <event_id> --format weekly
python3 scripts/ri.py intelligence <event_id> --format wechat

# 从近期事件生成周报
python3 scripts/ri.py intelligence-weekly

# 查看已生成的 Intelligence JSON
python3 scripts/ri.py intelligence-show <id>

# 导出单种格式 Markdown
python3 scripts/ri.py intelligence-export <id> analyst
python3 scripts/ri.py intelligence-export <id> executive
python3 scripts/ri.py intelligence-export <id> weekly
python3 scripts/ri.py intelligence-export <id> wechat
```

## 直接调用脚本

```bash
# 从 Knowledge Event JSON 生成
python3 scripts/generate_intelligence.py --event knowledge/events/ofac_RIE-20260605-2931.json

# 生成全部格式
python3 scripts/generate_intelligence.py --event <path> --all

# 生成单种格式到 stdout
python3 scripts/generate_intelligence.py --event <path> --format analyst

# 输出指定目录
python3 scripts/generate_intelligence.py --event <path> --all --output-dir intelligence/outputs/
```

## 数据流

```
knowledge/events/*.json (v1 或 hybrid)
        │
        ▼
scripts/generate_intelligence.py
        ├── 加载 event JSON
        ├── 按 urgency 判断格式优先级
        ├── 填充格式模板
        ├── 推导 monitoring_points
        └── 输出: intelligence/outputs/<id>_<format>.json + .md
```

## 模板填充策略

每个模板使用 `{placeholders}` 从 event JSON 填充：

| 占位符 | 来源 |
|--------|------|
| `{headline}` | meta.title_cn 或 title_en |
| `{what_happened}` | event_type + topic + source 合成 |
| `{why_it_matters}` | business_impact + compliance_impact + urgency |
| `{business_impact}` | impact.business_impact |
| `{compliance_impact}` | impact.compliance_impact |
| `{china_angle}` | china_relevance + china_relevance_detail |
| `{who_affected}` | directly_affected 枚举映射 |
| `{actions}` | action_type + action_owner |
| `{monitoring}` | 从 event_type + topic 推导 |

V1 事件（smart fields 为空）的 fallback：从可用字段合成填充。
