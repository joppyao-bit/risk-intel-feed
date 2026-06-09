# Translation & Localization Layer v1 — 设计与调研报告

> 版本：v1 | 日期：2026-06-05 | 状态：设计调研（不涉及代码修改）

---

## 目录

1. [现状审查：数据流中的翻译插入点](#一现状审查数据流中的翻译插入点)
2. [Translation Layer v1 输出设计](#二translation-layer-v1-输出设计)
3. [翻译方案调研](#三翻译方案调研)
4. [Glossary v1 — 跨境支付监管词汇表](#四glossary-v1--跨境支付监管词汇表)
5. [质量标准与审校规则](#五质量标准与审校规则)
6. [数据字段设计](#六数据字段设计)
7. [推荐路线图](#七推荐路线图)
8. [附录：比较矩阵](#八附录比较矩阵)

---

## 一、现状审查：数据流中的翻译插入点

### 1.1 当前语言分布

| 环节 | 内容 | 当前语言 | 说明 |
|------|------|----------|------|
| 采集入口 (JSONL) | title, raw_summary, relevance_reason, entities | **英文** | OFAC/FATF/MAS/RBI/FCA 等原文 |
| candidates 表 | title, raw_text, relevance_reason, entities | **英文** | 源语言保留，不做翻译 |
| analyses 表 | ai_summary, ai_items_json | **英文** | 规则引擎生成的英文摘要 |
| reviews 表 | edited_title, edited_body, edited_items_json | **英文** | 人工编辑仍保留英文 |
| posts/{slug}.json | title, body, items[].summary | **英文** | 发布内容为英文 |
| agent.json | title, summary, why_it_matters, business_impact | **英文** | Agent 检索全英文 |
| wechat.md | 事件段落 | **英文** | 模板中嵌入英文 raw_text |
| wechat.md | 影响/观察段落 | **中文** | 模板内置的固定中文句式 |
| moments.txt | 核心消息 | **英文** | 首句截取 |
| moments.txt | 签名字段 | **中文** | 模板固定 "来自...风险情报" |

### 1.2 关键发现

1. **核心英文内容有三处来源**：`candidates.raw_text`（原始采集）、`reviews.edited_body`（人工编辑）、`analyses.ai_summary`（摘要）。三者内容高度重叠，但分散在不同表中。
2. **wechat.md 是最需要翻译的产出**：它面向国内跨境支付从业者，当前英文事件段落 + 中文模板的混搭体验割裂。
3. **agent.json 目前全英文**：若用于 Agent 内部 QA，英文更可靠；但若需要中文 Agent 检索，需要添加中文字段。
4. **翻译最自然的插入位置是 publish 流程**：在 `_generate_agent_json()` / `_generate_wechat_md()` / `_generate_moments_txt()` 生成之前，对原文做一次翻译。

### 1.3 插入点决策

```
采集 (JSONL) ──→ candidates ──→ analyses ──→ reviews ──→ publish ──→ output
   │                │              │            │             │
   └── 不入库      └── 不入库     └── 不入库   └── 不入库    ←── 插入点 ★
   原文保留         原文保留        原文保留      原文保留       publish 时按需翻译
```

**决策理由：**
- 不在采集/入库阶段翻译：保持数据源的原始性，避免信息失真
- 不在分析/评审阶段翻译：rule-based 分析和人工编辑都在英文上进行更可靠
- **仅在 publish 阶段翻译**：按渠道需求翻译，agent.json 可保留英文 + 添加中文；wechat.md 全文翻译为中文；moments.txt 翻译核心句

### 1.4 CLI 与 Web Editor 双路径

- `editor/app.py publish()`：Flask 路由，发布时触发翻译
- `scripts/ri.py cmd_publish()`：CLI 发布，复制了 generate 函数
- **翻译模块需抽离为共享组件**，两个路径统一调用

---

## 二、Translation Layer v1 输出设计

### 2.1 三层输出结构

每条原文产出三层翻译结果：

#### 第一层：literal_translation（忠实翻译）

```
输入：MAS has issued a new direction under the Payment Services Act 2019,
requiring all Major Payment Institutions to maintain reserve assets
at no less than 100% of outstanding payment obligations.

输出：新加坡金融管理局根据《2019年支付服务法》发布了一项新指令，
要求所有主要支付机构持有的储备资产不低于其未偿付支付义务的100%。
```

**规则：**
- 保留所有事实数字（日期、百分比、金额）
- 保留机构全称（MAS → 新加坡金融管理局，首次出现时全称，后续可用缩写）
- 保留法规名称（《Payment Services Act 2019》→ 《2019年支付服务法》）
- 保留英文专有术语（Major Payment Institution 首次出现标注英文原文）
- 不添加解读、不省略细节、不调整语序

#### 第二层：terminology_normalized（术语标准化）

```
输出：新加坡金融管理局(MAS)根据《2019年支付服务法》(PS Act 2019)发布新指令，
要求所有【主要支付机构】(MPI)持有的【储备资产】不低于其未偿付【支付义务】的100%。
```

**规则：**
- 术语按 Glossary v1 固定译法替换
- 首次出现的术语标注英文缩写（如有）
- 重要术语以【】标注，便于读者识别
- 中文行业惯用表达替代字面直译
- 保留监管原文的严谨性，不做口语化

#### 第三层：localized_interpretation（行业化解读）

```
输出：金管局(MAS)依据《支付服务法》对主要支付机构(MPI)提出新的备付金要求：
用户资金必须100%覆盖，不能挪用。这延续了新加坡对支付机构资金隔离的一贯严监管态度，
与香港、欧洲的监管趋势一致。对于持牌MPI的运营方，需要关注合规资金托管方案的成本影响。
```

**规则：**
- 面向国内跨境支付从业者的行业表达
- 可调整叙述顺序，先说结论再说细节
- 可添加"这意味着…""与…一致""值得关注的是…"等解读句式
- 可做跨监管辖区对比（如"类似香港金管局的XXX要求"）
- 不改变事实，不引入未在原文中出现的信息
- 必须标注「解读」与「原文」的边界

### 2.2 分层适用场景

| 输出渠道 | 适用层级 | 理由 |
|----------|----------|------|
| agent.json | literal_translation + terminology_normalized | Agent 检索需要忠实事实，术语标准化可提升匹配精度 |
| wechat.md 事件段落 | terminology_normalized | 面向从业者，需要专业表达 |
| wechat.md 影响/观察 | localized_interpretation | 面向国内读者，需要行业化解读 |
| moments.txt | localized_interpretation (压缩) | 300字限制，需要最浓缩的行业表达 |
| Web UI 候选详情 | literal_translation | 人工评审前不需要解读，需要原文对照 |
| 术语对齐训练 | terminology_normalized | 用于 Glossary 扩展和模型微调 |

---

## 三、翻译方案调研

### 3.1 方案总览

| 方案 | 类型 | 参数规模 | 中英质量 | 本地部署 | 延迟 | 成本 | 特色 |
|------|------|----------|----------|----------|------|------|------|
| **Hy-MT2-1.8B** | 专用翻译 | 1.8B (440MB量化) | ★★★★☆ | ✅ 手机/PC均可 | ~50ms/句 | 0 | 极轻量，离线可用 |
| **Hy-MT2-7B** | 专用翻译 | 7B | ★★★★★ | ✅ 单卡GPU | ~30ms/句 | 0 | 平衡质量效率 |
| **Hy-MT2-30B-A3B** | 专用翻译 | 30B(3B active) | ★★★★★ | ✅ 单卡GPU | ~60ms/句 | 0 | MoE 极致质量 |
| **Hunyuan-MT-Chimera-7B** | 专用翻译(集成) | 7B | ★★★★★ | ✅ 单卡GPU | ~200ms/句 | 0 | 集成优化，WMT25 30项第一 |
| **NLLB-200 (1.3B/3.3B)** | 专用翻译 | 1.3B/3.3B | ★★★☆☆ | ✅ 可部署 | ~50ms/句 | 0 | 200种语言，中文非最优 |
| **M2M100 (1.2B)** | 专用翻译 | 1.2B | ★★★☆☆ | ✅ 可部署 | ~40ms/句 | 0 | 100种语言，较老 |
| **SMaLL-100** | 专用翻译 | 384M | ★★☆☆☆ | ✅ 极轻量 | ~20ms/句 | 0 | 极小模型，质量有限 |
| **Qwen-2.5-72B** | 通用 LLM | 72B | ★★★★☆ | ❌ 需多卡 | 0.5-2s/句 | API | 中英方向最强通用模型之一 |
| **DeepSeek-V4** | 通用 LLM | 推理模型 | ★★★★☆ | ❌ 需多卡 | 1-3s/句 | API | 英→中语义保真度高 |
| **Claude/GPT-4o** | 通用 LLM | 闭源 | ★★★★★ | ❌ | 1-3s/句 | API按量 | 质量最高，可控性最强 |
| **glossary + LLM 审校** | 混合流程 | 取决于底层 | 可控★★★★★ | 可选 | 增加审校步骤 | 中 | 术语一致性好 |

### 3.2 腾讯混元 Hy-MT 系列（推荐重点评估）

#### Hy-MT2 (2026.05 发布) — 首选方案

| 特性 | 说明 |
|------|------|
| 发布者 | 腾讯混元团队 |
| 开源性 | 完全开源 (Apache 2.0，>1亿MAU需额外授权) |
| 语言 | 33种语言双向互译，含英/日/印地语 |
| 模型规格 | 1.8B / 7B / 30B-A3B (MoE) |
| 部署要求 | 1.8B 量化后 **440MB**，手机/CPU 均可运行 |
| 质量标杆 | FLORES-200: 1.8B 达 Gemini 3.1 Pro 的 88.1%；30B-A3B 在真实场景(金融/政治/教育)超过 Gemini 3.1 Pro |
| 速度 | 1.8B 量化后 1.5× 快于前代 |
| 关键优势 | **专业领域翻译**（金融/法律/技术文档）质量突出 |

**对跨境支付场景的适用性：**
- 技术报告明确测试了 **finance** 场景的翻译质量
- Hy-MT2-7B 即满足本项目的质量需求，部署成本极低
- 1.8B 量化版可用于笔记本电脑本地运行，无需 GPU

#### Hunyuan-MT-Chimera-7B (2025.09 发布) — 备选方案

| 特性 | 说明 |
|------|------|
| 定位 | "慢思考"集成翻译，适合质量优先场景 |
| 质量 | WMT25 通用翻译 30/31 语言对第一 |
| 对比 GPT-4.1 | 中英方向超越 GPT-4.1 |
| 对比 Google Translate | 提升 15-65% |
| 限制 | 比 Hy-MT2 重，速度慢（集成模型需多次推理） |
| 适用场景 | 需要最高质量的 **发布级翻译** 时使用 |

**适用建议：** Chimera 适合对质量要求最高的场景（如公众号最终文章），不适合批量实时翻译。

### 3.3 NLLB / M2M100 / SMaLL-100

| 模型 | 语言数 | 优点 | 缺点 | 本项目适用性 |
|------|--------|------|------|-------------|
| NLLB-200 (1.3B) | 200 | 覆盖广，日语/印地语支持好 | 中文质量一般；模型较老(2022) | 可做后备（日文/印地文→英文中转） |
| M2M100 (1.2B) | 100 | 成熟稳定 | 中文质量不如 Hy-MT，不推荐作为主方案 | 不推荐 |
| SMaLL-100 (384M) | 100 | 极小，速度快 | 质量有限，不适合监管文本 | 不推荐 |

**结论：** 由于本项目核心语言对是中英、日英、印英，NLLB 可做日/印→英的中间桥接，但不适合直接产生中文输出。不建议作为主方案。

### 3.4 通用 LLM 翻译方案

| 方案 | 中英质量 | 术语可控性 | 成本(每千token) | 延迟 | 隐私 |
|------|----------|-----------|----------------|------|------|
| Claude 4 | ★★★★★ | 高（system prompt + glossary） | ~$15/1M in/out | 1-3s | 数据离境 |
| GPT-4o | ★★★★★ | 高（glossary injection） | ~$10/1M in/out | 1-3s | 数据离境 |
| DeepSeek-V4 | ★★★★☆ | 中 | ~$1/1M tokens | 0.5-2s | 数据离境 |
| Qwen (API) | ★★★★☆ | 中（支持术语注入） | ~¥4/1M tokens | 0.5-2s | 国内合规 |

**关键发现（北二外 2025.06 评测）：**
- Qwen 在中译英方面比 DeepSeek 略优（BLEU 38.27 vs 36.22）
- DeepSeek 在英译中方面语义保真度更高（BERTScore 0.8826）
- 两者均接近 ChatGPT-o1 水平

**核心问题：**
1. 通用 LLM 在 **领域术语一致性** 上不如专用翻译模型 + glossary 的组合
2. API 调用意味着每次翻译 **数据离开本地**，监管内容涉及敏感信息
3. 长期运营成本：按每日 10 条候选 × 每条 2000 tokens × $10/M = $0.2/天，年化约 $73
4. Claude/GPT-4o 虽然质量最高，但涉及跨境支付监管数据的离境合规问题

### 3.5 混合流程：glossary + LLM 审校

这是 **推荐架构**，结合专用翻译模型的效率和通用 LLM 的灵活性：

```
输入原文
     │
     ▼
┌─────────────────────────────┐
│  Step 1: 专用翻译模型         │  ← Hy-MT2-7B (本地) 或 Hy-MT2-1.8B (轻量)
│  (literal_translation)       │
└─────────┬───────────────────┘
          │
          ▼
┌─────────────────────────────┐
│  Step 2: Glossary 标准化     │  ← 规则引擎 + 词汇表替换
│  (terminology_normalized)    │
└─────────┬───────────────────┘
          │
          ▼
┌─────────────────────────────┐
│  Step 3: LLM 审校 (可选)     │  ← 仅用于高优先级或公众号级内容
│  (localized_interpretation)  │
└─────────┬───────────────────┘
          │
          ▼
     ┌─────────┐
     │ 三个输出  │
     │ 写入 DB  │
     └─────────┘
```

**合理性分析：**
- Step 1 (专用模型)：在 1-2 秒内完成忠实翻译，质量高、成本0、可离线
- Step 2 (Glossary)：规则替换确保术语一致性，可审计、可维护
- Step 3 (LLM 审校)：仅在需要行业解读时调用，减少 LLM API 用量 80% 以上

### 3.6 本地部署可行性

| 模型 | 最小硬件 | 量化大小 | 部署方式 | 本项目可行性 |
|------|----------|----------|----------|-------------|
| Hy-MT2-1.8B-1.25bit | CPU / 手机 | **440MB** | llama.cpp / MLX | ✅ 最优（无 GPU 可用） |
| Hy-MT2-7B | 单 GPU (8GB VRAM) | ~4GB (4bit) | vLLM / llama.cpp | ✅ 若有 GPU |
| Hy-MT2-30B-A3B | 单 GPU (24GB VRAM) | ~15GB (4bit) | vLLM | ⚠️ 需要中端 GPU |
| Hunyuan-MT-Chimera-7B | 单 GPU (16GB VRAM) | ~7GB (fp8) | vLLM | ✅ 质量最高备选 |
| NLLB-200-3.3B | CPU (内存4GB+) | ~6.6GB (fp16) | transformers | ✅ 但质量有限 |

**当前环境评估：**
- 项目运行在 macOS（Apple Silicon），可通过 **MLX** 或 **llama.cpp** 本地部署
- Hy-MT2-1.8B-1.25bit-GGUF (440MB) 可以在当前机器上 **CPU 推理**
- Hy-MT2-7B-4bit MLX (~4GB) 也可以在 Apple Silicon 上运行
- 无需 GPU，**零额外硬件成本**

---

## 四、Glossary v1 — 跨境支付监管词汇表

### 4.1 强制译法（Must-Use）

以下术语在本系统中必须使用固定中文译法，不可意译、不可省略英文原文：

| 英文术语 | 中文译法 | 英文缩写 | 类别 | 备注 |
|----------|----------|---------|------|------|
| stablecoin | 稳定币 | — | 核心资产 | 不可译为"稳定币种"或"稳定数字货币" |
| reserve asset | 储备资产 | — | 监管指标 | 不可译为"储备金"（reserve fund 才是"储备金"） |
| payment obligation | 支付义务 | — | 监管指标 | |
| money transmitter | 货币转移服务商 | MT | 持牌主体 | 不可泛化为"支付公司" |
| money services business | 货币服务企业 | MSB | 持牌主体 | 加拿大/美国体系，不可写为"货币服务商" |
| money service operator | 货币服务经营者 | MSO | 持牌主体 | 香港体系 |
| major payment institution | 主要支付机构 | MPI | 持牌主体 | 新加坡体系 |
| standard payment institution | 标准支付机构 | SPI | 持牌主体 | 新加坡体系 |
| payment aggregator | 支付聚合商 | PA | 业务模式 | |
| payment gateway | 支付网关 | PG | 业务模式 | |
| cross-border payment | 跨境支付 | — | 业务领域 | |
| card acquiring | 银行卡收单 | — | 业务模式 | 不可写为"卡获取" |
| chargeback | 拒付 | — | 运营术语 | 不可写为"退单"或"回扣" |
| settlement | 结算 | — | 运营术语 | 区别于 liquidation (清算) |
| clearing | 清算 | — | 运营术语 | 区别于 settlement (结算) |

### 4.2 固定译法（Recommended）

以下术语有明确中文对应，但在上下文中可适当灵活（如释义后可使用缩写）：

| 英文术语 | 中文译法 | 缩写 | 说明 |
|----------|----------|------|------|
| anti-money laundering | 反洗钱 | AML | 首次出现时全称 |
| combating the financing of terrorism | 反恐融资 | CFT | 通常与 AML 连用 |
| know your business | 了解你的业务 | KYB | 企业端尽调 |
| know your customer | 了解你的客户 | KYC | 个人端尽调 |
| sanctions | 制裁 | — | 不可写为"处罚"或"禁令" |
| beneficial owner | 受益所有人 | BO | 不可写为"实际控制人"（legal concept 不同） |
| licensing | 持牌 / 牌照申请 | — | 视上下文："牌照"（名词）、"申请牌照"（动词） |
| enforcement action | 执法行动 / 处罚决定 | — | 根据 severity 选择：> $1M 用"处罚决定" |
| supervisory expectation | 监管预期 | — | MAS 常用语 |
| compliance program | 合规制度 | — | 不可写为"合规计划"（"计划"暗示临时性） |
| remittance | 汇款 | — | 区别于 transfer (转账) |
| virtual asset | 虚拟资产 | VA | |
| digital payment token | 数字支付代币 | DPT | 新加坡体系 |
| e-money | 电子货币 | — | 不可写为"电子钱" |

### 4.3 机构/法规强制译法

| 英文 | 中文 | 缩写策略 |
|------|------|----------|
| Monetary Authority of Singapore | 新加坡金融管理局 | 首次全称 → 后文"金管局"或"MAS" |
| Hong Kong Monetary Authority | 香港金融管理局 | 首次全称 → 后文"香港金管局"或"HKMA" |
| Financial Crimes Enforcement Network (FinCEN) | 美国金融犯罪执法网络 | 首次全称 → 后文 FinCEN |
| Office of Foreign Assets Control (OFAC) | 美国海外资产控制办公室 | 首次全称 → 后文 OFAC |
| European Banking Authority (EBA) | 欧洲银行管理局 | 首次全称 → 后文 EBA |
| Reserve Bank of India (RBI) | 印度储备银行 | 首次全称 → 后文 RBI |
| Financial Services Agency (FSA) | 日本金融厅 | 首次全称 → 后文"日本金融厅"或 FSA |
| Payment Services Act 2019 (Singapore) | 《2019年支付服务法》 | 首次全称 → 后文 PS Act |
| Payment and Settlement Systems Act (India) | 《支付与结算系统法》 | 首次全称 → 后文 PSS Act |
| Funds Settlement Code (Japan) | 《资金决算法》 | 首次全称 → 后文"资金决算法" |

### 4.4 输入语言策略

| 源语言 | 处理策略 | 翻译路径 | 质量要求 |
|--------|----------|----------|----------|
| **英文** | 主力翻译方向 | EN → ZH | 最高要求：Glossary 全面覆盖 + 三层输出 |
| **日文** | 通过英文中转 | JP → EN (NLLB/Hy-MT2) → ZH (Hy-MT2) | 中等：确认日文监管术语在 EN 中转不损失 |
| **印度语/印地语** | 通过英文中转 | HI → EN → ZH | 中等：双次翻译可能导致精度损失 |
| **其他语言** | 源码中嵌入英文段落 | 原文段落 (如 MIX) + EN → ZH | 低：仅翻译可识别部分 |

**日文/印地语处理要点：**
- 日本 FSA 发布的内容通常有英日双语版本，优先处理英文版本
- RBI 发布的内容有英印双语版本，优先处理英文版本
- 仅当无英文版本时，才走 JP→EN 或 HI→EN 中转
- Hy-MT2 支持日⇄中直译（不需要中转），日→中质量比日→英→中更好

---

## 五、质量标准与审校规则

### 5.1 术语保留原则

**必须保留英文原文的场景：**
1. **机构缩写**：MAS, HKMA, OFAC, FinCEN, FSA, RBI — 中文全称后括号标注英文缩写
2. **法规章节号**：PS Act Section 23(1)(a) — 不翻译为"第二十三条第一款第一项"
3. **金额单位**：USD 10 million — 不翻译为"1000万美元"（原文有 USD 照搬）
4. **专有系统名**：FAST (新加坡快付), FPS (香港转数快), UPI (印度统一支付接口)
5. **人名/地名**：监管机构官员姓名，办案名称

**必须翻译为中文的场景：**
1. 通用行业术语（见 Glossary v1 强制/固定译法）
2. 监管定性描述（"the Authority considers this practice to be..."→ "监管局认为该做法…"）
3. 合规要求的动作描述（"shall maintain records for at least 5 years" → "至少保存记录5年"）
4. 处罚/执法描述（"imposed a civil money penalty of..." → "处以民事罚款…"）

### 5.2 过度意译红线

以下情况视为翻译事故，需要人工审校介入：

| 红线规则 | 错误示例 | 正确示例 |
|----------|----------|----------|
| **术语不可泛化** | "money transmitter" → "支付公司" | "货币转移服务商(MT)" |
| **监管结论不可弱化** | "enforcement action" → "监管关注" | "执法行动" |
| **金额不可四舍五入** | "$1,234,567" → "约123万美元" | "1,234,567美元" |
| **时间不可模糊** | "within 30 business days" → "一个月内" | "30个营业日内" |
| **管辖范围不可扩大** | "under Singapore law" → "按法律规定" | "根据新加坡法律" |
| **被动语态不可删除主语** | "it was determined that..." → 省略 | 需明确"监管局认定…" |

### 5.3 多语言监管文本处理策略

| 语言 | 策略 | 工具 | 风险 |
|------|------|------|------|
| 英文 | 主力，Glossary + Hy-MT2 | Hy-MT2-7B | 低 |
| 日文 | 优先找英文版；无英文版时 Hy-MT2 日→中 | Hy-MT2 (支持日→中) | 中：日文监管术语特有 |
| 印地语 | 优先找英文版；无英文版时 Hy-MT2 印→中 | Hy-MT2 (支持印地→中) | 中：RBI 用词风格独特 |
| 阿拉伯语 | 最低优先级，LLM 翻译 | Claude/DeepSeek API | 高：需人工审校 |

### 5.4 监管原文、忠实翻译、行业解读的区分

在文档中用 **标识符** 明确标注：

```
【原文】MAS has issued a new direction under the Payment Services Act 2019...
【直译】新加坡金融管理局根据《2019年支付服务法》发布了一项新指令...
【术语标准化】金管局(MAS)依据《支付服务法》对【主要支付机构】(MPI)提出新的备付金要求...
【行业解读】这意味着持牌 MPI 需要重新评估其资金托管安排，并关注合规成本上升。
```

在 wechat.md 中，影响/观察段落可以完全以「行业解读」形式呈现，
但不允许将「忠实翻译」伪装为「行业解读」。

### 5.5 不需要翻译的场景

1. **代码/URL**：`https://www.mas.gov.sg/regulation/payments`
2. **标签**：`stablecoin`, `aml`, `sanctions` — 系统分类标签保持英文
3. **JSON 字段名**：`title`, `summary`, `risk_level`
4. **人名和专业术语在括号中**："...requires all Major Payment Institutions (MPI) to..."

---

## 六、数据字段设计

### 6.1 新增 DB 表：`translations`

```sql
CREATE TABLE translations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type     TEXT    NOT NULL,  -- 'candidate' | 'analysis' | 'review'
    source_id       INTEGER NOT NULL,  -- FK to candidates.id / analyses.id / reviews.id
    field_name      TEXT    NOT NULL,  -- 'raw_text' | 'edited_body' | 'ai_summary'

    -- 元数据
    original_language      TEXT    NOT NULL DEFAULT 'en',  -- 'en'|'ja'|'hi'|'ar'|'other'
    original_excerpt       TEXT    NOT NULL,               -- 原始文本前2000字
    source_quote           TEXT    DEFAULT '',             -- 原文引用（精确到段/句）

    -- 三层输出
    literal_translation    TEXT    NOT NULL,               -- 忠实翻译
    terminology_normalized TEXT    DEFAULT '',             -- 术语标准化
    localized_takeaway_cn  TEXT    DEFAULT '',             -- 行业解读

    -- 术语审计
    terminology_notes      TEXT    DEFAULT '[]',           -- JSON: [{term: "MPI", matched: true, translation: "主要支付机构"}]

    -- 质量指标
    translation_confidence REAL    DEFAULT 0.0,            -- 0.0-1.0 置信度
    human_translation_review_required BOOLEAN DEFAULT 0,   -- 是否需要人工审校
    human_reviewed          BOOLEAN DEFAULT 0,             -- 是否已完成人工审校
    human_reviewer          TEXT    DEFAULT '',             -- 审校人
    human_review_notes      TEXT    DEFAULT '',             -- 审校备注

    -- 系统
    engine                 TEXT    DEFAULT 'hy-mt2-7b',     -- 翻译引擎标识
    glossary_version       TEXT    DEFAULT 'v1',           -- Glossary 版本
    created_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at             TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(source_type, source_id, field_name)
);
```

### 6.2 字段说明

| 字段 | 用途 | 何时填充 |
|------|------|---------|
| `original_language` | 记录源语言，决定翻译管线 | 翻译触发时自动检测或手动指定 |
| `original_excerpt` | 保留翻译前的原文快照（最大2000字符） | 翻译开始前 |
| `source_quote` | 保留关键段落的原文引用，用于 wechat.md 引用框 | 翻译时由 Glossary 匹配器提取 |
| `literal_translation` | 忠实翻译，逐句对齐 | Step 1 (Hy-MT2) |
| `terminology_normalized` | 术语标准化版本 | Step 2 (Glossary + 规则引擎) |
| `localized_takeaway_cn` | 行业解读版本 | Step 3 (可选，LLM 或人工) |
| `terminology_notes` | 术语匹配审计记录 | Step 2 生成 |
| `translation_confidence` | 置信度分数（基于术语匹配率、长度比、unknown tokens） | Step 2 计算 |
| `human_translation_review_required` | 是否标记为需人工审校 | 自动判断（见 6.3） |
| `engine` | 翻译引擎标识，后期模型升级时用于回溯 | 翻译完成时 |

### 6.3 人工审校触发规则

以下任一条件触发 `human_translation_review_required = 1`：

1. **置信度 < 0.7**：术语匹配率低于 70%
2. **非英文源语言**：日语/印地语/阿拉伯语自动标记
3. **监管执法类内容**：category = 'enforcement' 或 'sanctions'
4. **金额涉及 >= $1M**：数值可能影响业务判断
5. **LLM 评估为高风险**：（v2 功能）entailment 检查发现重大偏差

### 6.4 Glossary v1 数据格式

```yaml
# config/glossary_v1.yaml
version: "v1"
language_pair: "en-zh"

terms:
  - en: "stablecoin"
    zh: "稳定币"
    category: "core_asset"
    retention: "must_use"
    alternatives: []  # 不允许用替代译法
    notes: "不可译为'稳定币种'或'稳定数字货币'"

  - en: "money transmitter"
    zh: "货币转移服务商"
    abbreviation: "MT"
    category: "license_holder"
    retention: "must_use"
    alternatives: ["资金传输服务商"]
    notes: "美国体系用语。首次出现时括号标注英文缩写MT"

  - en: "major payment institution"
    zh: "主要支付机构"
    abbreviation: "MPI"
    category: "license_holder"
    retention: "must_use"
    jurisdiction: "SG"
    alternatives: []
    notes: "新加坡体系，与 SPI 对应"
```

---

## 七、推荐路线图

### 7.1 v1 (2026.06-07) — Glossary + 轻量翻译

**目标：** 快速落地，无需 GPU，零成本

```
实施内容：
├── Glossary v1.0 YAML 文件（约 40 个术语）
├── Glossary 匹配/替换规则引擎（Python 脚本）
├── translations 表 DDL + migration
├── 翻译模块（独立于 app.py / ri.py）
│   ├── Hy-MT2-1.8B (MLX/llama.cpp 本地推理)
│   ├── literal_translation 生成
│   └── → 经 Glossary 引擎 → terminology_normalized
└── publish 流程集成（app.py + ri.py 双路径调用）
```

**限制：**
- 不做 localized_interpretation（LLM 解读暂时搁置）
- wechat.md 改用 terminology_normalized 替换英文段落
- 日文/印地语内容标记为 `human_review_required`，暂不做自动翻译
- confidence < 0.7 的内容仅输出 literal_translation，不做发布

**部署方式：**
```
pip install llama-cpp-python  # 或使用 MLX
wget https://huggingface.co/tencent/Hy-MT2-1.8B-1.25Bit-GGUF/...
# 模型 440MB，当前 MacBook 可运行
```

### 7.2 v2 (2026.08-09) — 本地翻译模型增强

**目标：** 提升翻译质量，扩展语言覆盖

```
实施内容：
├── 升级到 Hy-MT2-7B (4bit MLX)
├── 日文→中文直译管线（Hy-MT2 原生支持）
├── 印地语→英文→中文管线
├── glossary 扩展到 80+ 术语
├── translation_confidence 自动计算
├── 首次发布稿人工审校流程
└── Web UI 显示翻译对照
```

**升级理由：**
- 7B 模型的中英质量比 1.8B 有明显提升
- Apple Silicon (M1+) 可运行 7B 4bit MLX 版本
- 日→中直译避免中转损失

### 7.3 v3 (2026.10-12) — LLM 审校 + 行业解读

**目标：** 全自动化管线，可选的行业解读

```
实施内容：
├── localized_interpretation 生成（可选 LLM）
│   ├── 高优先级候选：Claude API（质量优先）
│   ├── 普通候选：DeepSeek API（成本优先）
│   └── 最小成本方案：Hy-MT2 + Glossary 组合
├── 公众号文章自动生成（术语标准化版）
├── translation_QA 模块（entailment 检查）
├── Glossary 定期更新流程
└── 人工审校工作流集成到 Web Editor
```

### 7.4 决策矩阵

| 场景 | v1 方案 | v2 方案 | v3 方案 |
|------|---------|---------|---------|
| wechat.md 事件段落 | terminology_normalized (Glossary) | terminology_normalized | terminology_normalized |
| wechat.md 影响/观察 | 模板中文（维持现状） | 模板中文 | localized_interpretation (LLM) |
| moments.txt | 暂不翻译（维持英文） | terminology_normalized | localized_takeaway_cn |
| agent.json | literal_translation | 三字段全量 | 三字段全量 |
| 日文源 | 标记人工审校 | Hy-MT2 日→中 | Hy-MT2 + LLM 审校 |
| 印地语源 | 标记人工审校 | EN 中转 | Hy-MT2 + LLM 审校 |
| 公众号候选筛选 | 人工判断 | 翻译置信度辅助 | 全自动筛选 |
| Human review workflow | WeChat 手动复制 | Web UI 翻译对照 | Web UI 集成审校 |

### 7.5 暂缓决定

| 项目 | 暂缓原因 | 预计评估时间 |
|------|----------|-------------|
| 公众号自动生成中文稿 | v1 先确保术语准确性，v3 再考虑全自动 | v3 阶段 |
| Claude API 翻译主线 | 数据离境 + 持续成本，v1 先用本地模型验证效果 | 持续观望 |
| 多语言 NER 识别 | 核心词汇统一管理比 NER 更可控 | v2.5 |
| 翻译记忆库 (TM) | 当前语料不足，需积累 500+ 条后再建 TM | v3 |

---

## 八、附录：比较矩阵

### 8.1 翻译方案综合评分

| 维度 | Hy-MT2-1.8B | Hy-MT2-7B | Chimera-7B | Claude | DeepSeek | Qwen API | NLLB-3.3B |
|------|:-----------:|:---------:|:----------:|:-----:|:--------:|:--------:|:---------:|
| 中英质量 | 7 | **9** | 9 | **10** | 8 | 8 | 5 |
| 术语一致性 | 8 | 8 | 8 | **9** (with glossary) | 7 | 7 | 4 |
| 日语支持 | **9** | **9** | **9** | 9 | 8 | 8 | 6 |
| 印地语支持 | **8** | **8** | 8 | 7 | 7 | 6 | 7 |
| 本地部署 | **10** | 8 | 6 | 0 | 0 | 0 | 9 |
| 推理速度 | **10** | 8 | 5 | 4 | 6 | 6 | 8 |
| 零成本 | **10** | **10** | **10** | 0 | 3 | 4 | **10** |
| 隐私安全 | **10** | **10** | **10** | 2 | 5 | 4 | **10** |
| 长期维护性 | 8 | **9** | 7 | 5 | 6 | 6 | 3 |
| **总分** | **80** | **79** | **72** | 46 | 50 | 49 | 62 |

### 8.2 Glossary 覆盖预期

| 阶段 | 术语数量 | 覆盖内容 |
|------|----------|----------|
| v1.0 (初始) | ~40 | 核心持牌主体、资产类别、业务模式 |
| v1.5 (扩展) | ~60 | 新增执法用语、监管指标、报告类术语 |
| v2.0 (完整) | ~80+ | 覆盖 AML/CFT、制裁、支付系统、加密资产 |
| v2.5 (行业) | ~120+ | 扩展至日本 FSA 特定术语、印度 RBI 指南术语 |

### 8.3 相关工作项（不纳入本项目范围）

1. **Hy-MT2 微调**：用跨境支付监管语料微调 Hy-MT2-1.8B，提升领域翻译质量。当前语料不足（<100 条），建议 v3 再评估。
2. **翻译记忆共享平台**：多人协作的 TM 管理。当前单人使用，DB 级别的 translation 表足够。
3. **API 翻译缓存**：如果后续使用 Claude/DeepSeek API，需要 LRU 缓存避免重复翻译。
4. **双语对照阅读 UI**：Web Editor 中左右对照显示原文+翻译。v2 阶段可以考虑。

---

> **文档维护：** 本设计文档随项目迭代更新。Glossary v1 落地前，所有术语译法建议在本章中对齐确认。
