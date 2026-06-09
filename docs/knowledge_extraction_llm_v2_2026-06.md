# Knowledge Extraction v2 — LLM-Assisted Extraction 设计文档

> 版本：v2 | 日期：2026-06-05 | 状态：已实现（Prompt-only 工作流）

---

## 目录

1. [背景：V1 规则边界](#一背景v1-规则边界)
2. [V2 架构](#二v2-架构)
3. [Hybrid Merge 规则](#三hybrid-merge-规则)
4. [Claude Skill 使用方式](#四claude-skill-使用方式)
5. [Prompt-Only 工作流](#五prompt-only-工作流)
6. [PoC 结果](#六poc-结果)
7. [CLI 命令参考](#七cli-命令参考)
8. [限制与风险点](#八限制与风险点)
9. [下一步：接入 ri wizard](#九下一步接入-ri-wizard)
10. [文件清单](#十文件清单)

---

## 一、背景：V1 规则边界

### 1.1 V1 质量回放结论

Knowledge Extraction v1 在 20260605 回放中发现系统性缺口：

| 字段 | 填充率 | 根因 |
|------|--------|------|
| business_impact | 0/8 | 规则引擎无法理解业务语义 |
| compliance_impact | 0/8 | 同上 |
| effective_date | 0/8 | 无日期提取逻辑 |
| deadline | 0/8 | 同上 |
| china_relevance | 2/8 误报 | "CNP" 匹配 "cn" 正则 |
| event_type | 1/8 错分 | GENIUS Act NPRM 误判为 enforcement_action |
| entities | 仅含 source | 无实体抽取规则 |

### 1.2 规则引擎适合做什么

```
✅ 擅长：                 ❌ 不擅长：
source 识别 (OFAC/FATF)    business_impact 业务语义
jurisdiction 判断 (US/SG)  compliance_impact 合规解读
event_type 基础分类         effective_date 日期提取
affected_parties 模板      china_relevance 精细判断
keyword 级的置信度          nuanced 行动建议
```

### 1.3 V2 设计原则

1. **保留 V1 作为 baseline** — 不做任何替换或删除
2. **LLM 只补 smart fields** — 不重新分类 event_type/source/jurisdiction
3. **Prompt-only 工作流** — 不直接调用 API，手工复制粘贴
4. **合并严格按字段归属** — 明确记录每个字段由谁决定
5. **审计优先** — `llm_changes[]` 记录每个 LLM 改动的 before/after

---

## 二、V2 架构

### 2.1 整体流程

```
┌─────────────────────────────────────────────────────────────────────┐
│  V1 Rule Engine (extract_knowledge.py)                              │
│  → 分类: event_type / source / jurisdiction / entities              │
│  → 模板: affected_parties / risk_type / action_type                 │
│  → 输出: baseline JSON (smart fields = empty/default)               │
└───────────────────────┬─────────────────────────────────────────────┘
                        ▼
┌─────────────────────────────────────────────────────────────────────┐
│  LLM Prompt Generator (extract_knowledge_llm.py --prompt-only)      │
│  → 读取 V1 baseline                                                 │
│  → blank smart fields (business_impact, etc.)                       │
│  → 填充 prompt template (llm_extraction_v2.md)                      │
│  → 输出: prompt.md + baseline.json + llm_expected_schema.json       │
└───────────────────────┬─────────────────────────────────────────────┘
                        ▼
                ┌───────────────────┐
                │   Claude Skill    │  ← 手工复制粘贴 prompt.md
                │   (人工阅读+填写) │     到 Claude 执行
                └────────┬──────────┘
                         ▼
                ┌───────────────────┐
                │  LLM Output JSON  │  ← 复制粘贴回文件
                └────────┬──────────┘
                         ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Hybrid Merger (extract_knowledge_llm.py --apply / ri.py apply)     │
│  → 读取 V1 baseline + LLM output                                   │
│  → 按 field ownership 合并                                          │
│  → 输出: hybrid event JSON (extraction_method: hybrid_rule_llm)     │
│  → 审计: llm_changes[] 记录所有改动                                  │
└─────────────────────────────────────────────────────────────────────┘
```

### 2.2 文件结构

```
scripts/
├── extract_knowledge.py          # V1 规则引擎 (~660 行)
├── extract_knowledge_llm.py      # V2 LLM 编排器 (~350 行)
└── ri.py                         # CLI 入口 (新增 3 个 knowledge 子命令)

knowledge/
├── prompts/
│   ├── llm_extraction_v2.md      # LLM prompt 模板 (~200 行)
│   └── (5 个 V1 prompts)
└── events_llm_poc/               # PoC 样本
    ├── 1/  baseline.json + prompt.md + merged_sample.json
    ├── 2/  baseline.json + prompt.md + merged_sample.json
    └── 7/  baseline.json + prompt.md + merged_sample.json
```

### 2.3 关键设计决策

| 决策 | 理由 |
|------|------|
| LLM prompt 输出扁平 JSON | 降低 LLM 输出格式复杂度，减少 JSON 嵌套错误 |
| 扁平 key → 嵌套 path 映射 | `business_impact` → `impact.business_impact` 在 merge 时转换 |
| 不直接调用 API | 满足数据主权和成本约束，人工审核节点保证质量 |
| `meta.confidence = max(v1, llm)` | 防止任一系统的低置信度拖累整体 |

---

## 三、Hybrid Merge 规则

### 3.1 字段归属表

| 字段 | 路径 | 所有者 | 条件 |
|------|------|--------|------|
| source.name | source.name | V1 | 始终保留 |
| source.source_type | source.source_type | V1 | 始终保留 |
| source.source_url | source.source_url | V1 | 始终保留 |
| source.reference_number | source.reference_number | V1 | 始终保留 |
| jurisdiction.primary | jurisdiction.primary | V1 | 始终保留 |
| jurisdiction.secondary | jurisdiction.secondary | V1 | 始终保留 |
| jurisdiction.extraterritorial | jurisdiction.extraterritorial | V1 | 始终保留 |
| event_type | classification.event_type | V1 | 始终保留 |
| topic | classification.topic | V1 | 始终保留 |
| subcategory | classification.subcategory | V1 | 始终保留 |
| entities[] | entities | V1 | 始终保留 |
| affected_parties | affected_parties | V1 | 始终保留 |
| references | references | V1 | 始终保留 |
| **business_impact** | **impact.business_impact** | **LLM** | LLM 非空时覆盖 |
| **compliance_impact** | **impact.compliance_impact** | **LLM** | LLM 非空时覆盖 |
| **china_relevance** | **impact.china_relevance** | **LLM** | 必须是 valid enum |
| **china_relevance_detail** | **impact.china_relevance_detail** | **LLM** | LLM 非空时覆盖 |
| **action_required** | **action.action_required** | **LLM** | 始终使用 LLM |
| **effective_date** | **action.effective_date** | **LLM** | LLM 非空时覆盖 |
| **deadline** | **action.deadline** | **LLM** | LLM 非空时覆盖 |
| **action_owner** | **action.action_owner** | **LLM** | LLM 非空时覆盖 |
| **urgency** | **classification.urgency** | **LLM** | 始终使用 LLM |
| **confidence** | **classification.confidence** | **LLM** | 始终使用 LLM |
| **title_cn** | **meta.title_cn** | **LLM** | LLM 非空时覆盖 |
| confidence (numeric) | meta.confidence | 综合 | max(v1_numeric, llm_numeric) |
| extraction_method | meta.extraction_method | 系统 | "hybrid_rule_llm" |
| baseline_event_id | meta.baseline_event_id | 系统 | 记录 V1 event_id |
| llm_changes[] | meta.llm_changes | 系统 | 审计轨迹 |

### 3.2 置信度映射

LLM 输出的字符串置信度 → 数值：

| LLM 输出 | 数值 |
|----------|------|
| confirmed | 0.85 |
| draft | 0.60 |
| proposal | 0.35 |
| rumor | 0.15 |

最终 `meta.confidence = max(v1_confidence, llm_numeric)`。

### 3.3 action_type 回退

如果 LLM 返回的 `action_type` 数组为空，则回退到 V1 的值。V1 根据 event_type + source 有默认 action_type 模板。

### 3.4 审计轨迹

每个合并事件包含 `meta.llm_changes[]` 数组：

```json
{
  "field": "impact.china_relevance",
  "v1_value": "low",
  "llm_value": "indirect"
}
```

可用于：
- `knowledge-diff` 显示 exact changes
- 未来质量审计追溯每个字段来源
- 支持回滚（通过 `baseline_event_id` 重建 V1 基线）

---

## 四、Claude Skill 使用方式

### 4.1 标准工作流

```
1. ri.py knowledge-llm 1 --prompt-only
   → 生成 prompt.md (含文章原文 + V1 基线)

2. 打开 knowledge/events_llm_poc/1/prompt.md
   → 全选复制

3. 粘贴到 Claude（或任意 LLM）
   → Claude 返回 JSON

4. 保存 LLM 输出到文件
   → knowledge/events_llm_poc/1/llm_output.json

5. ri.py knowledge-apply 1 knowledge/events_llm_poc/1/llm_output.json
   → 合并 → knowledge/events/hybrid_RIE-XXXXXXXX-XXXX.json

6. ri.py knowledge-diff baseline.json merged_sample.json
   → 确认改动正确
```

### 4.2 Skill 定义建议

未来可创建 Claude Skill `knowledge-extract-v2`：

```yaml
# skills/knowledge-extract-v2/SKILL.md
name: knowledge-extract-v2
description: |
  对监管类文章做知识抽取，给出 business_impact / compliance_impact / china_relevance 等人工解读字段。
  输入：article text + v1 baseline JSON
  输出：strict JSON
prompt: |
  读取 knowledge/prompts/llm_extraction_v2.md 的完整 prompt 内容，
  将后续 {input} 填入 # Input 部分执行。
```

### 4.3 Prompt 设计要点

`llm_extraction_v2.md` 包含：

1. **Role** — 跨境支付合规分析师
2. **Output spec** — 扁平 JSON，严格字段列表
3. **Field guidance** — 每个字段的填写标准和示例
4. **Enum reference** — urgency/confidence/china_relevance 的精确枚举值
5. **Anti-fence instruction** — "输出 ONLY valid JSON, no markdown fences"
6. **Examples** — OFAC 制裁 + 咨询文件的示例

---

## 五、Prompt-Only 工作流

### 5.1 适用场景

| 场景 | 建议 |
|------|------|
| 高价值事件 (score > 8.0) | 执行完整 prompt → Claude → merge 流程 |
| 中等价值事件 (6.0-8.0) | 选择性使用 prompt，或只让 Claude 填写部分字段 |
| 低价值事件 (< 6.0) | 仅使用 V1 规则，不触发 LLM |
| 非英语源 (中文/日文) | 先用翻译层转英文，再执行标准流程 |

### 5.2 质量门禁

Prompt 设计包含以下质量保障：

- 明确要求 **不要** 重新分类 event_type/source/jurisdiction
- china_relevance 特别注释 "CNP is NOT China"
- 每个字段填 `""` 而不是瞎编（"若真的无影响则留空"）
- `reasoning_notes` 字段要求 1-4 句推理解释

### 5.3 离线使用

无需 API 密钥，无需网络。所有 prompt 生成和 merge 在本地完成。
Claude Skill 可通过 `~/.claude/commands/` 配置，或直接在 Claude Code 中 paste。

---

## 六、PoC 结果

### 6.1 测试样本

| 编号 | 候选 | V1 event_type | V1 confidence | LLM 补全字段数 |
|------|------|---------------|---------------|----------------|
| 1 | OFAC 制裁伊朗交易所 | enforcement_action | 1.00 | 11 |
| 2 | FinCEN AML 改革 | regulatory_signal | 0.50 | 9 |
| 7 | RBI 对外汇款框架 | market_structure | 0.50 | 11 |

### 6.2 Merge 效果

| 字段 | C1 OFAC | C2 FinCEN | C7 RBI |
|------|---------|-----------|--------|
| business_impact | 空 → 具体描述 | 空 → 具体描述 | 空 → 具体描述 |
| compliance_impact | 空 → 具体描述 | 空 → 具体描述 | 空 → 具体描述 |
| china_relevance | low → indirect | low (不变) | low → indirect |
| action_required | False → True | False → True | False → True |
| effective_date | 空 → 2026-06-02 | 空 (不变) | 空 → 2026-05-13 |
| deadline | 空 (不变) | 空 → 2026-06-09 | 空 (不变) |
| urgency | informational → immediate | informational → short_term | informational → short_term |
| confidence | draft → confirmed | draft → proposal | draft → confirmed |
| action_owner | 空 → compliance_officer | 空 → compliance_officer | 空 → product_manager |

### 6.3 质量问题修正

| V1 问题 | PoC 验证 |
|---------|----------|
| business_impact 为空 | ✅ 3/3 通过 LLM 填充 |
| compliance_impact 为空 | ✅ 3/3 通过 LLM 填充 |
| effective_date 为空 | ✅ 2/3 通过 LLM 填充 |
| china_relevance 误判 | ✅ "low" → "indirect" (OFAC, RBI) |
| action_required 错误 | ✅ False → True (3/3) |
| urgency 默认 informational | ✅ 3/3 修正为正确值 |

### 6.4 输出文件

每个 PoC 样本生成 5 个文件：

```
knowledge/events_llm_poc/{1,2,7}/
├── baseline.json           # V1 规则引擎输出（smart fields blanked）
├── prompt.md               # 完整 LLM prompt（含原文 + V1 baseline）
├── llm_expected_schema.json # LLM 应输出的 JSON 结构
├── mock_llm_output.json    # 模拟 LLM 输出
└── merged_sample.json      # 合并后的 hybrid event
```

---

## 七、CLI 命令参考

### 7.1 V2 命令

| 命令 | 用途 | 示例 |
|------|------|------|
| `knowledge-llm <id> --prompt-only` | 生成 LLM prompt | `ri.py knowledge-llm 1 --prompt-only` |
| `knowledge-apply <id> <llm_output.json>` | 应用 LLM 输出 | `ri.py knowledge-apply 1 llm.json` |
| `knowledge-apply <id> <file> --dry-run` | 预览合并效果 | `ri.py knowledge-apply 1 llm.json --dry-run` |
| `knowledge-diff <event_a> [<event_b>]` | 对比两个事件 | `ri.py knowledge-diff baseline.json merged.json` |

### 7.2 底层引擎

`extract_knowledge_llm.py` 也支持直接调用：

```bash
# 从 DB 候选生成 prompt
python3 scripts/extract_knowledge_llm.py --candidate 2 --prompt-only

# 从 JSONL 生成，指定输出目录
python3 scripts/extract_knowledge_llm.py --jsonl candidates/import_20260605.jsonl --jsonl-idx 1 --prompt-only --output-dir knowledge/events_llm_poc/1/

# 应用 LLM 输出
python3 scripts/extract_knowledge_llm.py --baseline baseline.json --apply llm_output.json

# 对比两个事件
python3 scripts/extract_knowledge_llm.py --diff baseline.json merged.json
```

### 7.3 V1 命令（共存）

| 命令 | 用途 |
|------|------|
| `extract <candidate_id>` | V1 提取 |
| `extract-all --from <jsonl>` | V1 批量提取 |
| `knowledge-list` | 列出所有事件 |
| `knowledge-show <event_id>` | 查看事件详情 |

---

## 八、限制与风险点

### 8.1 已知限制

| 限制 | 说明 | 影响 |
|------|------|------|
| 不直接调用 API | 需要手工复制粘贴 | 无法自动化批量处理 |
| 无事件去重 | 同一候选多次运行生成多个 event_id | events/ 目录会积累重复事件 |
| V1 实体提取限制 | entities 仅包含 source publisher | LLM prompt 中可见完整文章，但 merged JSON 不扩充 entities |
| 扁平 LLM 输出 | schema 比完整 risk_event_v1 简单 | 无法让 LLM 补充 entities/affected_parties |
| 置信度映射简单 | LLM confidence 字符串 → 数值是硬编码表 | 未来可用更细粒度映射 |
| PoC 未用真实 LLM | mock_llm_output 是人工编写 | 需要在真实 Claude 中验证 |
| action_type 回退可能丢失信息 | LLM 如果返回空数组，回退到 V1 模板 | 对需要定制 action_type 的事件不够灵活 |

### 8.2 风险点

| 风险 | 缓解措施 |
|------|----------|
| LLM 输出格式错误 | `_clean_llm_output()` 处理 fences 和额外文本 |
| LLM 产生幻觉日期 | `effective_date` 和 `deadline` 可留空，不强制要求 |
| LLM 更改不应改的字段 | Prompt 中明确标注 "DO NOT change event_type/source/jurisdiction"，merge 函数强制执行 V1 保留 |
| china_relevance 仍误判 | Prompt 中包含 "CNP is NOT China" 说明，merge 层校验 enum |
| 批量处理耗时 | 当前设计为单条 prompt 流程，未来可考虑并发 |

---

## 九、下一步：接入 ri wizard

### 9.1 集成路线

```
Phase 1 (当前): Prompt-only 工作流
  → extract_knowledge_llm.py + ri.py 命令
  → 手工复制粘贴到 Claude

Phase 2: Claude Skill 封装
  → 创建 skill/knowledge-extract-v2/
  → 在 Claude Code 中直接 /knowledge-extract <id>
  → ri.py wizard 中增加 "extract with LLM" 选项

Phase 3: 自动 API 调用（可选）
  → 如果部署了 oMLX 本地模型，可跳过手工步骤
  → 在 extract_knowledge_llm.py 增加 --api 模式
  → 需要 API key 和 endpoint 配置

Phase 4: publish 钩子集成
  → publish 完成后自动调用 LLM extraction
  → 结果存入 knowledge/events/ 供周报引用
```

### 9.2 wizard 集成建议

在 `ri.py wizard` 的 action menu 中增加：

```
8) extract with LLM (knowledge-llm <id> → paste to Claude → apply)
```

具体流程：
1. Wizard 显示候选
2. 用户选 "8) extract with LLM"
3. 自动执行 `knowledge-llm <id> --prompt-only`
4. 打印 prompt.md 路径
5. 提示用户粘贴到 Claude
6. 等待用户输入 LLM 输出路径
7. 自动执行 `knowledge-apply <id> <path>`
8. 显示合并结果摘要

---

## 十、文件清单

### 新增文件

```
scripts/
├── extract_knowledge_llm.py     # V2 LLM 编排器
└── _poc_merge.py                # PoC 合并辅助脚本（可删除）

knowledge/
├── prompts/
│   └── llm_extraction_v2.md     # LLM prompt 模板
└── events_llm_poc/              # PoC 输出
    ├── 1/
    │   ├── baseline.json
    │   ├── prompt.md
    │   ├── llm_expected_schema.json
    │   ├── mock_llm_output.json
    │   └── merged_sample.json
    ├── 2/
    │   └── (同上 5 个文件)
    └── 7/
        └── (同上 5 个文件)

docs/
└── knowledge_extraction_llm_v2_2026-06.md  # 本文档
```

### 修改文件

```
scripts/ri.py
  → 新增 3 个命令: knowledge-llm, knowledge-apply, knowledge-diff
  → 新增辅助函数: _load_candidate_from_jsonl, _run_v1_extraction
  → 新增常量: EXTRACT_LLM_SCRIPT, CANDIDATES_JSONL
```

### 未修改（维持不变）

```
scripts/extract_knowledge.py     # V1 规则引擎 → 保持不变
knowledge/events/                # V1 事件目录 → 不受影响
knowledge/schema/risk_event_v1.json  # Schema → 保持不变
candidates/                      # 候选数据 → 保持不变
```
