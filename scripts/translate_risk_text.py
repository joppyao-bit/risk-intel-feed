#!/usr/bin/env python3
"""
translate_risk_text.py — Translation Tuning Layer v1

Three-stage translation pipeline for regulatory/compliance texts:
  1. literal_translation: 忠实翻译 (Hy-MT2 via oMLX, or fallback to prompt output)
  2. terminology_normalized: 术语标准化 (glossary + optional LLM)
  3. localized_interpretation: 行业解读 (optional LLM)

Usage:
  python3 scripts/translate_risk_text.py < input.txt
  python3 scripts/translate_risk_text.py --file input.txt
  python3 scripts/translate_risk_text.py --file input.txt --stage literal
  python3 scripts/translate_risk_text.py --dry-run
  python3 scripts/translate_risk_text.py --file input.txt --output results.json

Stage options: all (default), literal, normalized, interpreted

When Hy-MT2 is unavailable, outputs a prompt file for manual use with oMLX.
"""

import argparse
import json
import os
import sys
import textwrap
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TRANSLATION_DIR = PROJECT_ROOT / "translation"
GLOSSARY_PATH = TRANSLATION_DIR / "glossary" / "glossary_v1.json"
PROMPT_DIR = TRANSLATION_DIR / "prompts"
OUTPUT_DIR = TRANSLATION_DIR / "outputs"

OMLX_API_URL = "http://127.0.0.1:8000/v1/completions"
OMLX_API_KEY = "114077"
OMLX_MODEL = "Hy-MT2-1.8B-4bit"

# ---------------------------------------------------------------------------
# Glossary Loading
# ---------------------------------------------------------------------------


def load_glossary(path=None):
    """Load glossary_v1.json, return dict of {english_term: entry}."""
    path = path or GLOSSARY_PATH
    if not path.exists():
        print(f"WARNING: Glossary not found at {path}", file=sys.stderr)
        return {}

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    terms = {}
    for entry in data.get("terms", []):
        eng = entry.get("english", "")
        if eng:
            terms[eng.lower()] = entry
    return terms


def glossary_to_context(glossary):
    """Render glossary as text context for prompt injection."""
    lines = []
    for eng, entry in sorted(glossary.items()):
        cn = entry.get("preferred_cn", "")
        keep = entry.get("keep_english", False)
        forbidden = entry.get("forbidden_translations", [])
        notes = entry.get("notes", "")
        line = f"- {eng} → {cn}"
        if keep:
            line += f" (keep abbreviation: true)"
        if forbidden:
            line += f" | forbidden: {' / '.join(forbidden[:3])}"
        if notes:
            line += f" | {notes}"
        lines.append(line)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# oMLX API
# ---------------------------------------------------------------------------


def call_omlx(prompt, model=OMLX_MODEL, max_tokens=1024, temperature=0.1):
    """Call Hy-MT2 via oMLX API. Returns text or None on failure."""
    import urllib.request
    import urllib.error

    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": 0.6,
        "repetition_penalty": 1.05,
    }).encode("utf-8")

    req = urllib.request.Request(
        OMLX_API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {OMLX_API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        choices = data.get("choices", [])
        if choices:
            return choices[0].get("text", "").strip()
    except Exception as e:
        print(f"WARNING: oMLX call failed: {e}", file=sys.stderr)
    return None


def check_omlx_available():
    """Quick check if oMLX is reachable. Returns bool."""
    import urllib.request
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8000/v1/models",
            headers={"Authorization": f"Bearer {OMLX_API_KEY}"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("id", "") for m in data.get("data", [])]
            return OMLX_MODEL in models
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Prompt Template Loading
# ---------------------------------------------------------------------------


def load_prompt_template(name):
    """Load a prompt template file from translation/prompts/."""
    path = PROMPT_DIR / name
    if not path.exists():
        print(f"WARNING: Prompt template not found: {path}", file=sys.stderr)
        return None
    return path.read_text(encoding="utf-8")


def render_prompt(template, source_text, glossary_context=None):
    """Render a prompt template by substituting variables."""
    result = template.replace("{prompt}", source_text)
    if glossary_context is not None:
        result = result.replace("{glossary_context}", glossary_context)
    return result


# ---------------------------------------------------------------------------
# Translation Stages
# ---------------------------------------------------------------------------


def stage_literal(source_text, omlx_available=True):
    """
    Stage 1: literal_translation
    Use Hy-MT2 if available, else output a prompt file for manual use.
    """
    if omlx_available:
        prompt_text = (
            "Translate the following English text to Chinese. "
            "Output only the Chinese translation, no notes or explanations.\n\n"
            f"English:\n{source_text}\n\nChinese:"
        )
        result = call_omlx(prompt_text)
        if result:
            return {
                "stage": "literal_translation",
                "engine": OMLX_MODEL,
                "result": result,
            }

    # Fallback: generate prompt file
    template = load_prompt_template("literal_translation.md")
    if template:
        prompt = render_prompt(template, source_text)
    else:
        prompt = f"Translate the following to Chinese:\n\n{source_text}"

    return {
        "stage": "literal_translation",
        "engine": "prompt_fallback",
        "result": None,
        "prompt": prompt,
        "message": "Hy-MT2 unavailable. Prompt generated for manual use.",
    }


def stage_normalized(literal_result, glossary, original_source=""):
    """
    Stage 2: terminology_normalized
    Apply glossary replacements to the literal Chinese translation.
    Matches both:
      - English terms in the original source (to add annotations)
      - Chinese preferred_cn terms in the literal output (to add brackets)

    Returns the normalized text with glossary terms marked.
    """
    if not literal_result:
        return {
            "stage": "terminology_normalized",
            "engine": "rule_based",
            "result": literal_result,
            "replacements": [],
        }

    normalized = literal_result
    replacements = []

    # Sort by length descending to match longer terms first
    sorted_terms = sorted(glossary.keys(), key=len, reverse=True)

    for eng in sorted_terms:
        entry = glossary[eng]
        pref_cn = entry.get("preferred_cn", "")
        keep_en = entry.get("keep_english", False)
        abbrev = entry.get("abbreviation", "")

        # Construct the label to insert: prefer_cn + (English) if keep_english
        if keep_en:
            label = f"{pref_cn}({abbrev or eng})"
        else:
            label = pref_cn

        matched_any = False

        # --- Method A: Match English term in original source ---
        # If the English term appears in original source, insert annotation
        # into the Chinese output at a natural position (before/after corresponding term)
        if original_source and eng.lower() in original_source.lower():
            # Find the Chinese translation of this term in the literal output
            cn_idx = normalized.find(pref_cn)
            if cn_idx >= 0:
                # Check if already annotated
                segment_before = normalized[max(0, cn_idx - 20):cn_idx]
                if "【" not in segment_before:
                    has_english_already = (
                        f"({eng})" in normalized[cn_idx:cn_idx + len(pref_cn) + 20]
                        or f"({abbrev})" in normalized[cn_idx:cn_idx + len(pref_cn) + 20]
                    )
                    if not has_english_already:
                        if keep_en:
                            annotation = f"{pref_cn}({abbrev or eng})"
                        else:
                            annotation = f"【{pref_cn}】"
                        normalized = normalized[:cn_idx] + annotation + normalized[cn_idx + len(pref_cn):]
                        matched_any = True
                        replacements.append({
                            "term": eng,
                            "matched_in": "original_source",
                            "replaced_with": annotation,
                        })

        # --- Method B: Match Chinese term in literal output ---
        if not matched_any:
            cn_idx = normalized.find(pref_cn)
            if cn_idx >= 0:
                # Check not already bracketed
                before = normalized[max(0, cn_idx - 1):cn_idx]
                if before != "】":
                    annotated = f"【{pref_cn}】"
                    normalized = normalized[:cn_idx] + annotated + normalized[cn_idx + len(pref_cn):]
                    replacements.append({
                        "term": eng,
                        "matched_in": "literal_output",
                        "replaced_with": annotated,
                    })

    return {
        "stage": "terminology_normalized",
        "engine": "rule_based",
        "result": normalized,
        "replacements": replacements,
    }


def _replace_ci_first(text, old, new):
    """Case-insensitive replacement of first occurrence only."""
    idx = text.lower().find(old.lower())
    if idx == -1:
        return text
    return text[:idx] + new + text[idx + len(old):]


def stage_interpreted(source_text, normalized_text=None):
    """
    Stage 3: localized_interpretation
    This stage typically requires a capable LLM (Claude/DeepSeek).
    Currently outputs a prompt for manual use or API integration.
    """
    input_for_interpretation = (
        f"# Terminology-Standardized Text\n\n{normalized_text or source_text}\n\n"
        f"# Original Source\n\n{source_text}"
    )

    return {
        "stage": "localized_interpretation",
        "engine": "prompt_only",
        "result": None,
        "message": (
            "Localized interpretation requires Claude or DeepSeek-class LLM. "
            "See generated prompt or use via OpenClaw Skill."
        ),
        "context": {
            "source_text": source_text[:500],
            "normalized_text": (normalized_text or "")[:500],
        },
    }


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------


def run_pipeline(source_text, stages="all", dry_run=False):
    """
    Run the full translation pipeline.
    Returns dict with all stage results.
    """
    glossary = load_glossary()
    omlx_ok = check_omlx_available() if not dry_run else False

    if dry_run:
        print("[DRY RUN] oMLX would be checked; glossary would be loaded.")
        print(f"[DRY RUN] Glossary terms loaded: {len(glossary)}")
        print(f"[DRY RUN] oMLX available: {check_omlx_available()}")
        print(f"[DRY RUN] Source length: {len(source_text)} chars")
        print(f"[DRY RUN] Stages: {stages}")
        return {"dry_run": True, "glossary_count": len(glossary)}

    results = {
        "source_text": source_text,
        "stages": {},
    }

    resolved_stages = stages
    if stages == "normalized":
        resolved_stages = "all"  # Normalized implies literal first
        results["stages"]["literal"] = stage_literal(source_text, omlx_ok)
        intermediate = (results["stages"]["literal"].get("result")
                        or source_text)
    elif stages == "interpreted":
        resolved_stages = "all"  # Interpreted implies both prior stages
        results["stages"]["literal"] = stage_literal(source_text, omlx_ok)
        intermediate = (results["stages"]["literal"].get("result")
                        or source_text)
    elif stages == "literal":
        results["stages"]["literal"] = stage_literal(source_text, omlx_ok)
        intermediate = (results["stages"]["literal"].get("result")
                        or source_text)
    else:
        # "all": run all three
        results["stages"]["literal"] = stage_literal(source_text, omlx_ok)
        intermediate = (results["stages"]["literal"].get("result")
                        or source_text)

    # Stage 2
    if resolved_stages in ("all", "normalized"):
        results["stages"]["normalized"] = stage_normalized(
            intermediate, glossary, original_source=source_text
        )
        normalized = (results["stages"]["normalized"].get("result")
                      or intermediate)
    else:
        normalized = intermediate
        results["stages"]["normalized"] = {"stage": "skipped", "result": None}

    # Stage 3
    if resolved_stages in ("all", "interpreted"):
        results["stages"]["interpreted"] = stage_interpreted(
            source_text, normalized
        )

    return results


# ---------------------------------------------------------------------------
# Formatters
# ---------------------------------------------------------------------------


def format_output(results, format_type="text"):
    """Format pipeline results for display or file output."""
    if format_type == "json":
        # Remove full context to keep output readable
        output = dict(results)
        if "stages" in output:
            for st in output["stages"].values():
                if "context" in st:
                    st["context"] = {
                        k: (v[:100] + "...") if isinstance(v, str) and len(v) > 100
                        else v
                        for k, v in st.get("context", {}).items()
                    }
        return json.dumps(output, ensure_ascii=False, indent=2)

    lines = []

    if results.get("dry_run"):
        lines.append("=" * 60)
        lines.append("DRY RUN — Translation Pipeline")
        lines.append("=" * 60)
        lines.append(f"  Glossary terms: {results.get('glossary_count', 0)}")
        lines.append(f"  oMLX models available: (check)")
        lines.append(f"\n  No translation was executed.")
        lines.append(f"  Run without --dry-run to execute the pipeline.")
        return "\n".join(lines)

    stages = results.get("stages", {})

    for stage_key, display_name in [
        ("literal", "【直译】literal_translation"),
        ("normalized", "【术语标准化】terminology_normalized"),
        ("interpreted", "【行业解读】localized_interpretation"),
    ]:
        stage = stages.get(stage_key, {})
        lines.append("")
        lines.append("=" * 60)
        lines.append(f"  {display_name}")
        lines.append(f"  Engine: {stage.get('engine', 'N/A')}")
        lines.append("=" * 60)
        lines.append("")

        result_text = stage.get("result")
        if result_text:
            lines.append(result_text)
        elif stage.get("prompt"):
            lines.append(f"[Prompt generated — copy to oMLX or OpenClaw:]")
            lines.append(stage["prompt"])
        elif stage.get("message"):
            lines.append(f"[{stage['message']}]")
            ctx = stage.get("context", {})
            if ctx:
                lines.append(f"  Source preview: {ctx.get('source_text', '')[:200]}...")
                lines.append(f"  Normalized preview: {ctx.get('normalized_text', '')[:200]}...")
        else:
            lines.append("[No output for this stage]")

        replacements = stage.get("replacements")
        if replacements:
            lines.append("")
            lines.append("  Terminology Replacements Applied:")
            for r in replacements:
                lines.append(f"    - {r['term']} → {r['replaced_with']}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Translation Tuning Layer v1 — Risk Intel Translation Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              python3 scripts/translate_risk_text.py < input.txt
              python3 scripts/translate_risk_text.py --file article.txt
              python3 scripts/translate_risk_text.py --file article.txt --output result.json
              python3 scripts/translate_risk_text.py --file article.txt --stage literal
              python3 scripts/translate_risk_text.py --dry-run
        """),
    )
    parser.add_argument(
        "--file", "-f",
        type=str,
        help="Input file path (reads from stdin if not provided)",
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        help="Output file path (writes to stdout if not provided)",
    )
    parser.add_argument(
        "--stage", "-s",
        choices=["all", "literal", "normalized", "interpreted"],
        default="all",
        help="Translation stage to run (default: all)",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Check availability without executing translation",
    )

    args = parser.parse_args()

    # Read input
    if args.file:
        path = Path(args.file)
        if not path.exists():
            print(f"ERROR: File not found: {path}", file=sys.stderr)
            sys.exit(1)
        source_text = path.read_text(encoding="utf-8")
    else:
        source_text = sys.stdin.read()

    if not source_text.strip():
        print("ERROR: No input text provided.", file=sys.stderr)
        sys.exit(1)

    # Run pipeline
    results = run_pipeline(source_text, stages=args.stage, dry_run=args.dry_run)

    # Format output
    output_text = format_output(results, format_type=args.format)

    # Write or print
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_text, encoding="utf-8")
        print(f"Output written to: {out_path}", file=sys.stderr)
    else:
        print(output_text)


if __name__ == "__main__":
    main()
