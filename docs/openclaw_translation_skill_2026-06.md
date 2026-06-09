# OpenClaw Translation Skill — 集成设计文档

> 版本：v1 | 日期：2026-06-05 | 关联：Translation Tuning Layer v1

---

## 一、概述

本文档说明 OpenClaw 如何调用 Translation Tuning Layer v1 的三段式翻译流程，
如何读取 Glossary，以及如何将翻译结果写回 Editor 数据流。

### 设计原则

1. **本地优先**：优先使用本地 Hy-MT2 模型（零成本、隐私保护）
2. **分层调用**：按需求选择翻译深度（直译/术语标准化/行业解读）
3. **人工把关**：公众号级和涉及监管处罚的内容必须人工审核
4. **不上传内部文档**：OpenClaw 仅在本地调用模型，不发送内部数据到外部 API

---

## 二、Skill 调用方式

### 2.1 注册为 OpenClaw Skill

在 OpenClaw 中注册 Translation Skill，使其在需要翻译监管/合规内容时自动触发。

**建议注册方式：**

```yaml
# openclaw.json 中注册 skill
{
  "skill": "translation-risk-intel",
  "description": "跨境支付监管文本翻译：英/日/印地→中，三层翻译（直译/术语标准化/行业解读）",
  "triggers": [
    "翻译", "translate", "localize", "英译中", "监管翻译", "合规翻译",
    "术语标准化", "行业解读"
  ],
  "commands": [
    {
      "name": "translate",
      "description": "翻译英文/日文监管文本",
      "args": {
        "text": "待翻译文本",
        "stage": "all|literal|normalized|interpreted",
        "source_lang": "en|ja|hi"
      }
    },
    {
      "name": "glossary-lookup",
      "description": "查询 Glossary 中的术语译法",
      "args": {
        "term": "英文术语"
      }
    }
  ]
}
```

### 2.2 调用流程

当用户在 OpenClaw 中发出翻译请求时：

```
User: "翻译这段 OFAC 制裁新闻"
        │
        ▼
OpenClaw 匹配 → translation-risk-intel skill
        │
        ▼
Step 1: Read glossary_v1.json → 获取术语表
Step 2: Read 对应 stage 的 prompt 模板
Step 3: 调用本地模型 (oMLX API, http://127.0.0.1:8000/v1)
        │ 或输出 prompt 供用户手动粘贴
        ▼
Step 4: 结构化输出三层翻译结果
Step 5: 可选：将结果写入 candidate / outputs
```

---

## 三、具体操作步骤

### 3.1 翻译单条文本

```bash
# OpenClaw 调用 translate_risk_text.py
python3 scripts/translate_risk_text.py --file input.txt --stage all

# 或管道输入
cat article.txt | python3 scripts/translate_risk_text.py -s all
```

### 3.2 查询 Glossary 术语

OpenClaw 通过 Read 工具读取 glossary_v1.json 的对应条目：

```json
// glossary_v1.json 中的条目
{
  "english": "money transmitter",
  "preferred_cn": "货币转移服务商",
  "keep_english": true,
  "notes": "美国 FinCEN 体系用语。不可泛化为'支付公司'。",
  "forbidden_translations": ["货币传输商", "资金转移商", "支付公司"]
}
```

OpenClaw 可以自然语言回答 Glossary 查询：

```
User: "money transmitter 怎么翻译？"
Agent: "术语：money transmitter
推荐译法：货币转移服务商(MT)
说明：美国 FinCEN 体系用语，首次出现标注英文缩写 MT
禁止译法：货币传输商 / 资金转移商 / 支付公司"
```

### 3.3 翻译结果写回 Editor

翻译完成后的结构化结果可以写回 candidate 的 translation 字段：

```python
# 模拟写入 translations 表的操作（通过 translate_risk_text.py --format json）
{
  "source_text": "OFAC has sanctioned...",
  "stages": {
    "literal": {
      "result": "美国财政部外国资产控制办公室(OFAC)已制裁..."
    },
    "normalized": {
      "result": "美国财政部外国资产控制办公室(OFAC)已对...实施【制裁】..."
    },
    "interpreted": {
      "result": "OFAC 将...列入制裁名单..."
    }
  }
}
```

OpenClaw 将此 JSON 输出整合到：
- `agent.json` 的 `summary` / `why_it_matters` 字段（使用 terminology_normalized）
- `wechat.md` 的事件段落（使用 terminology_normalized）
- `wechat.md` 的影响/观察段落（使用 localized_interpretation）

### 3.4 读取 Prompt 模板

OpenClaw 通过 Read 工具加载 prompt 文件：

```python
# 读取 prompt 模板
prompt_content = Read("translation/prompts/literal_translation.md")

# 替换 {prompt} 占位符
prompt = prompt_content.replace("{prompt}", source_text)

# 发送到模型
result = call_omlx(prompt)
```

---

## 四、必须人工审核的场景

以下场景的翻译输出必须标记为 `human_review_required`，不可自动发布：

| 场景 | 触发条件 | 原因 |
|------|----------|------|
| 监管执法行动 | category = 'enforcement' 或 'sanctions'，涉及罚款 | 事实错误可能导致重大合规风险 |
| 金额 >= $1M | 原文包含货币金额 >= 100 万 | 数字翻译错误不可逆 |
| 非英文源语言 | source_lang = 'ja', 'hi', 'ar' | 中转翻译精度有限 |
| 翻译置信度 < 0.7 | 术语匹配率低于 70% | 可能存在未覆盖的术语 |
| 首次翻译新监管辖区 | 如新增 UAE、Saudi Arabia 相关文本 | 缺乏术语覆盖验证 |

### 人工审核流程

```
翻译产出 → 标记 human_review_required
         → OpenClaw 在回复中显示 "⚠️ 需要人工审核：原因：..."
         → 用户确认或修改后 → 写入 outputs/
         → 如果用户不确认 → 仅保留在 translations 表，不发布
```

---

## 五、内部合规文档处理规范

### 5.1 允许的操作（使用本地只读提取）

- 从内部文档中提取 **单个术语** 及其中文翻译
- 从内部文档中提取 **句式模板**（如"持牌人须..."）
- 从内部文档中提取 **缩写/编号规范**（如 CG-POL-XX）

### 5.2 禁止的操作

- ❌ 上传内部文档全文到 OpenClaw 上下文
- ❌ 将内部文档内容写入 glossary 以外的文件
- ❌ 使用 Claude API 处理内部合规文档翻译
- ❌ 将内部文档写入外部模型（Claude/DeepSeek/GPT）
- ❌ 在 OpenClaw 会话外保留内部文档翻译结果

### 5.3 安全执行原则

```
内部文档 → Glossary 提取（仅术语和句式） → glossary_v1.json
         → 不上传、不复制、不转发
         → 本地 Hy-MT2 模型处理（无网络调用）
         → 翻译结果仅保留术语标准化部分
```

---

## 六、当前能力清单

| 能力 | 状态 | 说明 |
|------|------|------|
| 读取 glossary_v1.json | ✅ Read 工具 | 45 个术语，含禁止译法和注释 |
| 加载 prompt 模板 | ✅ Read 工具 | 3 个独立 prompt 文件 |
| 调用本地 Hy-MT2 模型 | ✅ oMLX API | http://127.0.0.1:8000/v1, Hy-MT2-1.8B-4bit |
| literal_translation | ✅ 已验证 | Hy-MT2 英→中质量可用 |
| terminology_normalization | ✅ 规则引擎 | translate_risk_text.py stage_normalized |
| localized_interpretation | ⚠️ Prompt only | 需要 Claude/DeepSeek 级 LLM |
| 日文→中文直译 | ⚠️ Hy-MT2 支持 | 未测试 |
| 印地语→中文 | ⚠️ Hy-MT2 支持 | 未测试 |
| 翻译结果写回 DB | ❌ 待开发 | 需要 translations 表 DDL |

---

## 七、OpenClaw 调用示例

### 示例 1: 基本翻译

```
User: translate this: "OFAC has designated four Iran-based cryptocurrency exchanges
for facilitating illicit financial transactions."

Agent: [调用 translate_risk_text.py --stage all]

【直译】
OFAC 已指定四家伊朗加密货币交易所，因其协助非法金融交易...

【术语标准化】
美国海外资产控制办公室(OFAC)已将四家位于伊朗的【加密货币】交易所列入【制裁】名单，
因其协助【非法金融交易】...

【行业解读】
OFAC 将四家伊朗加密货币交易所列入制裁名单，指控其为非法金融活动提供通道。
对于从事跨境支付的机构，需要排查是否与这些交易所有间接资金往来，
并及时更新制裁筛查名单。
```

### 示例 2: Glossary 查询

```
User: 查 glossary，什么是 MSB？

Agent: MSB = Money Services Business
中文译法：货币服务企业
说明：美国 FinCEN 注册类别。缩写 MSB 在英文行业文中极常用，
      中文行文建议首次全称后保留 MSB。
禁止译法：货币服务商 / 金融服务企业
```

### 示例 3: 仅术语标准化

```
User: 对下面这段做术语标准化，不要直译和解读：
"MAS requires all MPI to maintain reserve assets..."

Agent: [调用 translate_risk_text.py --stage normalized]

新加坡金融管理局(MAS)要求所有【主要支付机构】(MPI)保持【储备资产】...
```
