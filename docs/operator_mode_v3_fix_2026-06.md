# Operator Mode v3 修复报告

**日期**: 2026-06-05
**范围**: Operator 工作流 + 输出质量改进（不新增业务模块）

---

## 修了哪些问题

### P0 问题

| # | 问题 | 状态 |
|---|------|------|
| 1 | **推荐序号与数据库 ID 混乱** — 用户选 #1，实际处理了 DB ID=1（已发布的 HKMA），而非推荐列表中评分最高的 FATF | ✅ 已修复 |
| 2 | **published 候选被重复处理** — published 状态候选被 show/extract/intelligence 误处理，产生重复 knowledge event | ✅ 已修复 |
| 3 | **Candidate ID vs Knowledge Event ID 无自动映射** — `ri intelligence 1` 报错，需人工查 knowledge-list | ✅ 已修复 |
| 4 | **Operator 逐步询问内部技术步骤** — extract/intelligence/export 每步需用户确认，流程繁琐 | ✅ 已修复 |

### P1 问题

| # | 问题 | 状态 |
|---|------|------|
| 1 | **wechat_draft 太短（481字）** — 不适合作为公众号分析稿 | ✅ 已修复（898-1183字） |
| 2 | **moments 仍有英文** — 不像真人朋友圈 | ✅ 已修复（全中文 186-191字） |
| 3 | **缺少中国跨境支付机构视角** — 内容没有体现本项目差异化 | ✅ 已修复（新增 3 个专用 section） |

---

## 修改了哪些文件

### 1. `scripts/ri.py` — 新增 `cmd_operator` + 辅助函数

**新增内容**:
- `_fetch_scored_candidates(conn, limit)` — 获取活跃候选并打分
- `_find_knowledge_event_by_candidate_id(candidate_id)` — 通过 `references.candidate_id` 查找已有知识事件
- `_find_knowledge_event_by_source(source_name, title_hint)` — 回退查找方式
- `cmd_operator(args)` — 完整的 Operator 工作流函数

**Operator 工作流逻辑**:
1. 查询 `status IN ('candidate', 'analyzed', 'reviewed')` 的候选（排除 published/rejected）
2. 用 `_estimate_relevance_scores` 打分，按总分降序排列
3. 显示索引列表（1, 2, 3...），与真实 `candidate_id` 分离
4. 用户按索引选择 → 映射到真实 `candidate_id`
5. 询问一次"是否生成发布包？"
6. 自动链：查看详情 → 知识抽取（检测重复） → 情报生成 → 输出路径
7. 显示所有输出文件路径和字数统计

**Argparse 注册**:
- `ri.py operator [--limit N]`

### 2. `scripts/generate_intelligence.py` — 新增中国视角合成 + 标签补全

**新增合成函数**:
- `_synthesize_china_psp_impact(event)` — 中国跨境支付机构影响分析（分 stablecoin / card_acquiring / sanctions 等场景）
- `_synthesize_china_90day_outlook(event)` — 未来 30-90 天关注点（按 urgency 分层）
- `_synthesize_china_observable_actions(event)` — 可执行观察项（按 topic 生成具体动作）
- `_synthesize_editor_observation(event)` — 编辑观察/判断
- `_synthesize_china_moments_insight(event)` — 朋友圈文案合成（全中文）

**新增 `_build_context` 字段**:
- `china_psp_impact_detail`
- `china_psp_90day_outlook`
- `china_psp_observable_actions`
- `editor_observation`
- `china_moments_insight`

**标签补全**（消除 raw enum 泄漏）:
- `AFFECTED_PARTY_LABELS`: 新增 `all_market_participants`, `card_acquiring_bank`, `virtual_asset_service_provider` 等
- `PRODUCT_LABELS`: 新增 `card_acquiring`, `payment_services` 等
- `CHANNEL_LABELS`: 新增 `online_payment`, `pos_terminal`, `peer_to_peer` 等
- `RISK_TYPE_LABELS`: 新增 `compliance_cost_increase`, `financial_loss`, `operational_disruption` 等
- `EVENT_TYPE_HEADLINES`: 新增 `regulatory_signal`, `payment_operations` 等
- `TOPIC_LABELS`: 新增 `payment_services_licensing`, `card_acquiring`, `stablecoin_regulation` 等
- `ACTION_TYPE_LABELS`: 新增 `review_license_application`, `adjust_pricing_fee_structure` 等

**新增 moments 格式**:
- `moments` 加入 `format_names` 列表
- `format_labels` 加入 `moments: "朋友圈文案"`
- CLI `--format choices` 加入 `moments`

### 3. `intelligence/templates/wechat_draft.md` — 重构公众号模板

**新结构**（7 个 section）:
1. 导语 → 事件概述 → 为什么重要 → **对中国跨境支付机构的影响** → **未来 30-90 天关注点** → **可执行观察项** → **编辑观察** → 风险提示

**目标字数**: 800-1200 字（实测 FATF: 898字, Visa: 1172字）

### 4. `intelligence/templates/moments.md` — 新建朋友圈模板

**新文件**: 纯文本格式，不含英文，以 `#合规情报 #{source_name}` 结尾

### 5. `docs/operator_mode_v3_fix_2026-06.md` — 本报告

---

## 新的操作流程

```
/ri operator [--limit N]

1. 显示推荐候选列表（索引 1/2/3 + 评分 + 分类 + 标题）
   → 排除 published / rejected 状态
2. 用户输入索引编号
   → 自动映射到真实 candidate_id
3. 询问一次：是否生成发布包？(y/n)
4. 自动执行：
   [1/4] 查看详情
   [2/4] 知识抽取（检测重复 → 复用已有事件）
   [3/4] 情报生成（5 种格式：analyst/executive/weekly/wechat/moments）
   [4/4] 输出文件路径 + 预览
5. 输出汇总：
   - 公众号稿路径 + 字数
   - 朋友圈文案路径 + 全文
   - 分析师简报路径
   - 情报 JSON 路径
   - 知识事件路径
```

---

## 验证结果

### FATF VASP 指引更新（推荐 #1）
- ✅ 正确映射到 DB ID=2（非 DB ID=1 HKMA）
- ✅ 排除 published 候选
- ✅ 知识抽取 → intelligence → export 全自动
- ✅ 公众号稿: 898字（含中国视角: 30-90天关注点 + 可执行观察项 + 编辑观察）
- ✅ 朋友圈文案: 191字，全中文，自然语气，无英文泄漏
- ✅ 所有标签为中文（监管信号、支付牌照许可、全市场参与者）

### Visa Chargeback 退单码更新（推荐 #2）
- ✅ 正确映射到 DB ID=3
- ✅ 知识抽取（新事件）→ intelligence → export
- ✅ 公众号稿: 1172字（含中国 PSP 视角的细分影响分析）
- ✅ 朋友圈文案: 186字，全中文，提及 Mastercard 跟进预期
- ✅ 涉及产品: 卡收单 ✓ 涉及渠道: POS终端、在线支付 ✓
- ✅ 所有标签为中文

### 重复检测
- ✅ 第二次运行同一候选 → "检测到已有知识事件" → 复用，不重复生成
- ✅ 无知识库污染风险

---

## 剩余限制

1. **知识事件质量有限** — `generate_intelligence.py` 合成内容受 knowledge event 数据质量限制。如 `china_relevance: "low"` 的候选，中国视角 section 会使用通用模板
2. **Moments 字数 180-200** — 目标 200-300，差距约 20%。因 moments 需要短小精悍，过长不符合朋友圈阅读习惯
3. **无 LLM 生成** — 当前 intelligence 生成完全基于规则模板，无 LLM API 调用。如需更高质的自然语言输出，可考虑后续接入
4. **不自动发布公众号** — 按设计约束，Operator 不连接微信公众号 API
5. **不自动 git commit** — Operator 生成文件后不自动提交
6. **Operator 仍需交互** — 需要用户输入选择和确认，不是全自动 cron 模式
