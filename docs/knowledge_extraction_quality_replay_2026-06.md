# Knowledge Extraction Layer v1 — 质量回放报告 2026-06-05

> 版本：v1 | 回放日期：2026-06-05 | 测试对象：import_20260605.jsonl（8 条候选）

---

## 目录

1. [测试方法](#一测试方法)
2. [总体结果](#二总体结果)
3. [系统性问题](#三系统性问题)
4. [逐条质量问题](#四逐条质量问题)
5. [回放验证项对照](#五回放验证项对照)
6. [修复记录](#六修复记录)
7. [总结与行动项](#七总结与行动项)

---

## 一、测试方法

### 1.1 流程

```
candidates/import_20260605.jsonl  (8 条候选)
    │  ri.py extract-all --from candidates/import_20260605.jsonl
    ▼
temp formatted text per candidate
    │  subprocess → extract_knowledge.py --file <tmp>
    ▼
knowledge/events/  (8 JSON files)
    │
    ▼
Quality check: 9 fields per event
```

### 1.2 检查维度

| 维度 | 检查项 |
|------|--------|
| jurisdiction | 管辖地是否正确、是否包含多管辖 |
| event_type | 分类是否准确（6 类） |
| affected_parties | directly_affected 是否合理 |
| business_impact | 是否为空、内容是否合理 |
| compliance_impact | 是否为空、内容是否合理 |
| china_relevance | 是否与文本一致、有无 false positive |
| action_required | 是否需要行动、与实际是否一致 |
| effective_date | 是否有值、值与原文是否一致 |
| confidence | 置信度是否合理 |

### 1.3 命令验证

```bash
# Dry-run 分类验证
python3 scripts/ri.py extract-all --from candidates/import_20260605.jsonl --dry-run

# 实际提取
python3 scripts/ri.py extract-all --from candidates/import_20260605.jsonl

# 查看结果
python3 scripts/ri.py knowledge-list
python3 scripts/ri.py knowledge-show ofac_RIE-20260605-2931
```

---

## 二、总体结果

### 2.1 成功率

| 指标 | 值 |
|------|-----|
| 候选总数 | 8 |
| 成功提取 | 8 (100%) |
| 提取错误（崩溃） | 0 |
| 文件写入成功 | 8 |
| 文件去重无覆盖 | 8 |

### 2.2 分类统计

| event_type | 条数 | 准确 | 错误 |
|-----------|------|------|------|
| enforcement_action | 2 | 1 | 1（GENIUS Act NPRM 错分） |
| regulatory_signal | 1 | 1 | 0 |
| payment_operations | 2 | 2 | 0 |
| market_structure | 1 | 1 | 0 |
| stablecoin_settlement | 2 | 2 | 0 |

### 2.3 字段填充率

| 字段 | 填充率 | 评估 |
|------|--------|------|
| event_type | 8/8 (100%) | 1 条错误分类 |
| source.name | 8/8 (100%) | 1 条单 source（应为双 source） |
| jurisdiction | 8/8 (100%) | 1 条缺 US 管辖 |
| confidence | 8/8 (100%) | 全部有值 |
| entities | 8/8 (100%) | 仅含 source，缺失其他实体 |
| affected_parties | 8/8 (100%) | 模板化输出，未按具体事件调整 |
| risk_type | 8/8 (100%) | 按 event_type 模板填充 |
| china_relevance | 8/8 (100%) | 2 条 false positive |
| action_required | 8/8 (100%) | 2 条应为 True 但为 False |
| **business_impact** | **0/8 (0%)** | **全部为空** |
| **compliance_impact** | **0/8 (0%)** | **全部为空** |
| **effective_date** | **0/8 (0%)** | **全部为空** |
| **deadline** | **0/8 (0%)** | **全部为空** |
| source_url | 0/8 (0%) | 全部为空（--file 模式限制） |
| candidate_id | 0/8 (0%) | 全部为 null（--file 模式限制） |

---

## 三、系统性问题

### S1 — business_impact / compliance_impact 始终为空

**影响**: 8/8 条候选
**根因**: `extract_knowledge.py` 的 `extract_knowledge()` 函数未实现这两个字段的填充逻辑。当前的 `impact` 块只设置了 `risk_type` 和 `china_relevance`。

**事件 JSON 中的表现**:
```json
"impact": {
    "risk_type": ["regulatory_penalty", "licensing_restriction"],
    "business_impact": "",
    "compliance_impact": "",
    "china_relevance": "low",
    "china_relevance_detail": ""
}
```

### S2 — effective_date / deadline 始终为空

**影响**: 8/8 条候选
**根因**: 无日期提取逻辑。候选文本中明确包含发布日、生效日、截止日等关键日期，但规则引擎不提取。

**原文中存在但未提取的日期**:
| 候选 | 日期 |
|------|------|
| #1 OFAC 制裁 | 2026-06-02（发布日期） |
| #2 FinCEN AML | 评论截止 2026-06-09 |
| #3 GENIUS Act | 评论截止 2026-06-09 |
| #4 Visa VAMP | 2026-04-01（生效） |
| #5 Mastercard ECP | 2026（年度更新） |
| #6 MAS 框架 | 咨询截止 2026-05-18 |
| #7 RBI 框架 | 2026-05-13（通函日期） |
| #8 NYDFS+EBA | 2026-06-02（MoU 日期）；2026-07-01（MiCA 执行） |

### S3 — entities 只捕获 source/publisher

**影响**: 8/8 条候选
**根因**: `extract_knowledge()` 只将 `classify_source()` 的结果放入 entities 列表，不从正文提取被制裁实体、监管对象、市场参与者等。

**缺失的实体示例**:
- #1: Nobitex, Wallex, Bitpin, Ramzinex, Amir Hossein Rad, Seyed Ali Khoee
- #3: PPSIs, U.S. Treasury, OFAC
- #7: Authorized Dealer banks, non-bank fintech entities
- #8: NYDFS, stablecoin issuers

### S4 — china_relevance false positive：CNP → "cn"

**影响**: #4 Visa VAMP、#5 Mastercard ECP 两条
**根因**: `china_relevance` 检测函数将 "cn" 作为直接关键词，而两篇候选正文均包含 "CNP"（Card Not Present）缩写。"CNP" 小写化为 "cnp" 包含子串 "cn"，触发 `china_relevance = "direct"`。

```python
# extract_knowledge.py, extract_china_relevance()
keywords_direct = ["chinese", "china", "hong kong", ..., "cn", "cny"]
# "cn" in "cnp" → True!
```

### S5 — 多来源事件只捕获一个 source

**影响**: #8 NYDFS+EBA MoU
**根因**: `classify_source()` 返回单值 (name, source_type, jurisdiction)。MoU 类事件涉及两个对等监管机构，但知识模型只支持一个 primary source。

| 实际 | 提取结果 |
|------|----------|
| NYDFS (US) + EBA (EU) | EBA 仅 (EU) |
| 双管辖 | 缺 US |

---

## 四、逐条质量问题

### C1 — OFAC 制裁伊朗交易所

| 字段 | 预期 | 实际 | 评估 |
|------|------|------|------|
| event_type | enforcement_action | enforcement_action | ✅ |
| source | OFAC | OFAC | ✅ |
| jurisdiction | US | US | ✅ |
| entities | OFAC, Nobitex, Wallex, Bitpin, Ramzinex, individuals | 仅 OFAC | ⚠️ 缺 6 个实体 |
| affected_parties | MSB, bank, crypto_exchange | MSB, bank, PSP | ⚠️ 缺 crypto_exchange |
| business_impact | 全球制裁筛查流需更新名单 | 空 | ❌ |
| compliance_impact | 需要在制裁筛查工具中添加 4 个交易所 + 2 个个人 | 空 | ❌ |
| china_relevance | indirect（secondary sanctions） | low | ⚠️ 应为 indirect |
| effective_date | 2026-06-02 | 空 | ❌ |
| action_required | true | true | ✅ |

### C2 — FinCEN AML/CFT 改革

| 字段 | 预期 | 实际 | 评估 |
|------|------|------|------|
| event_type | regulatory_signal | regulatory_signal | ✅ |
| source | FinCEN | FinCEN | ✅ |
| jurisdiction | US | US | ✅ |
| entities | FinCEN, OCC, FDIC, NCUA, Federal Reserve | 仅 FinCEN | ⚠️ 缺 4 个 |
| confidence | >0.65 | 0.50 | ⚠️ 偏低 |
| business_impact | 各机构需评估有效性标准下的合规程序重设计 | 空 | ❌ |
| effective_date | 评论截止 2026-06-09 | 空 | ❌ |

### C3 — GENIUS Act 合规规则

| 字段 | 预期 | 实际 | 评估 |
|------|------|------|------|
| **event_type** | **regulatory_signal** | **enforcement_action** | **❌ 错误分类** |
| source | FinCEN | FinCEN | ✅ |
| jurisdiction | US | US | ✅ |
| entities | FinCEN, OFAC, PPSIs, U.S. Treasury | 仅 FinCEN | ⚠️ |
| business_impact | 稳定币发行人需建立五支柱合规体系 | 空 | ❌ |
| effective_date | 评论截止 2026-06-09 | 空 | ❌ |

**根因**: 正文包含 "sanction"、"ofac" 等 enforcement_action 关键词且出现位置靠前，权重压过了 "regulation"、"notice" 等 regulatory_signal 关键词。规则引擎无法区分"OFAC 发布新规"和"OFAC 执行处罚"。

### C4 — Visa VAMP 门槛收紧

| 字段 | 预期 | 实际 | 评估 |
|------|------|------|------|
| event_type | payment_operations | payment_operations | ✅ |
| source | Visa | Visa | ✅ |
| china_relevance | low | **direct** | ❌ false positive |
| effective_date | 2026-04-01 | 空 | ❌ |
| action_required | true | true | ✅ |

### C5 — Mastercard ECP + 授权费

| 字段 | 预期 | 实际 | 评估 |
|------|------|------|------|
| event_type | payment_operations | payment_operations | ✅ |
| source | Mastercard | Mastercard | ✅ |
| china_relevance | low | **direct** | ❌ false positive |
| affected_parties | 应包含 subscription billing | 通用模板 | ⚠️ |
| action_required | true | true | ✅ |

### C6 — MAS 加密资产审慎框架

| 字段 | 预期 | 实际 | 评估 |
|------|------|------|------|
| event_type | stablecoin_settlement | stablecoin_settlement | ✅ |
| source | MAS | MAS | ✅ |
| jurisdiction | SG | SG | ✅ |
| action_required | **true**（银行需关注 2% 暴露上限） | false | ⚠️ 应为 True |
| business_impact | 在新加坡持有加密资产的银行受 2% Tier 1 资本上限限制 | 空 | ❌ |
| effective_date | 咨询已关闭（2026-05-18） | 空 | ❌ |

### C7 — RBI 非银行汇款框架

| 字段 | 预期 | 实际 | 评估 |
|------|------|------|------|
| event_type | market_structure | market_structure | ✅ |
| source | RBI | RBI | ✅ |
| jurisdiction | IN | IN | ✅ |
| action_required | **true**（非银行机构可申请进入印度汇款市场） | false | ⚠️ 应为 True |
| business_impact | 为跨境支付公司打开印度对外汇款通道 | 空 | ❌ |
| china_relevance | indirect（跨境支付相关） | indirect | ✅ |

### C8 — NYDFS+EBA 稳定币 MoU

| 字段 | 预期 | 实际 | 评估 |
|------|------|------|------|
| event_type | stablecoin_settlement | stablecoin_settlement | ✅ |
| **source** | **NYDFS / EBA** | **仅 EBA** | ⚠️ 缺 NYDFS |
| **jurisdiction** | **US + EU** | **仅 EU** | ⚠️ 缺 US |
| entities | NYDFS, EBA, stablecoin issuers | 仅 EBA | ⚠️ |
| action_required | true（跨辖稳定币发行人需准备双重报告义务） | false | ⚠️ 应为 True |
| effective_date | 2026-06-02（MoU）；2026-07-01（MiCA 完全执行） | 空 | ❌ |

---

## 五、回放验证项对照

按用户要求的维度汇总：

| 验证项 | 通过 | 部分通过 | 未通过 |
|--------|------|----------|--------|
| jurisdiction | 6/8 | 1/8 (#8 缺 US) | 0/8 |
| event_type | 7/8 | 0/8 | 1/8 (#3 GENIUS Act 错分) |
| affected_parties | 8/8 | 0/8 | 0/8（模板化，但合理） |
| business_impact | 0/8 | 0/8 | **8/8 为空** |
| compliance_impact | 0/8 | 0/8 | **8/8 为空** |
| china_relevance | 6/8 | 0/8 | 2/8 (C4/C5 false positive) |
| action_required | 5/8 | 3/8 (#6 #7 #8 应为 True) | 0/8 |
| effective_date | 0/8 | 0/8 | **8/8 为空** |
| confidence | 6/8 | 2/8 (#2 0.50, #7 0.50) | 0/8 |

---

## 六、修复记录

回放过程中发现并修复了以下问题：

### F1 — Source 分类大小写

**问题**: `classify_source()` 在检测短关键词（<=4 字符）时使用 `abbrev_upper in text`（大小写敏感），导致 "Visa" 不匹配 "VISA" → source 被标记为 "Other"。

**修复**:
```python
# 原代码（大小写敏感）
if abbrev_upper in text:
# 修复后（大小写不敏感）
if re.search(pattern, text, re.IGNORECASE):
```

### F2 — MAS 误匹配 "Master Direction"

**问题**: 大小写不敏感修复后，"MAS" 匹配 "MASTER"（子串匹配），导致 RBI 候选 #7 被标记为 MAS。

**修复**: 使用 `\b` 单词边界正则替代子串匹配。

### F3 — 缺少 NYDFS 来源

**问题**: SOURCE_CLASSIFICATION 表中缺少 NYDFS 和 "european banking authority"。

**修复**: 补充两个来源配置。

---

## 七、总结与行动项

### 7.1 总体评价

Knowledge Extraction Layer v1 在 20260605 质量回放中成功提取了 8/8 条候选（100% 成功率），
event_type 分类准确率 7/8（87.5%）。核心字段分类（source、jurisdiction、event_type）表现稳定，
但关键业务字段（business_impact、compliance_impact、effective_date）全部为空，表明 v1 的规则引擎
覆盖了基础分类但缺乏深度语义提取能力。

### 7.2 按严重程度排序的行动项

| 优先级 | 问题 | 范围 | 建议方案 |
|--------|------|------|----------|
| P0 | business_impact 字段为空 | 8/8 | 对高价值事件使用 LLM 补充解读 |
| P0 | compliance_impact 字段为空 | 8/8 | 同上 |
| P0 | effective_date 字段为空 | 8/8 | 增加日期正则提取规则（ISO 8601 / "有效日期"/"截止日期"） |
| P1 | GENIUS Act 错分 | 1/8 | 为 NPRM 类文本增加"提案/征求意见/评论"高权重关键词 |
| P1 | china_relevance 误报 | 2/8 | "cn" 改用 `\bcn\b` 单词边界匹配 |
| P1 | entities 过于简单 | 8/8 | 增加被制裁实体、监管对象的关键词映射表 |
| P2 | action_required 判断 | 3/8 | 为 market_structure 增加自动 true（市场结构变化始终需要关注） |
| P2 | 多 source 支持 | 1/8 | MoU 类事件允许 entities 中包含多个 publisher |
| P2 | --file 模式缺失 metadata | 8/8 | extract-all 改用 --candidate 模式或增加 --metadata JSON 参数 |

### 7.3 CLI 集成状态

| 命令 | 状态 | 说明 |
|------|------|------|
| `ri.py extract <id>` | ✅ | 从 Editor DB 提取，支持 --dry-run |
| `ri.py extract-all --from <jsonl>` | ✅ | 从 JSONL 批量提取，含去重文件名 |
| `ri.py knowledge-list` | ✅ | 列出所有事件（含 event_type/source/date） |
| `ri.py knowledge-show <file>` | ✅ | 显示单条事件完整 JSON |
| `ri.py extract <id> --dry-run` | ✅ | 仅分类不写入 |
