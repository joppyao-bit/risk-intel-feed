# Risk Intel Phase 0 Validation

## Purpose

This directory tracks content performance during Phase 0 Validation. Every published article is recorded here with engagement metrics. The data answers: "What content actually matters to practitioners? What builds trust? What spreads?"

## Structure

```
validation/
├── README.md            ← This file
├── logs/                ← Individual validation entries (JSON)
│   └── 2026-06-05-001.json
├── metrics.json         ← Aggregated metrics cache (auto-generated)
└── reports/             ← Monthly reports (auto-generated)
    └── 2026-06.md
```

## Data Model

Each `logs/YYYY-MM-DD-NNN.json` file contains:

```json
{
  "entry_id": "2026-06-05-001",
  "article_title": "OFAC制裁4家伊朗加密货币交易所",
  "published_at": "2026-06-05",
  "recorded_at": "2026-06-05T14:30:00",
  "category": "监管信号",
  "source": "candidate",
  "source_id": 42,
  "metrics": {
    "views": 0,
    "likes": 0,
    "reposts": 0,
    "comments": 0,
    "new_contacts": 0,
    "private_messages": 0,
    "group_shares": 0,
    "consultation_requests": 0
  },
  "subjective_score": null,
  "notes": ""
}
```

## Categories

| # | Category | Description |
|---|----------|-------------|
| 1 | 监管信号 | 监管政策发布/更新 |
| 2 | 执法观察 | 执法案例/处罚 |
| 3 | 支付运营 | 支付业务实操 |
| 4 | 市场机会 | 行业趋势/机会 |
| 5 | 稳定币 | 稳定币/USDT相关 |
| 6 | KYB/AML | 合规运营实务 |

## CLI Usage

```bash
# Record a validation entry (interactive)
python3 scripts/ri.py validate

# Record via stdin (batch)
echo '{"article_title":"..."}' | python3 scripts/ri.py validate --batch

# Show current metrics
python3 scripts/ri.py metrics
python3 scripts/ri.py metrics --category 监管信号
python3 scripts/ri.py metrics --json

# Generate monthly report
python3 scripts/ri.py report
python3 scripts/ri.py report --month 2026-06
```

## Go/No-Go Criteria (Day 30)

- **Continue**: 3+ articles with views>100 AND reposts>5 AND private_messages>0
- **Pivot**: decent views but low engagement → change topic mix
- **Stop**: <10 articles in 30 days OR zero articles with any reposts
