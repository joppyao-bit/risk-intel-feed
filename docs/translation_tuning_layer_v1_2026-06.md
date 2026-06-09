# Translation Tuning Layer v1 — 设置报告

> 版本：v1 | 日期：2026-06-05 | 状态：已部署

---

## 目录

1. [Hy-MT2 本机调用现状](#一hy-mt2-本机调用现状)
2. [Glossary 结构](#二glossary-结构)
3. [Public/Internal 样本处理方式](#三publicinternal-样本处理方式)
4. [Prompt 设计](#四prompt-设计)
5. [OpenClaw 集成就绪状态](#五openclaw-集成就绪状态)
6. [当前限制](#六当前限制)
7. [下一步建议](#七下一步建议)

---

## 一、Hy-MT2 本机调用现状

### 1.1 环境信息

| 项目 | 值 |
|------|-----|
| 操作系统 | macOS (Apple Silicon) |
| Python 版本 | 3.9.6 |
| MLX 版本 | 0.29.3 |
| MLX-LM 版本 | 0.29.1 |
| oMLX 服务 | 运行中，http://127.0.0.1:8000/v1 |
| oMLX API Key | 114077 |
| 可用翻译模型 | Hy-MT2-1.8B-4bit |

### 1.2 模型状态

| 模型 | 路径 | 大小 | oMLX 注册 | 状态 |
|------|------|------|-----------|------|
| Hy-MT2-1.8B-4bit | `.omlx/models/Hy-MT2-1.8B-4bit/` | 961 MB | ✅ 已注册 | ✅ 可用 |
| Hy-MT2-7B-oQ4 | `.omlx/models/Hy-MT2-7B-oQ4/` | 空目录 (仅 .cache) | ❌ 未注册 | ❌ 不可用 |

**重要发现：** Hy-MT2-7B-oQ4 的目录只有 `.cache` 子目录，没有 model.safetensors 文件。7B 模型文件从未下载成功。

### 1.3 调用方式

**接口：** OpenAI-compatible completions API

```
POST http://127.0.0.1:8000/v1/completions
Authorization: Bearer 114077
Content-Type: application/json

{
  "model": "Hy-MT2-1.8B-4bit",
  "prompt": "Translate the following English text to Chinese...\n\nEnglish: {source_text}\n\nChinese:",
  "max_tokens": 500,
  "temperature": 0.1,
  "top_p": 0.6,
  "repetition_penalty": 1.05
}
```

**模型类型：** 基础模型（非 instruction-tuned），依赖 prompt 格式引导翻译行为。

**已知特性：**
- 温度 0.1 时翻译结果稳定
- 在中文输出后可能继续生成额外的英文/中文注释（模型本身的"解释"行为）
- 好的 prompt 格式（"English:...Chinese:"）可以大幅提高输出质量

### 1.4 实测翻译质量

| 测试 | 输入 | 输出 | 质量评估 |
|------|------|------|---------|
| MAS Payment Services Act | 英文→中文 | "新加坡货币局（MAS）根据2019年支付服务法制定了新规定，要求所有主要支付机构必须保留至少相当于未偿还支付义务100%的储备资产。" | 良好。术语选择有提升空间（"新加坡货币局"应为"新加坡金融管理局"） |
| OFAC Sanctions | 英文→中文 | "OFAC已指定四家位于伊朗的加密货币交易所，以促进针对美国金融基础设施的非法金融交易。这些指定实体处理了超过23亿美元的虚拟货币交易。" | 良好。数字准确，关键事实保留 |
| RBI Remittance | 英文→中文 | "印度储备银行（RBI）已发布关于自由汇款计划（LRS）的指令..." | 良好。机构名和缩写保留正确 |

---

## 二、Glossary 结构

### 2.1 文件位置

```
translation/glossary/glossary_v1.json
```

### 2.2 Schema

```json
{
  "meta": {
    "version": "1.0",
    "language_pair": "en-zh",
    "domain": "cross-border_payment_compliance"
  },
  "terms": [
    {
      "english": "stablecoin",
      "preferred_cn": "稳定币",
      "keep_english": false,
      "category": "core_asset",
      "notes": "不可译为'稳定币种'或'稳定数字货币'。",
      "forbidden_translations": ["稳定币种", "稳定数字货币", "稳定代币"]
    }
  ]
}
```

### 2.3 覆盖统计

| 类别 | 数量 | 示例 |
|------|------|------|
| core_asset | 1 | stablecoin |
| business_model | 4 | card acquiring, payment aggregator, remittance |
| infrastructure | 1 | payment gateway |
| license_holder | 6 | MSB, MSO, MPI, SPI, money transmitter |
| compliance | 15 | AML/CFT, KYC, CDD, EDD, sanctions, STR, SAR |
| kyb | 2 | beneficial owner, UBO, KYB |
| operations | 3 | settlement, clearing, onboarding |
| regulatory | 3 | licensing, enforcement action, supervisory expectation |
| risk | 2 | money mule, shell company, TBML |
| role | 2 | MLRO, compliance officer |
| **总计** | **45** | |

### 2.4 字段说明

| 字段 | 用途 | 示例值 |
|------|------|--------|
| `english` | 英文术语 | `"money transmitter"` |
| `preferred_cn` | 推荐中文译法 | `"货币转移服务商"` |
| `keep_english` | 是否保留英文缩写 | `true` |
| `abbreviation` | 英文缩写（可选） | `"MT"` |
| `category` | 分类标签 | `"license_holder"` |
| `notes` | 使用说明和注意事项 | `"美国体系用语..."` |
| `forbidden_translations` | 禁止使用的译法列表 | `["货币传输商", "支付公司"]` |

---

## 三、Public/Internal 样本处理方式

### 3.1 Public Articles

**来源：** 公开中文跨境支付/合规媒体报道

**文件：** `translation/samples/public_articles/samples_public_2026-06.md`

**数量：** 12 段

**用途：** 作为 terminology_normalization 和 localized_interpretation 的行业表达风格参考

**覆盖主题：**
- 稳定币监管（香港金管局）
- 跨境支付合规（亚太地区）
- MSB 牌照（美国 FinCEN）
- 外卡收单（Visa/Mastercard）
- 监管执法（MAS 处罚）
- 支付网关 vs 聚合商
- 受益所有人穿透（KYB）
- 制裁合规（OFAC 案例）
- 结算风险
- 交易监控（AI 模型）
- FATF Travel Rule
- 拒付管理（chargeback）

### 3.2 Internal Reference

**处理原则：** 不复制大段原文，仅提取术语、表达风格、句式模板

**文件：** `translation/samples/internal_reference/patterns_only.md`

**内容类型：**
- 句式模板（如"持牌人须..."、"严格遵循《...》"）
- 缩写规范（CG-POL-XX, HK-JG-POL-XX）
- 监管框架对照表（PS Act, AMLO, BSA, FEMA, PSD2）
- 风险等级标签（P0/P1/P2）

**安全措施：**
- ✅ 不包含内部策略内容
- ✅ 不包含客户数据
- ✅ 不包含金额/交易数据
- ✅ 不包含风险评估结果
- ❌ 不得上传外部服务
- ❌ 不得训练外部 AI 模型

### 3.3 Test Cases

**文件：** `translation/samples/test_cases/README.md`

**3 条测试用英文监管文本：**

| # | 来源 | 主题 | 测试重点 |
|---|------|------|---------|
| 1 | OFAC | 伊朗加密货币交易所制裁 | 制裁术语 + 数字准确性 |
| 2 | FinCEN | 受益所有人 BOI 报告规则 | AML/KYB 术语 + 法规定义 |
| 3 | RBI | 自由汇款计划 LRS 指南 | 跨境支付/汇款术语 + 监管指令句式 |

---

## 四、Prompt 设计

### 4.1 三层 Prompt 文件

| 文件 | 定位 | 适用模型 | 变量 |
|------|------|----------|------|
| `prompts/literal_translation.md` | 忠实翻译 | Hy-MT2-1.8B | `{prompt}` |
| `prompts/terminology_normalization.md` | 术语标准化 | Claude/Qwen3.5-9B | `{prompt}`, `{glossary_context}` |
| `prompts/localized_interpretation.md` | 行业解读 | Claude/DeepSeek | `{prompt}` |

### 4.2 Prompt 设计要点

**literal_translation.md：**
- 严格约束：不省略、不添加、不解释
- 保留机构全称、法规名、数字、日期
- 输出纯中文，无注释

**terminology_normalization.md：**
- 接受 literal_translation 的输出
- 按 Glossary 替换术语
- 首次出现加【】标注 + 英文缩写

**localized_interpretation.md：**
- 接受 terminology_normalized 的输出
- 面向国内跨境支付从业者
- 可调整语序，添加【解读】/【国内参照】/【运营提示】前缀
- 禁止淡化监管语气

### 4.3 当前脚本调用链路

```
translate_risk_text.py
  │
  ├── --stage literal
  │     → Hy-MT2-1.8B (oMLX API) → literal_translation
  │
  ├── --stage normalized (implies literal first)
  │     → Hy-MT2 → literal_translation
  │     → rule_based glossary replacement → terminology_normalized
  │
  └── --stage all / interpreted
        → Hy-MT2 → literal
        → glossary → normalized
        → prompt output → interpreted (需 Claude/DeepSeek)
```

---

## 五、OpenClaw 集成就绪状态

### 5.1 已就绪

| 能力 | 状态 | 调用方式 |
|------|------|----------|
| 读取 glossary_v1.json | ✅ | Read 工具 |
| 加载 prompt 模板 | ✅ | Read 工具 |
| 调用 Hy-MT2 本地翻译 | ✅ | POST to oMLX API |
| 查询 Glossary 术语 | ✅ | 直接读取 JSON |
| 生成 literal_translation | ✅ | translate_risk_text.py |
| 生成 terminology_normalized | ✅ | translate_risk_text.py |
| 生成 localized_interpretation | ⚠️ | Prompt only，需 Claude |
| 日文→中文直译 | ⚠️ | Hy-MT2 支持但未测试 |
| 翻译结果写回 DB | ❌ | 待 translations 表 DDL |

### 5.2 集成文档

**文件：** `docs/openclaw_translation_skill_2026-06.md`

覆盖内容：
- Skill 注册方式和 trigger 词
- 三层调用方式和代码示例
- glossary 查询方式
- 翻译结果写回 Editor 的字段映射
- 必须人工审核的场景清单
- 内部文档处理的合规边界

---

## 六、当前限制

### 6.1 模型限制

| 限制 | 说明 | 影响 |
|------|------|------|
| 仅有 Hy-MT2-1.8B | 7B 模型目录为空，1.8B 质量在复杂长句上不如 7B | 复杂监管文本翻译可能有信息损失 |
| 基础模型非 instruct | 不是 chat 模型，需要精确的 prompt 格式 | prompt 格式对结果质量影响大 |
| 重复输出 | Hy-MT2 有时在中文后继续输出英文注释 | 需要后处理去重 |
| 术语控制弱 | 基础模型无法保证 Glossary 一致性 | 需要后处理替换（已实现 rule-based） |
| LLM 解读空缺 | localized_interpretation 需要 Claude 级模型 | v1 仅输出 prompt，无自动执行 |

### 6.2 系统集成限制

| 限制 | 说明 |
|------|------|
| 无 translations 表 | 翻译结果当前仅写入文件，未整合到 Editor DB |
| 无置信度评估 | translation_confidence 尚未实现 |
| 无自动审校流程 | human_review_required 标记未接入工作流 |
| CLI/Editor 双路径 | publish 流程中的翻译集成尚未开始 |
| 日文测试未覆盖 | 虽然 Hy-MT2 支持日→中直译，但未测试实际质量 |

### 6.3 Glossary 限制

- 45 个术语覆盖了核心跨境支付合规领域
- 制裁专项术语（OFAC, SDN, blocking）尚未覆盖
- 加密资产术语（cryptocurrency exchange, virtual asset, DPT）尚未覆盖
- 日本 FSA 专项术语（Funds Settlement Code, Type I/II 等）尚未覆盖

---

## 七、下一步建议

### 7.1 短期 (1-2 周)

| 优先级 | 项目 | 说明 |
|--------|------|------|
| P0 | 下载 Hy-MT2-7B | 从 HuggingFace 下载 7B 模型（~4GB），显著提升翻译质量 |
| P0 | 后处理去重 | 在 translate_risk_text.py 中添加模型输出的后处理逻辑，去除重复和注释 |
| P1 | Glossary 扩展 | 增加制裁术语（OFAC, SDN, blocking）、加密资产术语（VASP, DPT, virtual asset） |
| P1 | translations 表 DDL | 执行之前设计的 translations 表建表语句（见 translation_localization_layer 文档） |

### 7.2 中期 (1-2 月)

| 优先级 | 项目 | 说明 |
|--------|------|------|
| P0 | publish 流程集成 | 在 editor/app.py 和 ri.py 的 publish 流程中调用 translation pipeline |
| P1 | 日文监管文本测试 | 用日本 FSA 的日文发布文章测试 Hy-MT2 日→中直译质量 |
| P1 | Claude API 接入解读 | 为 localized_interpretation 接入 Claude API（仅高优先级内容） |
| P2 | 置信度评估 | 基于术语匹配率和模型 logits 计算 translation_confidence |

### 7.3 长期 (3 月+)

| 优先级 | 项目 | 说明 |
|--------|------|------|
| P1 | 领域微调评估 | 用累积的翻译数据评估是否需要微调 Hy-MT2-7B |
| P2 | 翻译记忆库 | 积累 500+ 条后建立翻译记忆 |
| P2 | Web UI 翻译对照 | 在 Editor 中显示原文/直译/术语标准化对照 |

### 7.4 不建议做的事

- ❌ 在当前阶段上传内部文档训练模型 — 隐私风险 > 收益
- ❌ 使用 Claude API 做常规翻译 — 成本高且数据出境
- ❌ 切换到 NLLB/M2M100 — 中文质量不如 Hy-MT2
- ❌ 从零实现微调 Pipeline — 语料不足，维护成本高

---

## 附录：翻译目录结构

```
translation/
├── README.md
├── glossary/
│   └── glossary_v1.json          # 45 条跨境支付术语
├── prompts/
│   ├── README.md                 # Prompt 使用指南
│   ├── literal_translation.md    # 忠实翻译 prompt
│   ├── terminology_normalization.md  # 术语标准化 prompt
│   └── localized_interpretation.md   # 行业解读 prompt
├── samples/
│   ├── public_articles/
│   │   └── samples_public_2026-06.md  # 12 段公开行业样本
│   ├── internal_reference/
│   │   └── patterns_only.md          # 术语/句式模板（无原文）
│   └── test_cases/
│       └── README.md                 # 3 条英文测试用例
├── outputs/
│   └── sample_translation_2026-06.md  # 验证输出
└── ../../scripts/
    └── translate_risk_text.py         # 翻译管线脚本
```

## 附录：验证结果

| 测试 | 命令 | 结果 |
|------|------|------|
| dry-run | `--dry-run` | ✅ 正确显示 glossary 数量和 oMLX 状态 |
| literal (stdin) | `echo "..." \| translate_risk_text.py --stage literal` | ✅ Hy-MT2 输出正确中文 |
| literal (file) | `--file test.txt --stage literal` | ✅ 同上，文件模式 |
| full pipeline | `--file test.txt --stage all` | ✅ 三层输出完整 |
| normalized | `--file test.txt --stage normalized` | ✅ 含 literal + glossary 替换 |
| OFAC sanctions | "OFAC has designated..." | ✅ literal 正确；normalized 无匹配（术语未覆盖） |
| RBI remittance | "RBI has issued..." | ✅ literal 正确；normalized 匹配 remittance + AML |
| 输出到文件 | `--output file.md` | ✅ 正确写入 |
| JSON 格式 | `--format json` | ✅ 输出结构化 JSON |
