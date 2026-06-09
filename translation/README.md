# Translation Tuning Layer v1

用于 Risk Intel Editor 的英中翻译调教层，面向跨境支付监管内容。

## 目录结构

```
translation/
├── glossary/              # 术语表
│   └── glossary_v1.json   # 45 条跨境支付监管术语
├── prompts/               # 三层翻译 prompt
│   ├── literal_translation.md
│   ├── terminology_normalization.md
│   └── localized_interpretation.md
├── samples/               # 样本语料
│   ├── public_articles/   # 公开行业文章片段（12段）
│   ├── internal_reference/ # 内部术语/句式（仅模式，无原文）
│   └── test_cases/        # 3条英文测试用例
└── outputs/               # 翻译输出
```

## 三层翻译

1. **literal_translation** — 忠实翻译，Hy-MT2 本地模型
2. **terminology_normalized** — 术语标准化，rule-based + glossary
3. **localized_interpretation** — 行业解读，需 Claude/DeepSeek

## 调用方式

```bash
# 管道输入
echo "MAS has issued..." | python3 scripts/translate_risk_text.py --stage all

# 文件输入
python3 scripts/translate_risk_text.py --file input.txt --stage normalized

# 试运行
python3 scripts/translate_risk_text.py --dry-run
```

## 本地模型

Hy-MT2-1.8B-4bit 通过 oMLX API 调用 (http://127.0.0.1:8000/v1)，零成本，可离线。

## 文档

- `docs/translation_localization_layer_2026-06.md` — 完整设计调研
- `docs/translation_tuning_layer_v1_2026-06.md` — v1 部署报告
- `docs/openclaw_translation_skill_2026-06.md` — OpenClaw 集成设计
