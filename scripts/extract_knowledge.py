#!/usr/bin/env python3
"""
extract_knowledge.py — Knowledge Extraction Layer v1

Extracts structured risk_event_v1 knowledge from:
  - Candidate articles (from Editor DB)
  - Raw text / markdown files (stdin or --file)
  - Translation output (reuses translate_risk_text.py pipeline)

Pipeline:
  Input text → classify event_type → load extraction prompt
  → apply rules → output risk_event_v1 JSON

Usage:
  python3 scripts/extract_knowledge.py --file article.txt
  python3 scripts/extract_knowledge.py --candidate 2
  python3 scripts/extract_knowledge.py --file article.txt --output knowledge/events/event.json
  python3 scripts/extract_knowledge.py --file article.txt --dry-run
  python3 scripts/extract_knowledge.py --file article.txt --prompt-only > prompt.txt

Dependencies:
  - Python 3.9+
  - optional: sqlite3 (for --candidate mode)
  - optional: oMLX API (for translation during extraction)

No model fine-tuning required. Uses rule-based classification + prompt templates.
"""

import argparse
import json
import os
import re
import sys
import textwrap
import uuid
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"
SCHEMA_PATH = KNOWLEDGE_DIR / "schema" / "risk_event_v1.json"
PROMPT_DIR = KNOWLEDGE_DIR / "prompts"
EVENTS_DIR = KNOWLEDGE_DIR / "events"
DB_PATH = PROJECT_ROOT / "editor" / "editor.db"

TRANSLATION_SCRIPT = PROJECT_ROOT / "scripts" / "translate_risk_text.py"

# ---------------------------------------------------------------------------
# Schema Loading
# ---------------------------------------------------------------------------


def load_schema():
    """Load risk_event_v1 schema, return field definitions."""
    if not SCHEMA_PATH.exists():
        print(f"WARNING: Schema not found at {SCHEMA_PATH}", file=sys.stderr)
        return {}
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Event Type Classification (Rule-based)
# ---------------------------------------------------------------------------


EVENT_TYPE_RULES = [
    {
        "event_type": "enforcement_action",
        "keywords": [
            "sanction", "ofac", "designated", "blocked", "penalty", "fine",
            "enforcement action", "civil money penalty", "alleged violation",
            "制裁", "处罚", "罚款", "执法行动", "列入黑名单",
        ],
    },
    {
        "event_type": "regulatory_signal",
        "keywords": [
            "amendment", "regulation", "consultation", "guidance", "directive",
            "licensing", "licence", "rule", "notice", "proposal",
            "监管", "指引", "咨询文件", "牌照", "许可", "修订",
        ],
    },
    {
        "event_type": "payment_operations",
        "keywords": [
            "chargeback", "reason code", "interchange", "visa", "mastercard",
            "acquiring", "acquirer", "settlement", "clearing",
            "拒付", "调单", "清算", "收单", "费",
        ],
    },
    {
        "event_type": "market_structure",
        "keywords": [
            "acquisition", "partnership", "merger", "launch", "expansion",
            "market entry", "platform", "integration",
            "收购", "合作", "合并", "上线", "推出", "进入市场",
        ],
    },
    {
        "event_type": "stablecoin_settlement",
        "keywords": [
            "stablecoin", "crypto", "virtual asset", "virtual currency",
            "cbdc", "digital currency", "digital payment token",
            "稳定币", "加密货币", "虚拟资产", "数字货币", "央行数字货币",
        ],
    },
]


def classify_event_type(text):
    """Classify text into event_type using keyword matching. Returns (type, score, matched_keywords)."""
    text_lower = text.lower()
    best_type = "regulatory_signal"  # default
    best_score = 0
    best_keywords = []

    for rule in EVENT_TYPE_RULES:
        score = 0
        matched = []
        for kw in rule["keywords"]:
            count = text_lower.count(kw.lower())
            if count > 0:
                score += count * 2
                matched.append(kw)
        # Bonus for early mention
        for kw in rule["keywords"]:
            idx = text_lower.find(kw.lower())
            if 0 <= idx < 200:
                score += 3

        if score > best_score:
            best_score = score
            best_type = rule["event_type"]
            best_keywords = matched

    # Normalize score to 0.5-1.0 range
    confidence = min(1.0, max(0.5, best_score / 20.0))
    return best_type, confidence, best_keywords


# ---------------------------------------------------------------------------
# Source Classification
# ---------------------------------------------------------------------------

SOURCE_CLASSIFICATION = {
    "ofac": {"name": "OFAC", "source_type": "regulatory_website", "jurisdiction": "US"},
    "fincen": {"name": "FinCEN", "source_type": "regulatory_website", "jurisdiction": "US"},
    "fatf": {"name": "FATF", "source_type": "regulatory_website", "jurisdiction": "global"},
    "hkma": {"name": "HKMA", "source_type": "regulatory_website", "jurisdiction": "HK"},
    "mas": {"name": "MAS", "source_type": "regulatory_website", "jurisdiction": "SG"},  # matched with \b boundary
    "rbi": {"name": "RBI", "source_type": "regulatory_website", "jurisdiction": "IN"},
    "monetary authority of singapore": {"name": "MAS", "source_type": "regulatory_website", "jurisdiction": "SG"},
    "reserve bank of india": {"name": "RBI", "source_type": "regulatory_website", "jurisdiction": "IN"},
    "hong kong monetary authority": {"name": "HKMA", "source_type": "regulatory_website", "jurisdiction": "HK"},
    "financial crimes enforcement network": {"name": "FinCEN", "source_type": "regulatory_website", "jurisdiction": "US"},
    "office of foreign assets control": {"name": "OFAC", "source_type": "regulatory_website", "jurisdiction": "US"},
    "foreign assets control": {"name": "OFAC", "source_type": "regulatory_website", "jurisdiction": "US"},
    "fsa": {"name": "FSA", "source_type": "regulatory_website", "jurisdiction": "JP"},
    "fca": {"name": "FCA", "source_type": "regulatory_website", "jurisdiction": "UK"},
    "eba": {"name": "EBA", "source_type": "regulatory_website", "jurisdiction": "EU"},
    "visa": {"name": "Visa", "source_type": "card_network", "jurisdiction": "global"},
    "mastercard": {"name": "Mastercard", "source_type": "card_network", "jurisdiction": "global"},
    "unionpay": {"name": "UnionPay", "source_type": "card_network", "jurisdiction": "global"},
    "pboc": {"name": "PBOC", "source_type": "regulatory_website", "jurisdiction": "CN"},
    "nydfs": {"name": "NYDFS", "source_type": "regulatory_website", "jurisdiction": "US"},
    "european banking authority": {"name": "EBA", "source_type": "regulatory_website", "jurisdiction": "EU"},
}


def classify_source(text):
    """Identify the source institution from text. Uses word-boundary matching. Returns (name, source_type, jurisdiction) or defaults."""
    text_lower = text.lower()
    # Sort by length descending to match multi-word phrases first
    sorted_keys = sorted(SOURCE_CLASSIFICATION.keys(), key=len, reverse=True)
    for keyword in sorted_keys:
        info = SOURCE_CLASSIFICATION[keyword]
        # Use word boundary for short keywords (3-4 chars), direct text for long phrases
        if len(keyword) <= 4:
            # Word-boundary match for short keywords (OFAC, MAS, RBI, Visa, etc.)
            pattern = r'\b' + re.escape(keyword) + r'\b'
            if re.search(pattern, text, re.IGNORECASE):
                return info["name"], info["source_type"], info["jurisdiction"]
        else:
            if keyword in text_lower:
                return info["name"], info["source_type"], info["jurisdiction"]
    return "Other", "news_aggregator", "global"


def extract_urgency(event_type, confidence):
    """Heuristic urgency assignment based on event_type and confidence."""
    if event_type == "enforcement_action" and confidence > 0.8:
        return "immediate"
    elif event_type == "regulatory_signal":
        return "short_term"
    elif event_type == "payment_operations":
        return "short_term"
    elif event_type == "market_structure":
        return "medium_term"
    elif event_type == "stablecoin_settlement":
        return "medium_term"
    return "informational"


def extract_china_relevance(text):
    """Heuristic China relevance detection."""
    keywords_direct = ["chinese", "china", "hong kong", "macau", "taiwan", "shenzhen",
                       "beijing", "shanghai", "pboc", "跨境", "中国", "香港", "人民币",
                       "cn", "cny"]
    keywords_indirect = ["cross-border", "remittance", "correspondent", "yuan",
                         "跨境支付", "汇款"]

    text_lower = text.lower()
    for kw in keywords_direct:
        if kw in text_lower:
            return "direct"
    for kw in keywords_indirect:
        if kw in text_lower:
            return "indirect"
    return "low"


# ---------------------------------------------------------------------------
# Knowledge Extraction
# ---------------------------------------------------------------------------


def generate_event_id():
    """Generate unique event ID: RIE-YYYYMMDD-NNNN."""
    today = datetime.now().strftime("%Y%m%d")
    rand_part = str(uuid.uuid4().int)[:4].zfill(4)
    return f"RIE-{today}-{rand_part}"


def extract_knowledge(source_text, source_info=None):
    """
    Primary extraction function.
    Takes raw text (English or Chinese) and source_info dict.
    Returns risk_event_v1 JSON dict.
    """
    text = source_text.strip() if source_text else ""
    source_info = source_info or {}

    # 1. Classify event type
    event_type, confidence, matched_keywords = classify_event_type(text)

    # 2. Classify source
    source_name = source_info.get("source_name", "")
    source_url = source_info.get("source_url", "")
    if not source_name:
        source_name, source_type, jurisdiction_code = classify_source(text)
    else:
        source_type = source_info.get("source_type", "news_aggregator")
        jurisdiction_code = source_info.get("jurisdiction", "global")

    # 3. Detect jurisdiction
    primary_jurisdiction = source_info.get("jurisdiction", jurisdiction_code)

    # 4. Build entities
    entities = [
        {"name": source_name, "type": _map_source_type(source_type), "role": "publisher"}
    ]

    # 5. Extract urgency
    urgency = extract_urgency(event_type, confidence)

    # 6. Extract China relevance
    china_relevance = extract_china_relevance(text)

    # 7. Determine affected parties
    affected = _classify_affected_parties(event_type, source_name)

    # 8. Risk types
    risk_types = _classify_risk_types(event_type)

    # 9. Action
    action_required = event_type in ("enforcement_action", "regulatory_signal", "payment_operations")

    # 10. Build event
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    today_str = datetime.now().strftime("%Y-%m-%d")

    event = {
        "meta": {
            "event_id": generate_event_id(),
            "title_cn": "",
            "title_en": source_info.get("title", text[:100]),
            "published_at": source_info.get("published_at", today_str),
            "collected_at": source_info.get("collected_at", today_str),
            "extracted_at": now_iso,
            "confidence": round(confidence, 2),
            "source_candidate_id": source_info.get("candidate_id"),
        },
        "source": {
            "name": source_name,
            "source_type": source_type,
            "source_url": source_url,
            "reference_number": source_info.get("reference_number", ""),
        },
        "jurisdiction": {
            "primary": primary_jurisdiction.upper(),
            "secondary": source_info.get("secondary_regions", []),
            "extraterritorial": source_name in ("OFAC", "FinCEN", "FATF"),
        },
        "classification": {
            "event_type": event_type,
            "topic": _map_topic(event_type, text),
            "subcategory": source_info.get("subcategory", ""),
            "urgency": urgency,
            "confidence": "confirmed" if confidence > 0.8 else "draft",
        },
        "entities": entities,
        "affected_parties": affected,
        "impact": {
            "risk_type": risk_types,
            "business_impact": "",
            "compliance_impact": "",
            "china_relevance": china_relevance,
            "china_relevance_detail": "",
        },
        "action": {
            "action_required": action_required,
            "action_type": _classify_actions(event_type, source_name),
            "action_owner": _classify_action_owner(event_type),
            "effective_date": source_info.get("effective_date", ""),
            "deadline": source_info.get("deadline", ""),
        },
        "references": {
            "candidate_id": source_info.get("candidate_id"),
            "agent_json_path": source_info.get("agent_json_path", ""),
            "related_event_ids": source_info.get("related_event_ids", []),
            "editorial_score": source_info.get("editorial_score"),
            "glossary_terms_matched": matched_keywords,
        },
    }

    return event


def _map_source_type(source_type_str):
    """Map source_type string to entity type."""
    mapping = {
        "regulatory_website": "regulator",
        "card_network": "card_network",
        "news_aggregator": "industry_body",
        "press_release": "regulator",
        "consultation_paper": "regulator",
        "official_gazette": "regulator",
        "industry_report": "consultancy",
    }
    return mapping.get(source_type_str, "other")


def _map_topic(event_type, text):
    """Map event_type to default topic. For rule-based, returns generic topic."""
    mapping = {
        "enforcement_action": "sanctions",
        "regulatory_signal": "payment_services_licensing",
        "payment_operations": "card_acquiring",
        "market_structure": "market_entry",
        "stablecoin_settlement": "stablecoin_regulation",
        "kyb_aml_practice": "aml_cft",
    }
    return mapping.get(event_type, "other")


def _classify_affected_parties(event_type, source_name):
    """Classify affected parties based on event type and source."""
    base = {
        "directly_affected": [],
        "products": [],
        "channels": [],
    }

    if source_name in ("OFAC", "FinCEN"):
        base["directly_affected"] = ["money_services_business", "bank", "payment_service_provider"]
        base["products"] = ["cross_border_remittance", "virtual_asset"]
        base["channels"] = ["bank_transfer", "crypto_exchange_platform"]
    elif source_name in ("Visa", "Mastercard"):
        base["directly_affected"] = ["card_acquiring_bank", "merchant", "payment_service_provider"]
        base["products"] = ["card_acquiring"]
        base["channels"] = ["pos_terminal", "online_payment"]
    elif source_name in ("MAS", "HKMA", "RBI"):
        base["directly_affected"] = ["payment_service_provider", "bank"]
        base["products"] = ["cross_border_remittance", "e_money"]
        base["channels"] = ["bank_transfer", "mobile_wallet"]
    elif event_type == "stablecoin_settlement":
        base["directly_affected"] = ["stablecoin_issuer", "crypto_exchange", "payment_service_provider"]
        base["products"] = ["stablecoin", "virtual_asset"]
        base["channels"] = ["crypto_exchange_platform", "mobile_wallet"]
    else:
        base["directly_affected"] = ["all_market_participants"]
        base["products"] = ["cross_border_remittance"]
        base["channels"] = ["online_payment"]

    return base


def _classify_risk_types(event_type):
    """Map event_type to default risk types."""
    mapping = {
        "enforcement_action": ["regulatory_penalty", "licensing_restriction"],
        "regulatory_signal": ["compliance_cost_increase", "licensing_restriction"],
        "payment_operations": ["financial_loss", "operational_disruption"],
        "market_structure": ["market_access_restriction"],
        "stablecoin_settlement": ["compliance_cost_increase", "legal_exposure"],
        "kyb_aml_practice": ["compliance_cost_increase"],
    }
    return mapping.get(event_type, ["other"])


def _classify_actions(event_type, source_name):
    """Classify recommended actions."""
    if source_name in ("OFAC",):
        return ["update_sanctions_screening"]
    elif source_name == "FinCEN":
        return ["update_aml_program", "update_kyc_cdd_policy"]
    elif source_name in ("Visa", "Mastercard"):
        return ["adjust_pricing_fee_structure", "update_terms_of_service"]
    elif event_type == "regulatory_signal":
        return ["review_license_application", "conduct_impact_assessment"]
    elif event_type == "stablecoin_settlement":
        return ["review_license_application", "update_aml_program"]
    return ["conduct_impact_assessment"]


def _classify_action_owner(event_type):
    """Classify who owns the action."""
    mapping = {
        "enforcement_action": "compliance_officer",
        "regulatory_signal": "compliance_officer",
        "payment_operations": "product_manager",
        "market_structure": "management",
        "stablecoin_settlement": "compliance_officer",
    }
    return mapping.get(event_type, "compliance_officer")


# ---------------------------------------------------------------------------
# Prompt Generation
# ---------------------------------------------------------------------------


def load_prompt_template(event_type):
    """Load the extraction prompt template for a given event_type."""
    filename = f"{event_type}.md"
    path = PROMPT_DIR / filename
    if path.exists():
        return path.read_text(encoding="utf-8")
    return None


def generate_prompt(source_text, event_type=None, source_info=None):
    """
    Generate an extraction prompt for LLM-based extraction.
    Returns the full prompt text ready to send to a model.
    """
    if event_type is None:
        event_type, _, _ = classify_event_type(source_text)

    template = load_prompt_template(event_type)
    if not template:
        template = f"# Extraction: {event_type}\nExtract structured knowledge from the following text:\n\n{{source_text}}"

    schema = load_schema()
    schema_example = json.dumps(schema.get("example", {}), ensure_ascii=False, indent=2)
    glossary_path = PROJECT_ROOT / "translation" / "glossary" / "glossary_v1.json"

    prompt = (
        f"{template}\n\n"
        f"## Source Text\n\n{source_text}\n\n"
        f"## Output Schema (risk_event_v1)\n\n"
        f"```json\n{schema_example}\n```\n\n"
        f"## Available Glossary\n"
        f"Reference: {glossary_path}\n\n"
        "## Instructions\n"
        "Output ONLY valid JSON. No explanations, no code blocks. Start with { and end with }.\n"
        "Use empty strings for unknown fields. Use null for optional fields not present.\n"
    )

    if source_info:
        if source_info.get("source_name"):
            prompt += f"\n### Known Source\nName: {source_info['source_name']}\n"
        if source_info.get("title"):
            prompt += f"Title: {source_info['title']}\n"

    return prompt


# ---------------------------------------------------------------------------
# DB Access (for --candidate mode)
# ---------------------------------------------------------------------------


def load_candidate_from_db(candidate_id):
    """Load a candidate from SQLite DB. Returns dict or None."""
    import sqlite3
    if not DB_PATH.exists():
        print(f"ERROR: DB not found at {DB_PATH}", file=sys.stderr)
        return None
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,))
        row = cur.fetchone()
        conn.close()
        if row:
            return dict(row)
        return None
    except Exception as e:
        print(f"ERROR: DB query failed: {e}", file=sys.stderr)
        return None


def format_candidate_text(candidate):
    """Build a combined text block from a candidate record for extraction."""
    parts = []
    if candidate.get("title"):
        parts.append(f"Title: {candidate['title']}")
    if candidate.get("relevance_reason"):
        parts.append(f"Relevance: {candidate['relevance_reason']}")
    if candidate.get("raw_text"):
        parts.append(f"Body: {candidate['raw_text']}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# File I/O
# ---------------------------------------------------------------------------


def write_event(event, output_path=None):
    """Write a risk_event_v1 JSON to file. Auto-generates filename if not specified."""
    if output_path is None:
        event_id = event["meta"]["event_id"]
        source_name = event["source"]["name"].lower().replace(" ", "_")
        output_path = EVENTS_DIR / f"{source_name}_{event_id}.json"

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(event, f, ensure_ascii=False, indent=2)
    return output_path


def read_input_text(file_path):
    """Read text from a file."""
    path = Path(file_path)
    if not path.exists():
        print(f"ERROR: File not found: {path}", file=sys.stderr)
        return None
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Knowledge Extraction Layer v1 — Extract structured risk_event_v1 from text",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              python3 scripts/extract_knowledge.py --file article.txt
              python3 scripts/extract_knowledge.py --file article.txt --output event.json
              python3 scripts/extract_knowledge.py --candidate 2
              python3 scripts/extract_knowledge.py --file article.txt --dry-run
              python3 scripts/extract_knowledge.py --file article.txt --prompt-only > prompt.md
        """),
    )
    parser.add_argument("--file", "-f", type=str, help="Input file path")
    parser.add_argument("--candidate", "-c", type=int, help="Candidate ID from Editor DB")
    parser.add_argument("--output", "-o", type=str, help="Output file path (default: knowledge/events/)")
    parser.add_argument("--prompt-only", "-p", action="store_true", help="Only generate the extraction prompt (no extraction)")
    parser.add_argument("--event-type", "-t", choices=["regulatory_signal", "enforcement_action", "payment_operations", "market_structure", "stablecoin_settlement", "auto"], default="auto", help="Override event type classification")
    parser.add_argument("--dry-run", action="store_true", help="Show classification without extracting")
    parser.add_argument("--stdin", action="store_true", help="Read from stdin")

    args = parser.parse_args()

    # Read input
    source_text = None
    source_info = {}

    if args.candidate:
        candidate = load_candidate_from_db(args.candidate)
        if not candidate:
            print(f"ERROR: Candidate #{args.candidate} not found.", file=sys.stderr)
            sys.exit(1)
        source_text = format_candidate_text(candidate)
        source_info = {
            "candidate_id": candidate["id"],
            "source_name": candidate.get("source_name", ""),
            "source_type": candidate.get("source_type", ""),
            "source_url": candidate.get("source_url", ""),
            "title": candidate.get("title", ""),
            "published_at": candidate.get("published_at", ""),
            "collected_at": candidate.get("collected_at", ""),
            "secondary_regions": json.loads(candidate.get("region") or "[]"),
        }
    elif args.file:
        source_text = read_input_text(args.file)
        source_info = {"source_name": "", "source_type": "news_aggregator"}
    elif args.stdin or not sys.stdin.isatty():
        source_text = sys.stdin.read()
        source_info = {"source_name": "", "source_type": "news_aggregator"}
    else:
        parser.print_help()
        sys.exit(1)

    if not source_text or not source_text.strip():
        print("ERROR: No input text provided.", file=sys.stderr)
        sys.exit(1)

    # Determine event type
    event_type = args.event_type
    if event_type == "auto":
        event_type, confidence, keywords = classify_event_type(source_text)
    else:
        _, confidence, keywords = classify_event_type(source_text)

    if args.dry_run:
        print("=" * 50)
        print("  DRY RUN — Knowledge Extraction Classification")
        print("=" * 50)
        print(f"  Text length: {len(source_text)} chars")
        print(f"  Classified event_type: {event_type}")
        print(f"  Confidence: {confidence:.2f}")
        print(f"  Matched keywords: {keywords}")
        print(f"  Detected source: {classify_source(source_text)[0]}")
        print(f"  China relevance: {extract_china_relevance(source_text)}")
        print(f"  Urgency: {extract_urgency(event_type, confidence)}")
        print(f"  Action required: {event_type in ('enforcement_action', 'regulatory_signal', 'payment_operations')}")
        print(f"\n  [No extraction performed — remove --dry-run to extract]")
        return

    if args.prompt_only:
        prompt = generate_prompt(source_text, event_type, source_info)
        print(prompt)
        return

    # Extract knowledge
    event = extract_knowledge(source_text, source_info)

    # Override event_type if specified
    if args.event_type and args.event_type != "auto":
        event["classification"]["event_type"] = args.event_type

    # Write or print
    if args.output:
        out_path = write_event(event, args.output)
        print(f"Event written to: {out_path}", file=sys.stderr)
    else:
        print(json.dumps(event, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
