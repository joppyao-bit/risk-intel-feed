#!/usr/bin/env python3
"""
extract_knowledge_llm.py — LLM-Assisted Knowledge Extraction v2

Orchestrates V1 rule-based extraction + LLM prompt generation + hybrid merge.

Pipeline:
  V1 rule extraction (baseline) → generate LLM prompt → LLM output → merge → hybrid event

Usage:
  # Generate LLM prompt (prints to stdout)
  python3 scripts/extract_knowledge_llm.py --candidate 2 --prompt-only > prompt.md

  # Generate prompt and save artifacts to output dir
  python3 scripts/extract_knowledge_llm.py --candidate 2 --prompt-only --output-dir knowledge/events_llm_poc/2/

  # Extract from file and generate prompt
  python3 scripts/extract_knowledge_llm.py --file article.txt --prompt-only

  # Apply LLM output to V1 baseline (merge)
  python3 scripts/extract_knowledge_llm.py --baseline baseline.json --apply llm_output.json

  # Diff two event JSONs
  python3 scripts/extract_knowledge_llm.py --diff event_a.json event_b.json

No API calls. Designed for prompt-only manual copy-paste to Claude.
"""

import argparse
import copy
import json
import sys
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Tuple

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"
EVENTS_DIR = KNOWLEDGE_DIR / "events"
PROMPT_TEMPLATE_PATH = KNOWLEDGE_DIR / "prompts" / "llm_extraction_v2.md"
SCHEMA_PATH = KNOWLEDGE_DIR / "schema" / "risk_event_v1.json"

# Ensure scripts/ is on path for sibling import
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
from extract_knowledge import (  # noqa: E402
    extract_knowledge as extract_knowledge_v1,
    classify_event_type,
    classify_source,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def load_prompt_template() -> str:
    """Load the llm_extraction_v2.md template."""
    if not PROMPT_TEMPLATE_PATH.exists():
        print(f"ERROR: Prompt template not found at {PROMPT_TEMPLATE_PATH}", file=sys.stderr)
        sys.exit(1)
    return PROMPT_TEMPLATE_PATH.read_text(encoding="utf-8")


def load_schema() -> dict:
    """Load risk_event_v1 schema."""
    if not SCHEMA_PATH.exists():
        print(f"WARNING: Schema not found at {SCHEMA_PATH}", file=sys.stderr)
        return {}
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def format_candidate_text_from_jsonl(candidate: dict) -> str:
    """Build formatted text block from a JSONL candidate dict."""
    parts = []
    if candidate.get("title"):
        parts.append(f"Title: {candidate['title']}")
    if candidate.get("relevance_reason"):
        parts.append(f"Relevance: {candidate['relevance_reason']}")
    if candidate.get("raw_summary"):
        parts.append(f"Body: {candidate['raw_summary']}")
    return "\n\n".join(parts)


def _llm_confidence_to_numeric(confidence_str: str) -> float:
    """Map LLM confidence string to numeric."""
    mapping = {
        "confirmed": 0.85,
        "draft": 0.60,
        "proposal": 0.35,
        "rumor": 0.15,
    }
    return mapping.get(confidence_str, 0.5)


def _get_nested(d: dict, path: str, default=None) -> Any:
    """Get value at dot-notation path. Returns default if missing."""
    keys = path.split(".")
    current = d
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key)
        else:
            return default
    return current if current is not None else default


def _set_nested(d: dict, path: str, value: Any) -> None:
    """Set value at dot-notation path, creating intermediate dicts."""
    keys = path.split(".")
    current = d
    for key in keys[:-1]:
        if key not in current or not isinstance(current[key], dict):
            current[key] = {}
        current = current[key]
    current[keys[-1]] = value


def _deep_compare(a: Any, b: Any, path: str = "") -> List[dict]:
    """Recursive dict diff with dot-notation path tracking."""
    changes = []
    if isinstance(a, dict) and isinstance(b, dict):
        all_keys = set(list(a.keys()) + list(b.keys()))
        for key in sorted(all_keys):
            child_path = f"{path}.{key}" if path else key
            if key not in a:
                changes.append({"path": child_path, "type": "added", "a": None, "b": b[key]})
            elif key not in b:
                changes.append({"path": child_path, "type": "removed", "a": a[key], "b": None})
            else:
                changes.extend(_deep_compare(a[key], b[key], child_path))
    elif isinstance(a, list) and isinstance(b, list):
        if a != b:
            changes.append({"path": path, "type": "changed", "a": a, "b": b})
    else:
        if a != b:
            changes.append({"path": path, "type": "changed", "a": a, "b": b})
    return changes


# ---------------------------------------------------------------------------
# V1 Baseline — Smart Fields Blanking
# ---------------------------------------------------------------------------

# Fields that the LLM should fill (all others are V1's domain)
SMART_FIELD_PATHS = [
    "impact.business_impact",
    "impact.compliance_impact",
    "impact.china_relevance",
    "impact.china_relevance_detail",
    "action.action_required",
    "action.action_type",
    "action.action_owner",
    "action.effective_date",
    "action.deadline",
    "classification.urgency",
    "classification.confidence",
    "meta.title_cn",
]

# Fields V1 should always preserve (LLM output ignored for these)
V1_PRESERVED_PATHS = [
    "source.name",
    "source.source_type",
    "source.source_url",
    "source.reference_number",
    "jurisdiction.primary",
    "jurisdiction.secondary",
    "jurisdiction.extraterritorial",
    "classification.event_type",
    "classification.topic",
    "classification.subcategory",
    "entities",
    "affected_parties.directly_affected",
    "affected_parties.products",
    "affected_parties.channels",
    "references.candidate_id",
    "references.agent_json_path",
    "references.related_event_ids",
    "references.editorial_score",
    "references.glossary_terms_matched",
]

# Fields LLM overrides (LLM wins if non-empty/non-default)
# Map: flat_llm_key -> dot_notation_event_path
LLM_OVERRIDE_PATHS = {
    "business_impact": "impact.business_impact",
    "compliance_impact": "impact.compliance_impact",
    "china_relevance": "impact.china_relevance",
    "china_relevance_detail": "impact.china_relevance_detail",
    "action_required": "action.action_required",
    "effective_date": "action.effective_date",
    "deadline": "action.deadline",
    "action_owner": "action.action_owner",
    "urgency": "classification.urgency",
    "confidence": "classification.confidence",
    "title_cn": "meta.title_cn",
}

# Empty sentinels per field: if LLM value matches this, V1 is preserved
LLM_EMPTY_SENTINELS = {
    "business_impact": "",
    "compliance_impact": "",
    "china_relevance": None,
    "china_relevance_detail": None,
    "action_required": None,
    "effective_date": "",
    "deadline": "",
    "action_owner": "",
    "urgency": None,
    "confidence": None,
    "title_cn": "",
}

# Fields where LLM action_type should not overwrite V1 if LLM returns empty/default
ACTION_TYPE_FALLBACK = True  # V1 action_type is preserved if LLM returns empty


def blank_smart_fields(event: dict) -> dict:
    """Return a deep copy with smart fields set to empty/default."""
    result = copy.deepcopy(event)
    for path in SMART_FIELD_PATHS:
        _set_nested(result, path, _field_default(path))
    return result


def _field_default(path: str) -> Any:
    """Return the default/empty value for a smart field path."""
    defaults = {
        "impact.business_impact": "",
        "impact.compliance_impact": "",
        "impact.china_relevance": "low",
        "impact.china_relevance_detail": "",
        "action.action_required": False,
        "action.action_type": [],
        "action.action_owner": "",
        "action.effective_date": "",
        "action.deadline": "",
        "classification.urgency": "informational",
        "classification.confidence": "draft",
        "meta.title_cn": "",
    }
    return defaults.get(path, "")


# ---------------------------------------------------------------------------
# Core Functions
# ---------------------------------------------------------------------------


def generate_llm_prompt(
    text: str,
    source_info: dict = None,
    *,
    output_dir: str = None,
) -> Tuple[str, dict, dict]:
    """
    Generate the complete LLM prompt for a candidate article.

    Steps:
    1. Run V1 extraction to get baseline event
    2. Blank smart fields in baseline
    3. Fill prompt template with article text + blanked baseline
    4. If output_dir, save artifacts

    Returns:
        (prompt_string, v1_baseline, expected_schema)
    """
    source_info = source_info or {}
    prompt_template = load_prompt_template()

    # 1. V1 extraction
    v1_event = extract_knowledge_v1(text, source_info)

    # 2. Blank smart fields
    baseline = blank_smart_fields(v1_event)
    baseline_json_str = json.dumps(baseline, ensure_ascii=False, indent=2)

    # 3. Build expected schema skeleton for LLM output
    expected_schema = {
        "business_impact": "",
        "compliance_impact": "",
        "china_relevance": "",
        "china_relevance_detail": "",
        "action_required": True,
        "action_type": [],
        "action_owner": "",
        "effective_date": "",
        "deadline": "",
        "urgency": "",
        "confidence": "",
        "title_cn": "",
        "reasoning_notes": "",
    }
    expected_schema_str = json.dumps(expected_schema, ensure_ascii=False, indent=2)

    # 4. Build full prompt: template + appended input section
    full_prompt = (
        prompt_template
        + "\n\n"
        + "# Input\n\n"
        + "## Article Text\n\n"
        + text
        + "\n\n"
        + "## V1 Baseline Extraction (smart fields blanked)\n\n"
        + "```json\n"
        + baseline_json_str
        + "\n```"
    )

    # 5. Save artifacts if output_dir
    if output_dir:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        # baseline.json — V1 output with smart fields blanked
        (out_path / "baseline.json").write_text(
            json.dumps(baseline, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        # prompt.md — the full LLM prompt
        (out_path / "prompt.md").write_text(full_prompt, encoding="utf-8")

        # llm_expected_schema.json — the JSON structure the LLM must return
        (out_path / "llm_expected_schema.json").write_text(
            json.dumps(expected_schema, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return full_prompt, baseline, expected_schema


def merge_hybrid_event(v1_event: dict, llm_output: dict) -> dict:
    """
    Merge V1 baseline with LLM smart-field output.

    Field ownership rules:
    - V1 preserves: source.*, jurisdiction.*, entities[], affected_parties.*,
      references.*, classification.event_type, .topic, .subcategory
    - LLM overrides: impact.* (except risk_type), action.action_required,
      action.effective_date, action.deadline, classification.urgency,
      classification.confidence, meta.title_cn
    - Computed: meta.confidence = max(v1, llm_numeric)
    - Audit trail: meta.llm_changes[], meta.baseline_event_id, meta.extraction_method
    """
    merged = copy.deepcopy(v1_event)
    changes = []

    # V1 preserved paths — ensure they stay as V1 set them
    # (they already are since we deep-copied v1_event)

    # LLM override paths — using flat key mapping
    for llm_key, event_path in LLM_OVERRIDE_PATHS.items():
        llm_val = llm_output.get(llm_key)
        v1_val = _get_nested(v1_event, event_path)
        empty_sentinel = LLM_EMPTY_SENTINELS.get(llm_key, None)

        if llm_val is None or llm_val == "":
            # LLM didn't provide a value — keep V1
            continue

        # For string fields, only override if LLM provides non-empty
        if empty_sentinel == "" and not llm_val:
            continue

        _set_nested(merged, event_path, llm_val)
        if llm_val != v1_val:
            changes.append({"field": event_path, "v1_value": v1_val, "llm_value": llm_val})

    # Action type fallback: V1 action_type is preserved if LLM returns empty
    llm_action_type = llm_output.get("action_type", None)
    if not llm_action_type:
        merged["action"]["action_type"] = v1_event.get("action", {}).get("action_type", [])
    elif llm_action_type != v1_event.get("action", {}).get("action_type", []):
        changes.append({
            "field": "action.action_type",
            "v1_value": v1_event.get("action", {}).get("action_type", []),
            "llm_value": llm_action_type,
        })

    # China relevance: special handling for enum (flat key access)
    llm_cr = llm_output.get("china_relevance", "")
    valid_cr = ["direct", "indirect", "low", "none"]
    if llm_cr in valid_cr:
        merged["impact"]["china_relevance"] = llm_cr

    # Computed confidence
    v1_conf = float(v1_event.get("meta", {}).get("confidence", 0.0))
    llm_conf_str = llm_output.get("confidence", "")
    llm_conf = _llm_confidence_to_numeric(llm_conf_str) if llm_conf_str else 0.0
    merged["meta"]["confidence"] = round(max(v1_conf, llm_conf), 2)

    # Meta
    merged["meta"]["extraction_method"] = "hybrid_rule_llm"
    merged["meta"]["baseline_event_id"] = v1_event.get("meta", {}).get("event_id", "")
    merged["meta"]["llm_changes"] = changes

    return merged


def apply_llm_output(
    baseline_path: str,
    llm_output_path: str,
    *,
    output_path: str = None,
) -> dict:
    """
    Full apply pipeline: load baseline + LLM output → merge → save.

    Returns merged event dict.
    """
    # Load V1 baseline
    try:
        baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"ERROR: Failed to load baseline: {e}", file=sys.stderr)
        sys.exit(1)

    # Load LLM output
    try:
        llm_raw = Path(llm_output_path).read_text(encoding="utf-8")
        llm_output = _clean_llm_output(llm_raw)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"ERROR: Failed to load LLM output: {e}", file=sys.stderr)
        sys.exit(1)

    # Merge
    merged = merge_hybrid_event(baseline, llm_output)

    # Save
    if output_path:
        out_path = Path(output_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"Hybrid event written to: {out_path}", file=sys.stderr)

    return merged


def diff_events(path_a: str, path_b: str) -> dict:
    """Diff two event JSON files. Returns structured diff dict."""
    try:
        event_a = json.loads(Path(path_a).read_text(encoding="utf-8"))
        event_b = json.loads(Path(path_b).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"ERROR: Failed to load event files: {e}", file=sys.stderr)
        sys.exit(1)

    changes = _deep_compare(event_a, event_b)

    result = {
        "event_a": {
            "path": path_a,
            "event_id": event_a.get("meta", {}).get("event_id", "?"),
            "extraction_method": event_a.get("meta", {}).get("extraction_method", "v1_rule"),
        },
        "event_b": {
            "path": path_b,
            "event_id": event_b.get("meta", {}).get("event_id", "?"),
            "extraction_method": event_b.get("meta", {}).get("extraction_method", "v1_rule"),
        },
        "changed_fields": [c for c in changes if c["type"] == "changed"],
        "added_fields": [c for c in changes if c["type"] == "added"],
        "removed_fields": [c for c in changes if c["type"] == "removed"],
        "total_changes": len(changes),
    }
    return result


def _clean_llm_output(raw: str) -> dict:
    """
    Clean LLM output and parse as JSON.

    Handles:
    - Markdown fences (```json ... ``` or ``` ... ```)
    - Leading/trailing whitespace
    - BOM characters
    """
    text = raw.strip()

    # Remove markdown code fences
    if text.startswith("```"):
        # Find first newline after ```
        first_nl = text.find("\n")
        if first_nl != -1:
            text = text[first_nl:].strip()
        # Remove trailing ```
        if text.endswith("```"):
            text = text[:-3].strip()
        elif text.endswith("```\n"):
            text = text[:-4].strip()

    # Try parsing
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try again — sometimes there's extra text after the JSON
        # Find the first { and last }
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass
        print(f"ERROR: Failed to parse LLM output as JSON", file=sys.stderr)
        print(f"Raw text (first 500 chars): {text[:500]}", file=sys.stderr)
        sys.exit(1)


# ---------------------------------------------------------------------------
# Diff Display
# ---------------------------------------------------------------------------


def print_diff(result: dict) -> None:
    """Print diff result as human-readable text."""
    a_id = result["event_a"]["event_id"]
    b_id = result["event_b"]["event_id"]
    a_method = result["event_a"]["extraction_method"]
    b_method = result["event_b"]["extraction_method"]

    print(f"\n  {'=' * 56}")
    print(f"  Diff: {a_id} ({a_method})  →  {b_id} ({b_method})")
    print(f"  {'=' * 56}")

    if not result["changed_fields"] and not result["added_fields"] and not result["removed_fields"]:
        print(f"  No differences found.")
        return

    print(f"\n  \033[1mChanged fields ({len(result['changed_fields'])}):\033[0m")
    for c in result["changed_fields"]:
        a_str = json.dumps(c["a"], ensure_ascii=False) if not isinstance(c["a"], str) else c["a"]
        b_str = json.dumps(c["b"], ensure_ascii=False) if not isinstance(c["b"], str) else c["b"]
        if len(a_str) > 60:
            a_str = a_str[:57] + "..."
        if len(b_str) > 60:
            b_str = b_str[:57] + "..."
        print(f"    \033[93m{c['path']}\033[0m")
        print(f"      V1:  \033[91m{a_str}\033[0m")
        print(f"      LLM: \033[92m{b_str}\033[0m")

    if result.get("added_fields"):
        print(f"\n  \033[1mAdded fields ({len(result['added_fields'])}):\033[0m")
        for c in result["added_fields"]:
            print(f"    \033[92m+ {c['path']}\033[0m")

    if result.get("removed_fields"):
        print(f"\n  \033[1mRemoved fields ({len(result['removed_fields'])}):\033[0m")
        for c in result["removed_fields"]:
            print(f"    \033[91m- {c['path']}\033[0m")

    print()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Knowledge Extraction v2 — LLM-Assisted Extraction",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              # Generate prompt for a candidate (from DB)
              python3 scripts/extract_knowledge_llm.py --candidate 2 --prompt-only

              # Generate prompt and save artifacts
              python3 scripts/extract_knowledge_llm.py --candidate 2 --prompt-only --output-dir knowledge/events_llm_poc/2/

              # Generate prompt from JSONL candidate (by index, 1-based)
              python3 scripts/extract_knowledge_llm.py --jsonl candidates/import_20260605.jsonl --jsonl-idx 1 --prompt-only

              # Extract from raw file and generate prompt
              python3 scripts/extract_knowledge_llm.py --file article.txt --prompt-only

              # Apply LLM output to baseline (merge)
              python3 scripts/extract_knowledge_llm.py --baseline baseline.json --apply llm_output.json

              # Apply with output path
              python3 scripts/extract_knowledge_llm.py --baseline baseline.json --apply llm_output.json --output merged.json

              # Diff two events
              python3 scripts/extract_knowledge_llm.py --diff event_a.json event_b.json
        """),
    )

    # Input
    input_group = parser.add_argument_group("Input sources")
    input_group.add_argument("--candidate", "-c", type=int, help="Candidate ID from Editor DB")
    input_group.add_argument("--jsonl", type=str, help="JSONL file path")
    input_group.add_argument("--jsonl-idx", type=int, default=1, help="Candidate index in JSONL (1-based)")
    input_group.add_argument("--file", "-f", type=str, help="Input text file")

    # Mode
    mode_group = parser.add_argument_group("Operation modes")
    mode_group.add_argument("--prompt-only", "-p", action="store_true", help="Generate LLM prompt only (no merge)")
    mode_group.add_argument("--apply", type=str, help="Path to LLM output JSON to apply")
    mode_group.add_argument("--baseline", type=str, help="Path to V1 baseline JSON (for --apply)")
    mode_group.add_argument("--diff", nargs=2, metavar=("EVENT_A", "EVENT_B"), help="Diff two event JSONs")

    # Output
    output_group = parser.add_argument_group("Output options")
    output_group.add_argument("--output-dir", type=str, help="Output directory for prompt artifacts")
    output_group.add_argument("--output", "-o", type=str, help="Output file path for merged event")
    output_group.add_argument("--json-output", action="store_true", help="Output diff as JSON instead of text")

    args = parser.parse_args()

    # ── Diff mode ──────────────────────────────────────────────────────
    if args.diff:
        result = diff_events(args.diff[0], args.diff[1])
        if args.json_output:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_diff(result)
        return

    # ── Load input text ────────────────────────────────────────────────
    text = None
    source_info = {}

    if args.candidate:
        # Load from Editor DB
        from extract_knowledge import load_candidate_from_db, format_candidate_text
        candidate = load_candidate_from_db(args.candidate)
        if not candidate:
            print(f"ERROR: Candidate #{args.candidate} not found in DB.", file=sys.stderr)
            sys.exit(1)
        text = format_candidate_text(candidate)
        source_info = {
            "candidate_id": candidate["id"],
            "source_name": candidate.get("source_name", ""),
            "source_type": candidate.get("source_type", ""),
            "source_url": candidate.get("source_url", ""),
            "title": candidate.get("title", ""),
            "published_at": candidate.get("published_at", ""),
            "collected_at": candidate.get("collected_at", ""),
        }
    elif args.jsonl:
        # Load from JSONL file
        jsonl_path = Path(args.jsonl)
        if not jsonl_path.exists():
            print(f"ERROR: JSONL file not found: {jsonl_path}", file=sys.stderr)
            sys.exit(1)
        lines = [l.strip() for l in jsonl_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        idx = args.jsonl_idx - 1  # Convert to 0-based
        if idx < 0 or idx >= len(lines):
            print(f"ERROR: Index {args.jsonl_idx} out of range (1-{len(lines)})", file=sys.stderr)
            sys.exit(1)
        try:
            candidate = json.loads(lines[idx])
        except json.JSONDecodeError as e:
            print(f"ERROR: JSONL line {args.jsonl_idx} is not valid JSON: {e}", file=sys.stderr)
            sys.exit(1)
        text = format_candidate_text_from_jsonl(candidate)
        source_info = {
            "candidate_id": candidate.get("id", idx + 1),
            "source_name": candidate.get("source", ""),
            "source_type": candidate.get("source_type", "news_aggregator"),
            "source_url": candidate.get("source_url", ""),
            "title": candidate.get("title", ""),
            "published_at": candidate.get("published_at", ""),
            "collected_at": candidate.get("collected_at", ""),
        }
    elif args.file:
        text = Path(args.file).read_text(encoding="utf-8")
        source_info = {"source_name": "", "source_type": "news_aggregator"}
    elif args.baseline and args.apply:
        # Baseline + apply mode: load baseline directly, no text needed
        pass
    else:
        parser.print_help()
        sys.exit(1)

    # ── Apply mode ─────────────────────────────────────────────────────
    if args.apply:
        if not args.baseline:
            print("ERROR: --apply requires --baseline path.", file=sys.stderr)
            sys.exit(1)
        merged = apply_llm_output(
            args.baseline,
            args.apply,
            output_path=args.output,
        )
        if args.output:
            print(json.dumps(merged, ensure_ascii=False, indent=2))
        return

    # ── Prompt mode ────────────────────────────────────────────────────
    if args.prompt_only:
        if not text:
            print("ERROR: No input text loaded.", file=sys.stderr)
            sys.exit(1)
        prompt, baseline, expected_schema = generate_llm_prompt(
            text,
            source_info,
            output_dir=args.output_dir,
        )

        # Print prompt to stdout (for piping to file)
        print(prompt)
        return

    # ── Default: print baseline JSON ───────────────────────────────────
    if text:
        v1_event = extract_knowledge_v1(text, source_info)
        print(json.dumps(v1_event, ensure_ascii=False, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
