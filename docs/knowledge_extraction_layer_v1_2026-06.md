# Knowledge Extraction Layer v1 — 设置报告

> 版本：v1 | 日期：2026-06-05 | 状态：已部署

---

## 目录

1. [知识模型设计](#一知识模型设计)
2. [Extraction Schema](#二extraction-schema)
3. [Extraction Prompts](#三extraction-prompts)
4. [提取器实现](#四提取器实现)
5. [样本知识事件](#五样本知识事件)
6. [与现有系统的关系](#六与现有系统的关系)
7. [价值评估](#七价值评估)
8. [当前限制与下一步](#八当前限制与下一步)

---

## 一、知识模型设计

### 1.1 设计原则

把文章变成知识，需要回答三个问题：

| 问题 | Knowledge Layer 的回答 |
|------|----------------------|
| **发生了什么？** | event_type + topic + subcategory |
| **谁受影响？** | entities + affected_parties + jurisdiction |
| **所以呢？** | impact + action_required + urgency |

### 1.2 核心模型：risk_event_v1

```
risk_event_v1
├── meta                    # 事件元信息
│   ├── event_id            # RIE-YYYYMMDD-NNNN
│   ├── title_cn            # 中文标题（术语标准化版本）
│   ├── title_en            # 英文原标题
│   ├── confidence          # 0.0-1.0
│   └── source_candidate_id # 关联到 candidates 表
│
├── source                  # 来源机构
│   ├── name                # OFAC / FinCEN / MAS / HKMA / Visa / ...
│   ├── source_type         # regulatory_website / card_network / press_release
│   ├── source_url
│   └── reference_number    # PSN01 / Mastercard Circular / MAS Notice
│
├── jurisdiction            # 管辖范围
│   ├── primary             # SG / HK / US / IN / JP / global
│   ├── secondary           # ["IR", "global"]
│   └── extraterritorial    # true/false
│
├── classification          # 事件分类
│   ├── event_type          # regulatory_signal / enforcement_action / ...
│   ├── topic               # stablecoin_regulation / sanctions / aml_cft
│   ├── urgency             # immediate / short_term / medium_term / informational
│   └── confidence          # confirmed / draft / proposal / rumor
│
├── entities                # 涉及实体
│   └── [{name, type, role}]
│
├── affected_parties        # 影响对象
│   ├── directly_affected   # [MSB, PSP, bank, crypto_exchange, ...]
│   ├── products            # [cross_border_remittance, card_acquiring, ...]
│   └── channels            # [online_payment, pos_terminal, ...]
│
├── impact                  # 影响评估
│   ├── risk_type           # [regulatory_penalty, compliance_cost_increase]
│   ├── business_impact     # 业务影响摘要（行业解读）
│   ├── compliance_impact   # 合规影响（制度/筛查/报告变更）
│   ├── china_relevance     # direct / indirect / low / none
│   └── china_relevance_detail
│
├── action                  # 行动项
│   ├── action_required     # true/false
│   ├── action_type         # [update_sanctions_screening, conduct_impact_assessment]
│   ├── action_owner        # compliance_officer / mlro / product_manager
│   ├── effective_date
│   └── deadline
│
└── references              # 系统交叉引用
    ├── candidate_id
    ├── agent_json_path
    ├── related_event_ids
    ├── editorial_score
    └── glossary_terms_matched
```

### 1.3 覆盖监管来源验证

| 来源 | 检测方式 | 测试结果 |
|------|----------|----------|
| OFAC | 大写缩写匹配 | ✅ `OFAC` → US, extraterritorial |
| FinCEN | 全称匹配 | ✅ `Financial Crimes Enforcement Network` → US |
| FATF | 大写缩写匹配 | ✅ `FATF` → global |
| HKMA | 全称 + 缩写 | ✅ `Hong Kong Monetary Authority` / `HKMA` → HK |
| MAS | 大写缩写匹配 | ✅ 仅在 `MAS ` 出现时匹配（非 `master`） |
| RBI | 全称 + 缩写 | ✅ `Reserve Bank of India` / `RBI` → IN |
| Visa | 全称匹配 | ✅ |
| Mastercard | 全称匹配 | ✅ |

---

## 二、Extraction Schema

### 2.1 文件位置

```
knowledge/schema/risk_event_v1.json
```

### 2.2 字段约束

| 字段 | 枚举值数量 | 必填 | 示例 |
|------|-----------|------|------|
| source.name | 16 | ✅ | OFAC, MAS, Visa |
| source.source_type | 7 | ✅ | regulatory_website, card_network |
| jurisdiction.primary | 11 | ✅ | SG, HK, US, global |
| classification.event_type | 6 | ✅ | enforcement_action, regulatory_signal |
| classification.topic | 21 | ✅ | sanctions, stablecoin_regulation |
| classification.urgency | 5 | ✅ | immediate, short_term |
| entities[].type | 10 | ✅ | regulator, sanctioned_entity |
| affected_parties.directly_affected[] | 10 | ✅ | money_services_business |
| affected_parties.products[] | 10 | ❌ | cross_border_remittance, stablecoin |
| affected_parties.channels[] | 7 | ❌ | bank_transfer, crypto_exchange_platform |
| impact.risk_type[] | 9 | ✅ | regulatory_penalty |
| action.action_type[] | 12 | ❌ | update_sanctions_screening |
| action.action_owner | 9 | ❌ | compliance_officer |
| impact.china_relevance | 4 | ✅ | direct / indirect / low / none |
| classification.confidence | 4 | ✅ | confirmed / draft / proposal / rumor |

---

## 三、Extraction Prompts

### 3.1 Prompt 文件列表

| 文件 | 对应 event_type | 设计重点 |
|------|----------------|----------|
| `regulatory_signal.md` | regulatory_signal | 规则制定/修订/咨询/指引 |
| `enforcement_action.md` | enforcement_action | 制裁/罚款/执法/处罚 |
| `payment_operations.md` | payment_operations | 卡组织规则/费率/拒付/清算 |
| `market_structure.md` | market_structure | 市场进入/退出/收购/合作 |
| `stablecoin_settlement.md` | stablecoin_settlement | 稳定币/CBDC/结算系统 |

### 3.2 Prompt 设计模式

每个 Prompt 包含四部分：

```
1. Role — 领域专家角色定义
2. Key signals — 需要从文本中识别的关键信号清单
3. Extraction contract — 字段映射规则和默认值策略
4. Output format — 引用 risk_event_v1 schema 示例
```

### 3.3 调用方式

```bash
# 生成可发送给 Claude/DeepSeek 的 prompt
python3 scripts/extract_knowledge.py --file article.txt --prompt-only > prompt.md

# 直接提取（规则引擎）
python3 scripts/extract_knowledge.py --file article.txt --output event.json
```

---

## 四、提取器实现

### 4.1 文件位置

```
scripts/extract_knowledge.py
```

### 4.2 架构

```
Input: candidate / file / stdin
          │
          ▼
  ┌──────────────────────┐
  │ classify_event_type() │  ← 基于关键词的规则分类
  │  → enforcement_action │     5 类 x 20-30 关键词
  │  → regulatory_signal  │     权重 = 出现次数 x 2 + 前置位置奖励 x 3
  │  → payment_operations │     置信度 = min(1.0, max(0.5, score/20))
  │  → market_structure   │
  │  → stablecoin_settlement
  └──────────┬───────────┘
             ▼
  ┌──────────────────────┐
  │ classify_source()     │  ← 16 个已知来源匹配
  │  → name / type / juris│     - 缩写: 大写精确匹配 (OFAC, MAS)
  │                       │     - 全称: 小写模糊匹配
  └──────────┬───────────┘
             ▼
  ┌──────────────────────┐
  │ extract_knowledge()   │  ← 主提取函数
  │  → 构建完整 risk_event│     - 基于规则的 15 个辅助函数
  │     JSON              │     - 分类影响对象/风险类型/行动项
  └──────────┬───────────┘
             ▼
  ┌──────────────────────┐
  │ write_event()         │  ← 写入 knowledge/events/
  │  → 生成 RIE-ID         │     - 文件名: {source}_{event_id}.json
  │  → 写入文件            │
  └──────────────────────┘
```

### 4.3 规则引擎设计

提取分三个阶段：

#### Phase 1: 信号检测（classify_event_type）

```
for each event_type:
  for each keyword in event_type.keywords:
    if kw in text.lower():
      score += 2
      if kw position < 200: score += 3  # 前置奖励
  best = max(score)

confidence = min(1.0, max(0.5, best_score / 20.0))
```

#### Phase 2: 来源检测（classify_source）

```
缩写匹配（3-4 字符大写）: 直接查 uppercase(text)
全称匹配（多词短语）: 查 lowercase(text)
优先级: 长短语 > 短缩写
```

#### Phase 3: 知识构建（extract_knowledge）

```
基于 event_type 和 source 的规则表:
  → directly_affected: 按 source 分类
  → risk_type: 按 event_type 分类
  → action_type: 按 source + event_type 分类
  → china_relevance: 关键词检测
  → urgency: 按 event_type + confidence 计算
```

### 4.4 CLI 命令

#### extract_knowledge.py（底层引擎）

| 参数 | 用途 | 示例 |
|------|------|------|
| `--file` / `-f` | 从文件读取 | `--file article.txt` |
| `--candidate` / `-c` | 从 DB 读取 | `--candidate 2` |
| `--stdin` | 从管道读取 | `echo "..." \| ./extract_knowledge.py --stdin` |
| `--output` / `-o` | 指定输出路径 | `--output event.json` |
| `--dry-run` | 仅显示分类结果 | `--dry-run` |
| `--prompt-only` / `-p` | 仅生成 prompt | `--prompt-only > prompt.md` |
| `--event-type` | 覆盖事件类型 | `--event-type enforcement_action` |

#### ri.py（集成 CLI，推荐日常使用）

| 命令 | 用途 | 示例 |
|------|------|------|
| `extract <id>` | 从 Editor DB 提取单条候选 | `ri.py extract 5 --dry-run` |
| `extract-all --from <jsonl>` | 从 JSONL 批量提取 | `ri.py extract-all --from candidates/import_20260605.jsonl` |
| `knowledge-list` | 列出所有已提取事件 | `ri.py knowledge-list` |
| `knowledge-show <id>` | 查看单条事件 JSON | `ri.py knowledge-show ofac_RIE-20260605-2931` |

> `extract` 和 `extract-all` 带有 `--dry-run` 参数，仅显示分类结果不写文件。

### 4.5 与翻译层复用关系

```
translate_risk_text.py (已有)
  → literal_translation        ← Hy-MT2-1.8B (oMLX)
  → terminology_normalized     ← Glossary v1
  → localized_interpretation   ← placeholder

extract_knowledge.py (新建)
  → classify_event_type        ← 规则引擎
  → classify_source            ← 来源匹配表
  → build_knowledge            ← 规则表 + prompt 模板
  → prompt_only                ← 复用 glossary 做 context
```

两者当前独立运行。未来可在 publish 流程中先翻译后提取。

---

## 五、样本知识事件

### 5.1 生成事件列表

#### 初始样本（3 条）

| 事件文件 | 来源 | 类型 | 管辖 | 置信度 |
|----------|------|------|------|--------|
| `ofac_iran_exchange_2026.json` | OFAC | enforcement_action | US | 1.00 |
| `fincen_aml_reform_2026.json` | FinCEN | regulatory_signal | US | 0.65 |
| `rbi_remittance_2026.json` | RBI | regulatory_signal | IN | 0.50 |

#### 20260605 质量回放（8 条）

| 事件文件 | 来源 | 类型 | 管辖 | 置信度 | 候选来源 |
|----------|------|------|------|--------|----------|
| `ofac_RIE-20260605-2931.json` | OFAC | enforcement_action | US | 1.00 | 伊朗交易所制裁 |
| `fincen_RIE-20260605-2818.json` | FinCEN | regulatory_signal | US | 0.50 | AML/CFT 改革 |
| `fincen_RIE-20260605-2192.json` | FinCEN | enforcement_action | US | 1.00 | GENIUS Act (错分) |
| `visa_RIE-20260605-3065.json` | Visa | payment_operations | GLOBAL | 1.00 | VAMP 门槛收紧 |
| `mastercard_RIE-20260605-1238.json` | Mastercard | payment_operations | GLOBAL | 1.00 | ECP + 授权费 |
| `mas_RIE-20260605-2612.json` | MAS | stablecoin_settlement | SG | 0.75 | 加密资产审慎框架 |
| `rbi_RIE-20260605-2587.json` | RBI | market_structure | IN | 0.50 | 非银行汇款框架 |
| `eba_RIE-20260605-1659.json` | EBA | stablecoin_settlement | EU | 0.85 | NYDFS+EBA MoU |

### 5.2 验证结果

| 验证项 | OFAC | FinCEN | RBI |
|--------|------|--------|-----|
| event_type 分类正确 | ✅ enforcement_action | ✅ regulatory_signal | ✅ regulatory_signal |
| source 识别正确 | ✅ OFAC | ✅ FinCEN | ✅ RBI |
| jurisdiction 正确 | ✅ US | ✅ US | ✅ IN |
| extraterritorial 正确 | ✅ true | ✅ true | ✅ false |
| urgency 正确 | ✅ immediate | ✅ short_term | ✅ short_term |
| china_relevance 合理 | ✅ low | ✅ low | ✅ indirect |
| entities 包含发布者 | ✅ OFAC | ✅ FinCEN | ✅ RBI |
| affected_parties 合理 | ✅ MSB/bank/PSP | ✅ MSB/bank/PSP | ✅ PSP/bank |
| action_required 正确 | ✅ true | ✅ true | ✅ true |
| glossary_keywords 匹配 | ✅ 4 个 | ✅ 1 个 | ✅ 1 个 |

---

## 六、与现有系统的关系

### 6.1 完整数据流

```
Agent 采集
    │
    ▼
candidates/import_YYYYMMDD.jsonl
    │ import_candidates.py
    ▼
┌────────────────────────────────────────────────────────────────┐
│                    Editor DB                                    │
│  candidates → analyses → reviews → published                   │
└────────────────────────────────────────────────────────────────┘
    │ publish 流程
    ▼
┌────────────────────────────────────────────────────────────────┐
│               Multi-Channel Output                             │
│  posts/{slug}.json  →  agent.json                              │
│  posts/{slug}.md    →  wechat.md   →  公众号                   │
│                      →  moments.txt →  朋友圈                   │
└────────────────────────────────────────────────────────────────┘
    │
    ▼
┌────────────────────────────────────────────────────────────────┐
│           Translation Tuning Layer v1    ←  本机 Hy-MT2        │
│  literal_translation → terminology_normalized → (interpreted)  │
└────────────────────────────────────────────────────────────────┘
    │
    ▼
┌────────────────────────────────────────────────────────────────┐
│  ⭐  Knowledge Extraction Layer v1    ←  本次新增               │
│                                                                 │
│  输入: candidate / 翻译输出 / 原文                              │
│                                                                 │
│  流程: classify → extract → validate → store                   │
│                                                                 │
│  输出: knowledge/events/RIE-YYYYMMDD-NNNN.json                  │
│        ├── 结构化知识字段                                       │
│        ├── 影响评估 + 行动项                                    │
│        └── 系统交叉引用                                         │
└────────────────────────────────────────────────────────────────┘
    │                    │                    │
    ▼                    ▼                    ▼
┌──────────┐   ┌──────────────┐   ┌──────────────────┐
│ Agent QA │   │  周报生成器   │   │  搜索 + 趋势分析  │
│          │   │              │   │                  │
│ 读取     │   │ 按 event_type│   │ 按 jurisdiction   │
│ events/  │   │  + urgency   │   │  + event_type     │
│ 直接回答 │   │ 自动筛选     │   │ + topic 聚合查询  │
└──────────┘   └──────────────┘   └──────────────────┘
```

### 6.2 与 Editorial Framework 的对应关系

| Editorial Framework 栏目 | event_type | 示例 |
|-------------------------|------------|------|
| 栏目一：监管信号 | regulatory_signal | MAS 支付服务法修订 |
| 栏目二：执法观察 | enforcement_action | OFAC 制裁 / FinCEN 处罚 |
| 栏目三：市场结构 | market_structure | SWIFT 新平台上线 |
| 栏目四：支付运营 | payment_operations | Visa 拒付码更新 |
| 栏目五：稳定币与结算 | stablecoin_settlement | HKMA 稳定币监管 |
| 栏目六：KYB/AML 实践 | kyb_aml_practice | FATF 新指引 |

### 6.3 未来直接读取 Knowledge Layer 的模块

| 模块 | 读取方式 | 预期用途 |
|------|----------|----------|
| Agent QA | 按 event_id 检索 | 回答"最近 OFAC 有什么新制裁？" |
| 周报生成 | 按 event_type + urgency 筛选 | 自动选择本周 Top 事件 |
| 搜索模块 | 按 topic / jurisdiction / entities 全文搜索 | 跨事件检索 |
| 趋势分析 | 按 topic + month 聚合 | 显示监管热点变化 |
| 行业图谱 | 按 entities 关联 | 显示监管机构 - 被制裁实体关系 |
| 渠道筛选 | 按 editorial_score + china_relevance | 决定进入公众号/周报/知识库 |

### 6.4 不改变的现有系统

- ❌ 不修改 Editor DB schema（events 独立存储）
- ❌ 不修改 agent.json 输出结构（events 是互补而非替代）
- ❌ 不修改 publish 流程（events 在 publish 之后独立运行）

---

## 七、价值评估

### 7.1 500 条事件能做什么

| 能力 | 说明 | 技术实现 |
|------|------|----------|
| **Agent 问答** | "Q2 2026 OFAC 制裁了多少家交易所？" | 按 source=OFAC + event_type=enforcement_action 过滤 |
| **搜索** | "MAS 稳定币监管" → 按 topic=stablecoin_regulation + jurisdiction=SG 返回 | knowledge/events/ 目录 JSON 全文搜索 |
| **周报自动生成** | 本周 enforcement = 3 条, regulatory = 5 条 → 自动排布版面 | 按 urgency + collected_at 排序 Top N |
| **趋势分析** | 监管信号从 Q1 10 条 → Q2 18 条 → 监管趋严 | 按 event_type + 月聚合 |
| **行业图谱** | OFAC → 制裁实体（伊朗交易所）→ 关联金融机构 | entities[].name 跨事件关联 |
| **渠道分发** | 高 china_relevance + 高 editorial_score → 公众号 | 组合过滤条件 |
| **合规日历** | effective_date 按时间轴排列 → 合规团队优先级 | 按 effective_date + urgency 排序 |
| **风险雷达** | 按 jurisdiction 聚合 → 显示哪些地区监管活动最密集 | GROUP BY jurisdiction.primary |

### 7.2 事件量级估算

| 时间 | 估算事件数 | 存储量（JSON） | 说明 |
|------|-----------|---------------|------|
| 当前 | 11 | ~55 KB | v1 + 20260605 质量回放 |
| 1 个月 | 60-80 | ~400 KB | 每日 2-3 条候选 |
| 1 年 | 500-800 | ~4 MB | 持续运营 |
| 3 年 | 1500-2500 | ~12 MB | 归档总量 |

### 7.3 ROI 分析

| 投入 | 产出 |
|------|------|
| ~400 行 Python 规则引擎 | 自动分类 + 提取，无需 GPU/API |
| 5 个 prompt 模板 | 可手动或 LLM 辅助提取 |
| 1 个 JSON schema | 统一知识结构，模块间互通 |
| 零新增依赖 | 仅用标准库 + 已有 oMLX |

---

## 八、当前限制与下一步

### 8.1 当前限制

| 限制 | 说明 | 影响 |
|------|------|------|
| 规则引擎精度有限 | 关键词匹配无法理解上下文 | regulatory_signal 和 enforcement_action 可能混淆（GENIUS Act NPRM 错分为 enforcement_action） |
| 置信度启发式 | 基于关键词密度非语义分析 | FinCEN 的 confidence 仅 0.50 |
| 无 LLM 增强 | prompt-only 模式需手动复制到 Claude | localized_interpretation 和 business_impact 字段为空 |
| 未集成 publish 流 | 需手动调用 extract_knowledge.py | 不能自动在发布时生成事件 |
| entities 提取简单 | 只提取 source 作为发布者 | 无法从正文提取被制裁实体/监管对象名称 |
| 无翻译层自动调用 | extract 不会自动调用 translate | 需要先翻译再提取 |
| **business_impact / compliance_impact 始终为空** | 规则引擎无业务语义提取 | 8/8 条回放中此字段为空 |
| **effective_date / deadline 始终为空** | 无日期提取逻辑 | 8/8 条缺少时间维度的行动指引 |
| **china_relevance 误报** | "CNP"中的"cn"子串触发 false positive | Visa/Mastercard 事件错误标记为 direct |
| **多来源事件只捕获一个 source** | classify_source 返回单值 | NYDFS+EBA MoU 只捕获 EBA，丢失 US 管辖 |

### 8.2 下一步建议

| 优先级 | 项目 | 说明 |
|--------|------|------|
| P0 | **translations 表 DDL** | 将翻译结果持久化，知识提取可直接读取 |
| P0 | **entities 关键词表** | 扩展实体提取规则，覆盖常见被制裁实体 |
| P1 | **publish 钩子集成** | 在 publish 完成后自动调用 extract_knowledge.py |
| P1 | **LLM 解读通道** | 将 localized_interpretation + business_impact 接入 Claude API（仅高价值事件） |
| P1 | **日期提取规则** | 从正文匹配 effective_date / deadline，当前 8/8 条缺失 |
| P1 | **china_relevance 修复** | "cn" 关键词过短，应使用 "\bcn\b" 或排除 CNP 等 false positive |
| P2 | **多来源事件支持** | classify_source 返回多值，NYDFS+EBA MoU 需同时捕获两个管辖 |
| P2 | **事件去重** | 基于 title_en 模糊匹配 + source + event_type，防止同一事件重复入库 |
| P2 | **knowledge CLI ✓ DONE** | `ri.py` 新增 `knowledge` 子命令已在 2026-06-05 质量回放中完成 |
| P2 | **存档策略** | `knowledge/archive/` 存放 >12 个月旧事件 |

---

## 附录：文件清单

```
knowledge/
├── schema/
│   └── risk_event_v1.json              # 知识模型 schema（23 个顶级字段）
├── prompts/
│   ├── regulatory_signal.md            # 监管信号提取 prompt
│   ├── enforcement_action.md           # 执法行动提取 prompt
│   ├── payment_operations.md           # 支付运营提取 prompt
│   ├── market_structure.md             # 市场结构提取 prompt
│   └── stablecoin_settlement.md        # 稳定币与结算提取 prompt
├── events/
│   ├── ofac_iran_exchange_2026.json         # OFAC 制裁样本（v1 初始）
│   ├── fincen_aml_reform_2026.json          # FinCEN AML 样本（v1 初始）
│   ├── rbi_remittance_2026.json             # RBI 汇款样本（v1 初始）
│   ├── ofac_RIE-20260605-2931.json          # 伊朗交易所制裁（2026-06-05）
│   ├── fincen_RIE-20260605-2818.json        # AML/CFT 改革 NPRM（2026-06-05）
│   ├── fincen_RIE-20260605-2192.json        # GENIUS Act（错分，2026-06-05）
│   ├── visa_RIE-20260605-3065.json          # VAMP 门槛（2026-06-05）
│   ├── mastercard_RIE-20260605-1238.json    # ECP + 授权费（2026-06-05）
│   ├── mas_RIE-20260605-2612.json           # 加密资产审慎框架（2026-06-05）
│   ├── rbi_RIE-20260605-2587.json           # 非银行汇款框架（2026-06-05）
│   └── eba_RIE-20260605-1659.json           # NYDFS+EBA MoU（2026-06-05）
└── archive/                            # 存档目录

scripts/
├── extract_knowledge.py                # 提取器（~660 行，纯 Python）
└── ri.py                               # 集成 CLI（新增 knowledge 子命令）
```
