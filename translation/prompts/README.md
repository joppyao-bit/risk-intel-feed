# Translation Prompts — Usage Guide

## Overview

Three hierarchical translation prompts designed for Translation & Localization Layer v1.
Suitable for:
- OpenClaw Skill invocation
- CLI batch translation (`scripts/translate_risk_text.py`)
- Direct oMLX API calls (Hy-MT2-1.8B, Qwen3.5-9B, etc.)

## Prompt Chain

```
Source Text (English)
        │
        ▼
[literal_translation.md]
   → literal_translation (忠实翻译)
        │
        ▼
[terminology_normalization.md] + glossary
   → terminology_normalized (术语标准化)
        │
        ▼
[localized_interpretation.md]
   → localized_interpretation (行业解读)
```

## File Format

Each prompt is a Markdown file with:
- Role definition
- Strict rules
- Output format specification
- `{prompt}` placeholder for input text
- `{glossary_context}` placeholder (terminology_normalization only)

## Variables

| Variable | Used In | Description |
|----------|---------|-------------|
| `{prompt}` | All three | The input translated text to process |
| `{glossary_context}` | terminology_normalization | Glossary JSON rendered as key-value pairs |

## Invocation via LLM

### Using oMLX completions API (Hy-MT2)
```
POST http://127.0.0.1:8000/v1/completions
{
  "model": "Hy-MT2-1.8B-4bit",
  "prompt": "Translate the following English text to Chinese...\n\nEnglish: {source_text}\n\nChinese:",
  "max_tokens": 500,
  "temperature": 0.1
}
```

### Using OpenClaw
Load the prompt file content via Read tool, then substitute `{prompt}` with input text before sending to model.

## Model Recommendation

| Prompt Step | Recommended Model | Rationale |
|-------------|-------------------|-----------|
| literal_translation | Hy-MT2-1.8B-4bit | Fast, zero-cost, good EN→ZH quality |
| terminology_normalization | Qwen3.5-9B-4bit or Claude | Rule-following ability needed for glossary substitution |
| localized_interpretation | Claude or DeepSeek | Requires reasoning and cross-jurisdiction knowledge |
