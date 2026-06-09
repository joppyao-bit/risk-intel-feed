#!/usr/bin/env python3
"""
Import candidates from Agent-produced JSONL files into Risk Intel Editor.

Usage:
  # Import today's file (candidates/import_YYYYMMDD.jsonl)
  python3 scripts/import_candidates.py

  # Import a specific file
  python3 scripts/import_candidates.py candidates/import_20260605.jsonl

  # Dry-run: show what would be imported without writing to DB
  python3 scripts/import_candidates.py --dry-run

  # Import and show verbose details
  python3 scripts/import_candidates.py --verbose
"""

import argparse
import datetime
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import List, Optional

# ─── Paths ───────────────────────────────────────────────────────────────────
SITE_DIR = Path(__file__).resolve().parent.parent
CANDIDATES_DIR = SITE_DIR / "candidates"
DB_PATH = SITE_DIR / "editor" / "editor.db"

# ─── JSONL field spec ────────────────────────────────────────────────────────

REQUIRED_FIELDS = ["title", "source", "source_url"]
OPTIONAL_FIELDS = {
    "source_type": "agent",
    "region": "",
    "published_at": "",
    "collected_at": "",
    "raw_summary": "",
    "relevance_reason": "",
    "source_weight": 1.0,
    "initial_score": 0.0,
    "tags": [],
    "entities": [],
}


def validate_entry(entry: dict, line_num: int) -> list[str]:
    """Validate a single JSONL entry. Returns list of error messages."""
    errors = []
    for field in REQUIRED_FIELDS:
        val = entry.get(field, "")
        if not val or (isinstance(val, str) and not val.strip()):
            errors.append(f"  Line {line_num}: missing required field '{field}'")
    return errors


def normalize_entry(entry: dict) -> dict:
    """Fill defaults for optional fields."""
    result = dict(entry)
    for field, default in OPTIONAL_FIELDS.items():
        if field not in result or result[field] is None:
            result[field] = default
    # Serialize list fields to JSON strings for DB storage
    if isinstance(result.get("region"), list):
        result["region"] = json.dumps(result["region"], ensure_ascii=False)
    if isinstance(result.get("tags"), list):
        result["tags"] = json.dumps(result["tags"], ensure_ascii=False)
    if isinstance(result.get("entities"), list):
        result["entities"] = json.dumps(result["entities"], ensure_ascii=False)
    return result


def find_candidate_files(paths: Optional[List[str]] = None) -> List[Path]:
    """Resolve input files. If no paths given, find today's file in candidates/."""
    if paths:
        files = []
        for p in paths:
            pp = Path(p)
            if not pp.is_absolute():
                pp = SITE_DIR / pp
            if pp.exists() and pp.suffix == ".jsonl":
                files.append(pp)
            else:
                print(f"  ⚠  File not found or not .jsonl: {pp}")
        return files

    # Auto-detect: look for candidates/import_YYYYMMDD.jsonl
    today = datetime.date.today().strftime("%Y%m%d")
    auto = CANDIDATES_DIR / f"import_{today}.jsonl"
    if auto.exists():
        return [auto]

    # Fallback: list all .jsonl files in candidates/ sorted by name desc
    all_files = sorted(CANDIDATES_DIR.glob("import_*.jsonl"), reverse=True)
    if all_files:
        return all_files[:1]  # take most recent

    print(f"  No candidate files found in {CANDIDATES_DIR}/")
    print(f"  Expected: import_YYYYMMDD.jsonl")
    return []


def get_existing_source_urls(conn) -> set:
    """Get set of all non-empty source_urls in candidates table."""
    rows = conn.execute(
        "SELECT source_url FROM candidates WHERE source_url != ''"
    ).fetchall()
    return set(r["source_url"] for r in rows)


def get_existing_titles(conn) -> list[str]:
    """Get all existing titles for fuzzy matching."""
    rows = conn.execute("SELECT title FROM candidates").fetchall()
    return [r["title"].strip().lower() for r in rows]


def is_duplicate_title(new_title: str, existing_titles: list[str]) -> bool:
    """Simple title dedup: check if normalized title is >60% similar to any existing."""
    new_lower = new_title.strip().lower()
    new_words = set(new_lower.split())

    for old_lower in existing_titles:
        # Exact match
        if new_lower == old_lower:
            return True
        # High word overlap
        old_words = set(old_lower.split())
        if len(new_words) > 2 and len(old_words) > 2:
            intersection = new_words & old_words
            min_len = min(len(new_words), len(old_words))
            if min_len > 0 and len(intersection) / min_len >= 0.6:
                return True
    return False


def import_entries(entries: list[dict], conn, dry_run: bool = False) -> dict:
    """Import entries into candidates table. Returns stats dict."""
    stats = {"inserted": 0, "skipped_url": 0, "skipped_title": 0, "errors": 0}

    existing_urls = get_existing_source_urls(conn)
    existing_titles = get_existing_titles(conn)

    for entry in entries:
        norm = normalize_entry(entry)
        title = norm["title"].strip()
        source_url = norm.get("source_url", "").strip()
        category = _auto_category(title + " " + norm.get("raw_summary", ""))

        # Dedup by source_url (exact)
        if source_url and source_url in existing_urls:
            if not dry_run:
                print(f"  ⏭  Skipped (duplicate URL): {title[:60]}")
            stats["skipped_url"] += 1
            continue

        # Dedup by title (fuzzy)
        if is_duplicate_title(title, existing_titles):
            if not dry_run:
                print(f"  ⏭  Skipped (duplicate title): {title[:60]}")
            stats["skipped_title"] += 1
            continue

        # Map raw_summary → raw_text for Editor compatibility
        raw_text = norm.get("raw_summary", "").strip() or title

        if dry_run:
            print(f"  → Would import: {title[:70]}")
            print(f"    source={norm.get('source')}, "
                  f"url={source_url[:50] if source_url else '(none)'}, "
                  f"score={norm.get('initial_score')}, "
                  f"weight={norm.get('source_weight')}")
            stats["inserted"] += 1
            continue

        # Insert into candidates table with all agent metadata
        conn.execute(
            """INSERT INTO candidates
               (title, source_url, source_name, category, raw_text, status,
                source_type, region, tags, initial_score, source_weight,
                relevance_reason, published_at, collected_at, entities)
               VALUES (?, ?, ?, ?, ?, 'candidate',
                       ?, ?, ?, ?, ?,
                       ?, ?, ?, ?)""",
            (
                title,
                source_url,
                norm.get("source", "agent"),
                category,
                raw_text,
                norm.get("source_type", "agent"),
                norm.get("region", ""),
                norm.get("tags", "[]"),
                norm.get("initial_score", 0.0),
                norm.get("source_weight", 1.0),
                norm.get("relevance_reason", ""),
                norm.get("published_at", ""),
                norm.get("collected_at", ""),
                norm.get("entities", "[]"),
            ),
        )
        existing_titles.append(title.lower())
        if source_url:
            existing_urls.add(source_url)
        print(f"  ✅ Imported: {title[:70]}")
        stats["inserted"] += 1

    return stats


def _auto_category(text: str) -> str:
    """Minimal category heuristic for imported entries."""
    t = text.lower()
    if any(w in t for w in ["stablecoin", "usdt", "usdc", "储备", "reserve"]):
        return "stablecoin"
    if any(w in t for w in ["card", "chargeback", "acquiring", "visa", "mastercard"]):
        return "card"
    if any(w in t for w in ["cross-border", "跨境", "remittance", "汇款"]):
        return "crossborder"
    if any(w in t for w in ["msb", "mso", "license", "牌照"]):
        return "msb"
    if any(w in t for w in ["kyb", "onboarding", "due diligence", "尽调"]):
        return "kyb"
    if any(w in t for w in ["aml", "fatf", "sanctions", "travel-rule"]):
        return "aml"
    return "other"


def read_jsonl(filepath: Path) -> tuple[list[dict], list[str]]:
    """Read and parse a JSONL file. Returns (entries, global_errors)."""
    entries = []
    errors = []
    try:
        text = filepath.read_text(encoding="utf-8")
    except Exception as e:
        return [], [f"  ❌ Cannot read {filepath}: {e}"]

    for i, line in enumerate(text.strip().split("\n"), 1):
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"  ❌ Line {i}: JSON parse error — {e}")
            continue

        validation_errors = validate_entry(entry, i)
        if validation_errors:
            errors.extend(validation_errors)
            continue

        entries.append(entry)

    return entries, errors


def main():
    parser = argparse.ArgumentParser(
        description="Import Agent-produced JSONL candidates into Risk Intel Editor",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("files", nargs="*", help="JSONL file(s) to import")
    parser.add_argument("--dry-run", action="store_true", help="Validate only, do not write to DB")
    parser.add_argument("--verbose", action="store_true", help="Show detailed progress")
    args = parser.parse_args()

    # ── Step 1: Find candidate files ──────────────────────────────────────
    print("=" * 60)
    print("Risk Intel Editor — Agent Candidate Importer")
    print(f"  Candidates dir: {CANDIDATES_DIR}")
    print(f"  DB path:        {DB_PATH}")
    if args.dry_run:
        print("  Mode:           DRY RUN (no DB writes)")
    print("=" * 60)

    files = find_candidate_files(args.files)
    if not files:
        print("\nNo candidate files to process. Exiting.")
        sys.exit(1)

    print(f"\nFound {len(files)} candidate file(s):")
    for f in files:
        size = f.stat().st_size
        print(f"  {f.name} ({size} bytes)")

    # ── Step 2: Read and validate all entries ─────────────────────────────
    all_entries = []
    all_errors = []
    for f in files:
        print(f"\nReading: {f.name}")
        entries, errors = read_jsonl(f)
        all_entries.extend(entries)
        all_errors.extend(errors)

    if all_errors:
        print(f"\n⚠  Validation errors ({len(all_errors)}):")
        for err in all_errors:
            print(err)

    if not all_entries:
        print("\nNo valid entries to import. Exiting.")
        sys.exit(1)

    print(f"\nValid entries: {len(all_entries)}")

    # ── Step 3: Connect to DB and import ──────────────────────────────────
    if not DB_PATH.exists():
        print(f"\n❌ Database not found at {DB_PATH}")
        print("   Start the Editor at least once to initialize the database.")
        sys.exit(1)

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    try:
        stats = import_entries(all_entries, conn, dry_run=args.dry_run)

        if not args.dry_run:
            conn.commit()

        # ── Step 4: Summary ───────────────────────────────────────────────
        print(f"\n{'─' * 40}")
        print(f"Summary:")
        print(f"  Inserted:          {stats['inserted']}")
        print(f"  Skipped (URL dup): {stats['skipped_url']}")
        print(f"  Skipped (title):   {stats['skipped_title']}")
        print(f"  Errors:            {stats['errors']}")

        if not args.dry_run and stats['inserted'] > 0:
            print(f"\n  ✅ {stats['inserted']} candidate(s) added to Editor Pool.")
            print(f"     → Open http://127.0.0.1:5001/editor/candidates/ to review.")
        elif args.dry_run and stats['inserted'] > 0:
            print(f"\n  DRY RUN: {stats['inserted']} candidate(s) would be imported.")
            print("  Run without --dry-run to execute.")
        else:
            print("\n  No new candidates to import.")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
