#!/usr/bin/env python3
"""
Risk Intel CLI — Local command-line interface to Risk Intel Editor.

Supports status, import, list, show, review, publish, export, weekly,
daily, wizard, operator, extract, knowledge, intelligence, validate,
metrics, report, format-wechat, and format-xhs. No browser needed.
Direct sqlite3 access to editor.db.

Usage:
  python3 scripts/ri.py status
  python3 scripts/ri.py import [file] [--dry-run]
  python3 scripts/ri.py list [--status STATUS] [--category CAT] [--limit N]
  python3 scripts/ri.py show <id>
  python3 scripts/ri.py review <id>
  python3 scripts/ri.py publish <id> [--dry-run]
  python3 scripts/ri.py export <id> {wechat|moments|agent|all}
  python3 scripts/ri.py weekly [--limit N]
  python3 scripts/ri.py daily [--limit N]
  python3 scripts/ri.py wizard
  python3 scripts/ri.py operator
  python3 scripts/ri.py extract <candidate_id> [--dry-run]
  python3 scripts/ri.py extract-all --from <jsonl> [--dry-run]
  python3 scripts/ri.py knowledge-list
  python3 scripts/ri.py knowledge-show <event_id_or_filename>
  python3 scripts/ri.py knowledge-llm <candidate_id> [--prompt-only]
  python3 scripts/ri.py knowledge-apply <candidate_id> <llm_output> [--dry-run]
  python3 scripts/ri.py knowledge-diff <event_a> [event_b]
  python3 scripts/ri.py intelligence <event_id> [--format FMT]
  python3 scripts/ri.py intelligence-weekly [--limit N]
  python3 scripts/ri.py intelligence-show <id> [--verbose]
  python3 scripts/ri.py intelligence-export <id> <format>
  python3 scripts/ri.py validate [--batch]
  python3 scripts/ri.py metrics [--category CAT] [--json]
  python3 scripts/ri.py report [--month YYYY-MM]
  python3 scripts/ri.py format-wechat <markdown_file> [--output-dir <dir>]
  python3 scripts/ri.py format-xhs <markdown_file> [--output-dir <dir>]
"""

import argparse
import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

# ─── Paths ───────────────────────────────────────────────────────────────────
SITE_DIR = Path(__file__).resolve().parent.parent
EDITOR_DIR = SITE_DIR / "editor"
DB_PATH = EDITOR_DIR / "editor.db"
POSTS_DIR = SITE_DIR / "posts"
OUTPUTS_DIR = SITE_DIR / "outputs"
CANDIDATES_DIR = SITE_DIR / "candidates"
BUILD_SCRIPT = SITE_DIR / "scripts" / "build_site.py"
IMPORT_SCRIPT = SITE_DIR / "scripts" / "import_candidates.py"
VISUALS_SCRIPT = SITE_DIR / "scripts" / "generate_visuals.py"
FORMAT_WECHAT_SCRIPT = SITE_DIR / "scripts" / "format_wechat.py"
FORMAT_XHS_SCRIPT = SITE_DIR / "scripts" / "format_xiaohongshu.py"


# ─── DB helpers ──────────────────────────────────────────────────────────────

def get_db():
    """Open a read-only DB connection with row_factory set."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def get_candidate(conn, candidate_id: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM candidates WHERE id=?", (candidate_id,)
    ).fetchone()


def get_analysis(conn, candidate_id: int) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM analyses WHERE candidate_id=? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,),
    ).fetchone()


def get_review(conn, candidate_id: int, verdict: str = "accept") -> Optional[sqlite3.Row]:
    if verdict:
        return conn.execute(
            "SELECT * FROM reviews WHERE candidate_id=? AND human_verdict=? ORDER BY created_at DESC LIMIT 1",
            (candidate_id, verdict),
        ).fetchone()
    return conn.execute(
        "SELECT * FROM reviews WHERE candidate_id=? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,),
    ).fetchone()


def get_status_logs(conn, candidate_id: int) -> List[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM status_logs WHERE candidate_id=? ORDER BY created_at ASC",
        (candidate_id,),
    ).fetchall()


# ─── Config ──────────────────────────────────────────────────────────────────

THRESHOLD_DEFAULTS = {
    "default_limit": 10,
    "min_total_score": 25,
    "china_relevance_min": 5,
    "channel_defaults": "\u5168\u90e8",
    "channel_thresholds": {
        "\u516c\u4f17\u53f7": {"total": 38, "China Relevance": 7, "Discussion Value": 7},
        "\u5468\u62a5": {"total": 32, "Source Credibility": 7},
        "\u77e5\u8bc6\u5e93": {"total": 25, "Source Credibility": 6},
        "\u670b\u53cb\u5708": {"total": 36, "Discussion Value": 8, "Business Impact": 7},
    },
    "ignore_rules": {
        "total_below": 25,
        "china_relevance_max": 4,
        "industry_impact_max": 5,
    },
}


def load_thresholds() -> dict:
    """Load editorial thresholds from config/editorial_thresholds.json.

    Falls back to hardcoded defaults if file missing or unreadable.
    Returns a merged dict so config overrides specific keys but keeps defaults.
    """
    config_path = SITE_DIR / "config" / "editorial_thresholds.json"
    result = dict(THRESHOLD_DEFAULTS)
    if not config_path.exists():
        return result
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        # Top-level overrides
        for k in ("default_limit", "min_total_score", "china_relevance_min", "channel_defaults"):
            if k in cfg:
                result[k] = cfg[k]
        # Channel thresholds (merge per-channel)
        if "channel_thresholds" in cfg:
            for ch, vals in cfg["channel_thresholds"].items():
                if ch in result["channel_thresholds"]:
                    result["channel_thresholds"][ch].update(vals)
                else:
                    result["channel_thresholds"][ch] = vals
        # Ignore rules
        if "ignore_rules" in cfg:
            result["ignore_rules"].update(cfg["ignore_rules"])
    except Exception:
        pass
    return result


# ─── Pretty printing ─────────────────────────────────────────────────────────

def _print_row(header: str, value: str, indent: int = 0):
    pad = "  " * indent
    if value:
        print(f"{pad}\033[90m{header}:\033[0m {value}")
    else:
        print(f"{pad}\033[90m{header}:\033[0m \033[3m(none)\033[0m")


def _print_json_list(raw: str, label: str):
    """Pretty-print a JSON list field (tags, entities, region)."""
    if not raw:
        _print_row(label, "")
        return
    try:
        items = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(items, list) and items:
            joined = ", ".join(str(x.get("name", x)) if isinstance(x, dict) else str(x) for x in items)
            _print_row(label, joined)
        elif items:
            _print_row(label, str(items))
        else:
            _print_row(label, "")
    except (json.JSONDecodeError, TypeError):
        _print_row(label, str(raw)[:80])


def _status_emoji(status: str) -> str:
    emojis = {
        "candidate": "📥", "analyzed": "🔍", "reviewed": "✏️",
        "published": "✅", "rejected": "❌", "new": "🆕",
    }
    return emojis.get(status, "📄")


def _risk_color(level: str) -> str:
    colors = {"high": "\033[91m", "medium": "\033[93m", "low": "\033[92m"}
    return colors.get(level, "\033[0m")


# ─── Commands ────────────────────────────────────────────────────────────────

def cmd_status(args):
    """Show DB health + counts by status + recent ops."""
    if not DB_PATH.exists():
        print(f"\033[91m✗ Database not found at {DB_PATH}\033[0m")
        print("  Start the Editor at least once to initialize.")
        sys.exit(1)

    db_size = DB_PATH.stat().st_size
    print(f"\033[1mRisk Intel Editor — Status\033[0m")
    print(f"  DB:   {DB_PATH}")
    print(f"  Size: {db_size / 1024:.1f} KB\n")

    conn = get_db()
    try:
        # Counts by status
        print("\033[1mCandidate Counts:\033[0m")
        for s in ("candidate", "analyzed", "reviewed", "published", "rejected"):
            row = conn.execute(
                "SELECT COUNT(*) as c FROM candidates WHERE status=?", (s,)
            ).fetchone()
            count = row["c"] if row else 0
            emoji = _status_emoji(s)
            bar = "█" * min(count, 20) if count > 0 else ""
            print(f"  {emoji} {s:12s}  {count:3d}  {bar}")

        total = conn.execute("SELECT COUNT(*) as c FROM candidates").fetchone()["c"]
        print(f"  {'─' * 24}")
        print(f"  TOTAL{' ' * 8}  {total:3d}")

        # Recent activity
        print(f"\n\033[1mRecent Activity (status_logs, last 7):\033[0m")
        rows = conn.execute(
            "SELECT sl.*, c.title FROM status_logs sl "
            "LEFT JOIN candidates c ON c.id = sl.candidate_id "
            "ORDER BY sl.created_at DESC LIMIT 7"
        ).fetchall()
        for r in rows:
            ts = r["created_at"][:19] if r["created_at"] else ""
            title = (r["title"] or "")[:70] if r["title"] else f"candidate #{r['candidate_id']}"
            arrow = f"{_status_emoji(r['from_status'])} → {_status_emoji(r['to_status'])}"
            print(f"  [{ts}] #{r['candidate_id']} {arrow}  {title}")

    finally:
        conn.close()


def cmd_import(args):
    """Import candidates from JSONL (subprocess to import_candidates.py)."""
    if not IMPORT_SCRIPT.exists():
        print(f"\033[91mImport script not found: {IMPORT_SCRIPT}\033[0m")
        sys.exit(1)

    cmd = [sys.executable, str(IMPORT_SCRIPT)]
    if args.files:
        cmd.extend(args.files)
    if args.dry_run:
        cmd.append("--dry-run")

    print(f"\033[90m$ {' '.join(cmd)}\033[0m\n")
    result = subprocess.run(cmd, cwd=str(SITE_DIR))
    sys.exit(result.returncode)


def cmd_list(args):
    """List candidates in formatted table."""
    conn = get_db()
    try:
        where_clauses = []
        params = []
        if args.status:
            where_clauses.append("c.status = ?")
            params.append(args.status)
        if args.category:
            where_clauses.append("c.category = ?")
            params.append(args.category)

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        rows = conn.execute(
            f"SELECT c.*, a.ai_summary, a.ai_risk_level "
            f"FROM candidates c "
            f"LEFT JOIN analyses a ON a.candidate_id = c.id "
            f"  AND a.id = (SELECT MAX(id) FROM analyses WHERE candidate_id = c.id) "
            f"{where_sql} "
            f"ORDER BY c.created_at DESC LIMIT ?",
            params + [args.limit],
        ).fetchall()

        if not rows:
            print("No candidates found.")
            return

        # Header
        print(f"{'ID':>4} {'Status':<11} {'Category':<13} {'Score':<6} {'Title':<50} {'Date':<12}")
        print(f"{'─' * 4} {'─' * 11} {'─' * 13} {'─' * 6} {'─' * 50} {'─' * 12}")

        for r in rows:
            status_emoji = _status_emoji(r["status"])
            score = r["initial_score"] if r["initial_score"] else 0
            date = (r["created_at"] or "")[:10]
            title = (r["title"] or "")[:50]
            print(f"{r['id']:>4} {status_emoji} {r['status']:<9} {r['category']:<13} {score:<6.1f} {title:<50} {date:<12}")

        print(f"\n{len(rows)} row(s)")

    finally:
        conn.close()


def cmd_show(args):
    """Show full candidate details."""
    conn = get_db()
    try:
        c = get_candidate(conn, args.candidate_id)
        if not c:
            print(f"\033[91mCandidate #{args.candidate_id} not found.\033[0m")
            sys.exit(1)

        c_dict = dict(c)
        print(f"\033[1mCandidate #{c['id']}: {c['title']}\033[0m")
        print(f"  {'═' * 60}")

        _print_row("Status", f"{_status_emoji(c['status'])} {c['status']}")
        _print_row("Category", c_dict.get("category", ""))
        _print_row("Source", c_dict.get("source_name", ""))
        _print_row("Source URL", c_dict.get("source_url", ""))
        _print_row("Source Type", c_dict.get("source_type", ""))
        _print_row("Published At", c_dict.get("published_at", ""))
        _print_row("Collected At", c_dict.get("collected_at", ""))
        _print_row("Initial Score", str(c_dict.get("initial_score", 0)))
        _print_row("Source Weight", str(c_dict.get("source_weight", 1.0)))
        _print_row("Relevance Reason", c_dict.get("relevance_reason", ""))
        _print_json_list(c_dict.get("region", ""), "Region")
        _print_json_list(c_dict.get("tags", ""), "Tags")
        _print_json_list(c_dict.get("entities", ""), "Entities")
        _print_row("Created At", c_dict.get("created_at", ""))
        _print_row("Updated At", c_dict.get("updated_at", ""))

        print(f"\n\033[1mRaw Text:\033[0m")
        print(f"  {c_dict['raw_text'][:500]}" if c_dict.get("raw_text") else "  \033[3m(empty)\033[0m")

        # Analysis
        analysis = get_analysis(conn, args.candidate_id)
        if analysis:
            a_dict = dict(analysis)
            print(f"\n\033[1mAnalysis (id={a_dict['id']}, model={a_dict.get('model_used', '?')}):\033[0m")
            _print_row("Summary", a_dict.get("ai_summary", ""))
            _print_row("Risk Level", a_dict.get("ai_risk_level", ""))
            _print_row("Category", a_dict.get("ai_category", ""))
            items_raw = a_dict.get("ai_items_json", "[]")
            try:
                items = json.loads(items_raw) if items_raw else []
                if items:
                    print(f"  Items ({len(items)}):")
                    for it in items[:5]:
                        label = it.get("risk_label", "")
                        lvl = it.get("risk_level", "")
                        summary = it.get("summary", "")[:80]
                        print(f"    - [{lvl}] {label}: {summary}")
            except json.JSONDecodeError:
                pass
        else:
            print(f"\n\033[3mNo AI analysis.\033[0m")

        # Review
        rev = get_review(conn, args.candidate_id, verdict=None)
        if rev:
            rev_dict = dict(rev)
            print(f"\n\033[1mReview (id={rev_dict['id']}):\033[0m")
            _print_row("Verdict", rev_dict.get("human_verdict", ""))
            _print_row("Notes", rev_dict.get("human_notes", ""))
        else:
            print(f"\n\033[3mNo review.\033[0m")

        # Status logs
        logs = get_status_logs(conn, args.candidate_id)
        if logs:
            print(f"\n\033[1mStatus History:\033[0m")
            for log in logs:
                log_dict = dict(log)
                ts = log_dict.get("created_at", "")[:19]
                note = f" — {log_dict.get('note', '')[:80]}" if log_dict.get("note") else ""
                print(f"  [{ts}] {_status_emoji(log_dict.get('from_status', ''))} "
                      f"→ {_status_emoji(log_dict.get('to_status', ''))}{note}")

    finally:
        conn.close()


def _estimate_relevance_scores(c: dict, analysis: Optional[dict]) -> dict:
    """Heuristic estimation of 5-dimension Relevance Scores from available data.

    Returns dict with 5 dimension scores (0-10) and total.
    These are ESTIMATES — not a substitute for human review.
    """
    text = (c.get("raw_text") or "") + " " + (c.get("title") or "") + " " + (c.get("relevance_reason") or "")
    t = text.lower()
    category = c.get("category", "")
    source_type = c.get("source_type", "")
    source_name = c.get("source_name", "")
    initial_score = c.get("initial_score", 0) or 0
    source_weight = c.get("source_weight", 1.0) or 1.0

    # --- Source Credibility (0-10) ---
    sc = 5
    if source_type == "regulatory_website" or source_name in ("OFAC", "FinCEN", "MAS", "RBI", "NYDFS"):
        sc = 10
    elif source_type == "card_network" or source_name in ("Visa", "Mastercard"):
        sc = 9
    elif source_type in ("news", "media"):
        sc = 6
    elif source_type == "agent":
        sc = 5
    sc = min(10, max(1, int(sc * source_weight)))

    # --- Industry Impact (0-10) ---
    ii = 5
    if any(w in t for w in ["sanctions", "sdn", "ofac", "制裁", "罚款", "fine", "penalty"]):
        ii = 9
    elif any(w in t for w in ["nprm", "proposed rule", "proposal", "consultation", "框架"]):
        ii = 7
    elif any(w in t for w in ["threshold", "bps", "费率", "合规", "compliance"]):
        ii = 6
    elif any(w in t for w in ["mou", "guidance", "update", "更新"]):
        ii = 4
    # Boost by initial_score
    if initial_score >= 9:
        ii = max(ii, 9)
    elif initial_score >= 8:
        ii = max(ii, 7)
    ii = min(10, max(1, ii))

    # --- China Relevance (0-10) ---
    cr = 5
    if any(w in t for w in ["中国", "china", "人民币", "cny", "跨境", "香港", "hkma",
                            "hong kong", "wei", "支付宝", "微信"]):
        cr = 8
    elif any(w in t for w in ["rbi", "india", "印度", "mas", "singapore", "新加坡",
                               "asean", "东南亚"]):
        cr = 7  # Important China trade partner markets
    elif any(w in t for w in ["us", "united states", "美国", "eu", "europe", "欧洲"]):
        cr = 5  # Global rules China must follow
    elif "iran" in t or "伊朗" in t:
        cr = 6  # Secondary sanctions risk for Chinese MSBs
    cr = min(10, max(1, cr))

    # --- Business Impact (0-10) — requires action? ---
    bi = 4
    if any(w in t for w in ["必须", "must", "立即", "需要", "required", "deadline",
                             "implement", "update", "审查", "筛查"]):
        bi = 8
    elif any(w in t for w in ["should", "recommend", "建议", "consider", "评估"]):
        bi = 6
    elif any(w in t for w in ["值得关注", "值得了解", "noteworthy"]):
        bi = 5
    # Boost for sanctions + screening related
    if "sanctions" in t or "screening" in t or "sdn" in t:
        bi = max(bi, 8)
    bi = min(10, max(1, bi))

    # --- Discussion Value (0-10) ---
    dv = 4
    if any(w in t for w in ["landmark", "groundbreaking", "significant", "historic",
                             "首次", "重大", "根本性", "重塑"]):
        dv = 8
    elif any(w in t for w in ["new", "propose", "proposed", "改革", "开放", "重要"]):
        dv = 7
    elif any(w in t for w in ["update", "修订", "调整"]):
        dv = 5
    dv = min(10, max(1, dv))

    total = sc + ii + cr + bi + dv

    return {
        "Source Credibility": sc,
        "Industry Impact": ii,
        "China Relevance": cr,
        "Business Impact": bi,
        "Discussion Value": dv,
        "total": total,
    }


def _channel_recommendation(scores: dict, category: str,
                            thresholds: Optional[dict] = None) -> dict:
    """Apply Editorial Framework v1 channel thresholds with config support.

    Args:
        scores: 5-dimension scores dict from _estimate_relevance_scores.
        category: Candidate category string (unused, kept for API compat).
        thresholds: Optional — channel_thresholds sub-dict, full config dict
                    from load_thresholds(), or None for defaults.
    """
    if thresholds is None:
        cfg = load_thresholds()
        ch_thresholds = cfg["channel_thresholds"]
        ignore_rules = cfg["ignore_rules"]
    elif "channel_thresholds" in thresholds:
        ch_thresholds = thresholds["channel_thresholds"]
        ignore_rules = thresholds.get("ignore_rules",
                                      THRESHOLD_DEFAULTS["ignore_rules"])
    else:
        ch_thresholds = thresholds
        ignore_rules = THRESHOLD_DEFAULTS["ignore_rules"]

    sc = scores["Source Credibility"]
    ii = scores["Industry Impact"]
    cr = scores["China Relevance"]
    bi = scores["Business Impact"]
    dv = scores["Discussion Value"]
    total = scores["total"]

    channels = {}

    channels = _channel_recommendation_body(total, sc, cr, dv, bi, ii, ch_thresholds, ignore_rules)
    return channels


def _channel_recommendation_body(total, sc, cr, dv, bi, ii,
                                 ch_thresholds, ignore_rules):
    """Build channel recommendation dict from scores and thresholds."""
    def _t(ch_name, key, default):
        return ch_thresholds.get(ch_name, {}).get(key, default)

    channels = {}

    # A. 公众号长文
    wt = _t("\u516c\u4f17\u53f7", "total", 38)
    wcr = _t("\u516c\u4f17\u53f7", "China Relevance", 7)
    wdv = _t("\u516c\u4f17\u53f7", "Discussion Value", 7)
    wechat_ok = total >= wt and cr >= wcr and dv >= wdv
    channels["\u516c\u4f17\u53f7"] = {
        "pass": wechat_ok,
        "reason": f"total={total}>={wt}, CR={cr}>={wcr}, DV={dv}>={wdv}" if wechat_ok
                  else _fmt_fail("公众号", total, wt, ("CR", cr, wcr), ("DV", dv, wdv)),
    }

    # B. 周报
    wkt = _t("\u5468\u62a5", "total", 32)
    wsc = _t("\u5468\u62a5", "Source Credibility", 7)
    weekly_ok = total >= wkt and sc >= wsc
    channels["\u5468\u62a5"] = {
        "pass": weekly_ok,
        "reason": f"total={total}>={wkt}, SC={sc}>={wsc}" if weekly_ok
                  else _fmt_fail("周报", total, wkt, ("SC", sc, wsc)),
    }

    # C. 知识库
    kbt = _t("\u77e5\u8bc6\u5e93", "total", 25)
    ksc = _t("\u77e5\u8bc6\u5e93", "Source Credibility", 6)
    kb_ok = total >= kbt and sc >= ksc
    channels["\u77e5\u8bc6\u5e93"] = {
        "pass": kb_ok,
        "reason": f"total={total}>={kbt}, SC={sc}>={ksc}" if kb_ok
                  else _fmt_fail("知识库", total, kbt, ("SC", sc, ksc)),
    }

    # D. 朋友圈
    mt = _t("\u670b\u53cb\u5708", "total", 36)
    mdv = _t("\u670b\u53cb\u5708", "Discussion Value", 8)
    mbi = _t("\u670b\u53cb\u5708", "Business Impact", 7)
    moments_ok = total >= mt and dv >= mdv and bi >= mbi
    channels["\u670b\u53cb\u5708"] = {
        "pass": moments_ok,
        "reason": f"total={total}>={mt}, DV={dv}>={mdv}, BI={bi}>={mbi}" if moments_ok
                  else _fmt_fail("朋友圈", total, mt, ("DV", dv, mdv), ("BI", bi, mbi)),
    }

    # E. 忽略
    ign_t = ignore_rules.get("total_below", 25)
    ign_cr = ignore_rules.get("china_relevance_max", 4)
    ign_ii = ignore_rules.get("industry_impact_max", 5)
    ignore = total < ign_t or (cr <= ign_cr and ii <= ign_ii)
    channels["\u5ffd\u7565"] = {
        "pass": ignore,
        "reason": f"total={total}<{ign_t} \u6216 (CR={cr}\u2264{ign_cr} \u4e14 II={ii}\u2264{ign_ii})" if ignore
                  else "\u4e0d\u6ee1\u8db3\u5ffd\u7565\u6761\u4ef6",
    }

    return channels


def _fmt_fail(name: str, total: float, t_total: float, *pairs) -> str:
    """Build a fail reason string like 'total=30<38, CR=5<7'."""
    parts = [f"total={total}{'<' if total < t_total else '>='}{t_total}"]
    for dim_name, actual, threshold in pairs:
        op = ">=" if actual >= threshold else "<"
        parts.append(f"{dim_name}={actual}{op}{threshold}")
    return ", ".join(parts)


def cmd_review(args):
    """Non-interactive editorial recommendations for a candidate."""
    conn = get_db()
    try:
        c = get_candidate(conn, args.candidate_id)
        if not c:
            print(f"\033[91mCandidate #{args.candidate_id} not found.\033[0m")
            sys.exit(1)

        analysis = get_analysis(conn, args.candidate_id)
        c_dict = dict(c)

        print(f"\033[1mEditorial Review — Candidate #{c['id']}\033[0m")
        print(f"  {'═' * 60}")
        print(f"  \033[1m{c['title']}\033[0m")
        print(f"  Category: {c['category']}  |  Status: {c['status']}")
        if analysis:
            print(f"  AI Summary: {(analysis['ai_summary'] or '')[:200]}")
        print()

        # Estimate relevance scores
        scores = _estimate_relevance_scores(c_dict, analysis)
        print(f"\033[1mEstimated Relevance Scores (heuristic):\033[0m")
        print(f"  {'Dimension':<22} {'Score':>4}")
        print(f"  {'─' * 28}")
        for dim in ["Source Credibility", "Industry Impact", "China Relevance",
                     "Business Impact", "Discussion Value"]:
            bar = "█" * scores[dim]
            print(f"  {dim:<22} {scores[dim]:>3}  {bar}")
        print(f"  {'─' * 28}")
        print(f"  {'TOTAL':<22} \033[1m{scores['total']:>3}/50\033[0m")
        print(f"  \033[90m(Estimates based on keywords + metadata, not a substitute for human review)\033[0m")

        # Channel recommendations
        channels = _channel_recommendation(scores, c_dict.get("category", ""))
        print(f"\n\033[1mChannel Recommendations (Editorial Framework v1):\033[0m")

        # Column assignment
        column = _guess_column(c_dict)
        print(f"  \033[1mColumn:\033[0m {column}")

        for ch, info in channels.items():
            icon = "\033[92m✓\033[0m" if info["pass"] else "\033[91m✗\033[0m"
            if ch == "忽略" and not info["pass"]:
                continue
            print(f"  {icon} {ch:<8}  {info['reason']}")

        # Readability score check
        body = c_dict.get("raw_text", "") or c_dict.get("title", "")
        char_count = len(body)
        print(f"\n  Content length: ~{char_count} chars"
              f"{' (适合公众号长文)' if 600 <= char_count <= 2000 else ''}"
              f"{' (偏短，公众号需扩展)' if char_count < 600 else ''}"
              f"{' (偏长，公众号需精简)' if char_count > 2000 else ''}")

        # Recommended action
        print(f"\n\033[1mRecommended Action:\033[0m")
        if channels["公众号"]["pass"]:
            print(f"  → 适合公众号长文（需人工确认 China Relevance 和内容深度）")
        elif channels["周报"]["pass"]:
            print(f"  → 适合周报收录")
        elif channels["知识库"]["pass"]:
            print(f"  → 适合知识库归档")
        elif channels["朋友圈"]["pass"]:
            print(f"  → 适合朋友圈短帖")
        else:
            print(f"  → \033[91m建议忽略（低于所有渠道的最低收录标准）\033[0m")

        if channels["公众号"]["pass"] and (scores["China Relevance"] == 7 or scores["Discussion Value"] < 8):
            print(f"  ⚠  文章处于边界条件，建议人工判断是否降级到周报")
        if c_dict.get("published_at", ""):
            print(f"  📅 发布日：{c_dict['published_at']} — 注意时效性")

    finally:
        conn.close()


def _guess_column(c: dict) -> str:
    """Maps category + keywords to Editorial Framework column."""
    cat = c.get("category", "")
    t = (c.get("title", "") + " " + (c.get("raw_text", "") or "")).lower()

    column_map = {
        "stablecoin": "稳定币与结算",
        "card": "支付运营",
        "crossborder": "监管信号",
        "msb": "监管信号",
        "kyb": "KYB/AML 实践",
        "aml": "KYB/AML 实践",
    }
    if cat in column_map:
        return column_map[cat]

    if any(w in t for w in ["sanctions", "ofac", "fincen", "执法", "罚款", "处罚"]):
        return "执法观察"
    if any(w in t for w in ["mas", "rbi", "hkma", "监管", "regulatory"]):
        return "监管信号"
    return "其他"


def cmd_publish(args):
    """Publish a candidate (safe encapsulation of app.py publish logic)."""
    if not DB_PATH.exists():
        print(f"\033[91mDatabase not found at {DB_PATH}\033[0m")
        sys.exit(1)

    conn = get_db()
    conn.execute("PRAGMA journal_mode=WAL")  # Allow concurrent reads
    try:
        c = get_candidate(conn, args.candidate_id)
        if not c:
            print(f"\033[91mCandidate #{args.candidate_id} not found.\033[0m")
            sys.exit(1)

        review = get_review(conn, args.candidate_id, verdict="accept")
        if not review:
            print(f"\033[91mCannot publish: no accepted review found for candidate #{args.candidate_id}.\033[0m")
            print("  Use the Web Editor to create an accepted review first.")
            sys.exit(1)

        analysis = get_analysis(conn, args.candidate_id)

        # Build post data (same as app.py publish route)
        title = review["edited_title"] or c["title"]
        body = review["edited_body"] or c["raw_text"] or c["title"]
        try:
            items = json.loads(review["edited_items_json"]) if review["edited_items_json"] else []
        except json.JSONDecodeError:
            items = []

        now = datetime.datetime.now()
        slug = now.strftime("%Y-%m-%d-%H%M%S") + "-risk-post"

        topics = list(set(
            it.get("tags", [None])[0] if it.get("tags") else "risk" for it in items
        )) if items else ["risk"]

        post_json = {
            "title": title,
            "body": body,
            "date": now.strftime("%Y-%m-%d"),
            "topics": topics,
            "items": items,
            "source": "editor",
        }

        # Markdown body
        md_body_lines = [f"# {title}", "", body, ""]
        if items:
            md_body_lines.append("---")
            md_body_lines.append("### Risk Items")
            for it in items:
                level_icon = {"high": "\U0001f534", "medium": "\U0001f7e1", "low": "\U0001f7e2"}.get(
                    it.get("risk_level", ""), "\u26aa"
                )
                md_body_lines.append(
                    f"- {level_icon} **{it.get('risk_label', 'risk')}** ({it.get('risk_level', '')}): "
                    f"{it.get('summary', '')}"
                )
                for ev in it.get("evidence", []):
                    md_body_lines.append(f"  - {ev}")
        md_body_lines.append("")
        md_body_lines.append("---")
        md_body_lines.append(f"*Published: {now.strftime('%Y-%m-%d %H:%M')} | Source: Risk Intel CLI*")

        if args.dry_run:
            print(f"\033[1mDRY RUN — Would publish candidate #{args.candidate_id}\033[0m")
            print(f"  Title: {title[:80]}")
            print(f"  Slug:  {slug}")
            print(f"  Items: {len(items)}")
            print(f"  JSON:  {POSTS_DIR / (slug + '.json')}")
            print(f"  MD:    {POSTS_DIR / (slug + '.md')}")
            print(f"  Multi-channel output:  {OUTPUTS_DIR / slug}/")
            print(f"\n  \033[90mRun without --dry-run to execute.\033[0m")
            return

        # Write post files
        json_path = POSTS_DIR / f"{slug}.json"
        md_path = POSTS_DIR / f"{slug}.md"
        POSTS_DIR.mkdir(parents=True, exist_ok=True)

        try:
            json_path.write_text(
                json.dumps(post_json, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            md_path.write_text("\n".join(md_body_lines) + "\n", encoding="utf-8")
            print(f"  \u2705 Post files written: {slug}")
        except Exception as e:
            print(f"  \u274c Failed to write post files: {e}")
            sys.exit(1)

        # Run build_site.py
        if BUILD_SCRIPT.exists():
            try:
                result = subprocess.run(
                    [sys.executable, str(BUILD_SCRIPT)],
                    cwd=str(SITE_DIR),
                    capture_output=True, text=True, timeout=30,
                )
                if result.returncode != 0:
                    print(f"  \u26a0 Build script failed (exit {result.returncode}): {result.stderr[:200]}")
                else:
                    print(f"  \u2705 Build successful")
            except subprocess.TimeoutExpired:
                print(f"  \u26a0 Build script timed out")
            except Exception as e:
                print(f"  \u26a0 Build error: {e}")
        else:
            print(f"  \u26a0 Build script not found: {BUILD_SCRIPT}")

        # Multi-channel outputs
        out_dir = OUTPUTS_DIR / slug
        try:
            out_dir.mkdir(parents=True, exist_ok=True)

            c_dict = dict(c) if c else {}
            analysis_dict = dict(analysis) if analysis else {}
            review_dict = dict(review) if review else {}

            # Derive final risk level
            item_levels = [it.get("risk_level", "") for it in items if it.get("risk_level")]
            if "high" in item_levels:
                final_risk_level = "high"
            elif "medium" in item_levels:
                final_risk_level = "medium"
            elif "low" in item_levels:
                final_risk_level = "low"
            else:
                final_risk_level = analysis_dict.get("ai_risk_level", "medium")

            # Import generator functions from app.py
            try:
                sys.path.insert(0, str(EDITOR_DIR))
                from app import _generate_agent_json, _generate_wechat_md, _generate_moments_txt

                agent = _generate_agent_json(
                    title, now, c_dict, analysis_dict, review_dict, items, slug, final_risk_level
                )
                (out_dir / "agent.json").write_text(
                    json.dumps(agent, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )
                print(f"  \u2705 agent.json written")

                wechat = _generate_wechat_md(
                    title, c_dict, analysis_dict, review_dict, items, now, final_risk_level
                )
                (out_dir / "wechat.md").write_text(wechat, encoding="utf-8")
                print(f"  \u2705 wechat.md written")

                moments = _generate_moments_txt(
                    title, c_dict, analysis_dict, review_dict, items, final_risk_level
                )
                (out_dir / "moments.txt").write_text(moments, encoding="utf-8")
                print(f"  \u2705 moments.txt written")

            except ImportError as e:
                print(f"  \u26a0 Could not import generators from app.py: {e}")
                print(f"  Post files written, but multi-channel outputs skipped.")
            finally:
                if str(EDITOR_DIR) in sys.path:
                    sys.path.remove(str(EDITOR_DIR))

        except Exception as e:
            print(f"  \u26a0 Multi-channel output error: {e}")

        # Update status
        old_status = c["status"]
        conn.execute(
            "UPDATE candidates SET status='published', updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (args.candidate_id,),
        )
        conn.commit()

        # Log status via subprocess (reuse app.py log_status logic)
        # Use direct insert as a simpler alternative to importing log_status
        try:
            conn.execute(
                "INSERT INTO status_logs (candidate_id, from_status, to_status, note) "
                "VALUES (?, ?, ?, ?)",
                (args.candidate_id, old_status, "published", f"Published via CLI as {slug}"),
            )
            conn.commit()
        except Exception:
            pass

        print(f"\n  \u2705 Published: #{args.candidate_id} → {slug}")
        print(f"     Posts: {POSTS_DIR / slug}.json|.md")
        print(f"     Outputs: {OUTPUTS_DIR / slug}/")

    finally:
        conn.close()


def cmd_export(args):
    """Export existing multi-channel output files."""
    # Find slug for this candidate
    conn = get_db()
    try:
        c = get_candidate(conn, args.candidate_id)
        if not c:
            print(f"\033[91mCandidate #{args.candidate_id} not found.\033[0m")
            sys.exit(1)

        c_title = c["title"]
        c_dict = dict(c)

        # Find slug from status_logs
        logs = conn.execute(
            "SELECT * FROM status_logs WHERE candidate_id=? AND to_status='published' ORDER BY created_at DESC LIMIT 1",
            (args.candidate_id,),
        ).fetchall()
    finally:
        conn.close()

    slug = None
    if logs:
        log = dict(logs[0])
        note = log.get("note", "") or ""
        # Extract slug from note: "Published via CLI as 2026-06-04-163010-risk-post"
        m = re.search(r'as\s+(\S+)', note)
        if m:
            slug = m.group(1).strip()

    if not slug:
        # Fallback: scan outputs dir for matching slugs
        for d in sorted(OUTPUTS_DIR.iterdir(), reverse=True):
            if d.is_dir() and d.name.endswith("-risk-post"):
                # Check if post JSON contains matching title
                post_json = POSTS_DIR / f"{d.name}.json"
                if post_json.exists():
                    try:
                        data = json.loads(post_json.read_text(encoding="utf-8"))
                        if data.get("title") == c_title:
                            slug = d.name
                            break
                    except (json.JSONDecodeError, Exception):
                        pass

    if not slug:
        print(f"\033[91mNo published output found for candidate #{args.candidate_id}.\033[0m")
        print("  This candidate has not been published yet, or the output directory was deleted.")
        sys.exit(1)

    # Read and print output files
    out_dir = OUTPUTS_DIR / slug
    if not out_dir.exists():
        print(f"\033[91mOutput directory not found: {out_dir}\033[0m")
        sys.exit(1)

    channel_map = {
        "agent": ("agent.json", "json"),
        "wechat": ("wechat.md", "md"),
        "moments": ("moments.txt", "txt"),
        "all": None,
    }

    if args.channel not in channel_map:
        print(f"\033[91mUnknown channel: {args.channel}\033[0m")
        print(f"  Available: {', '.join(channel_map.keys())}")
        sys.exit(1)

    if args.channel == "all":
        files = sorted(out_dir.iterdir())
        if not files:
            print(f"\033[93mNo output files in {out_dir}/\033[0m")
            return
        for f in files:
            ext = f.suffix.lstrip(".")
            print(f"\n\033[1m─── {f.name} ───\033[0m\n")
            try:
                content = f.read_text(encoding="utf-8")
                print(content.rstrip())
            except Exception as e:
                print(f"\033[91mError reading {f.name}: {e}\033[0m")
    else:
        filename, ext = channel_map[args.channel]
        path = out_dir / filename
        if not path.exists():
            print(f"\033[91m{filename} not found in {out_dir}/\033[0m")
            sys.exit(1)
        content = path.read_text(encoding="utf-8")
        print(content.rstrip())


def cmd_format_wechat(args):
    """Convert a markdown article to WeChat-ready HTML."""
    md_path = Path(args.markdown_file)
    if not md_path.exists():
        print(f"ERROR: File not found: {md_path}", file=sys.stderr)
        sys.exit(1)

    cmd = [sys.executable, str(FORMAT_WECHAT_SCRIPT), str(md_path)]
    if args.output_dir:
        cmd.extend(["--output-dir", args.output_dir])

    result = subprocess.run(cmd, cwd=str(SITE_DIR))
    if result.returncode != 0:
        sys.exit(result.returncode)


def cmd_format_xhs(args):
    """Convert a markdown article to Xiaohongshu-style post."""
    md_path = Path(args.markdown_file)
    if not md_path.exists():
        print(f"ERROR: File not found: {md_path}", file=sys.stderr)
        sys.exit(1)

    cmd = [sys.executable, str(FORMAT_XHS_SCRIPT), str(md_path)]
    if args.output_dir:
        cmd.extend(["--output-dir", args.output_dir])

    result = subprocess.run(cmd, cwd=str(SITE_DIR))
    if result.returncode != 0:
        sys.exit(result.returncode)


def cmd_weekly(args):
    """Editorial recommendations from current candidates."""
    conn = get_db()
    try:
        # Fetch recent non-rejected, non-published candidates
        rows = conn.execute(
            "SELECT c.*, a.ai_summary, a.ai_risk_level "
            "FROM candidates c "
            "LEFT JOIN analyses a ON a.candidate_id = c.id "
            "  AND a.id = (SELECT MAX(id) FROM analyses WHERE candidate_id = c.id) "
            "WHERE c.status IN ('candidate', 'analyzed', 'reviewed') "
            "ORDER BY c.initial_score DESC, c.created_at DESC "
            "LIMIT ?",
            (args.limit,),
        ).fetchall()

        if not rows:
            print("No active (non-published, non-rejected) candidates found.")
            return

        week_num = datetime.date.today().isocalendar()[1]
        print(f"\033[1mRisk Intel Feed — 周报候选 WW{week_num:02d}\033[0m")
        print(f"  Candidates: {len(rows)}  |  Generated: {datetime.date.today()}")
        print(f"  {'═' * 60}\n")

        # Score all candidates
        scored = []
        for r in rows:
            scores = _estimate_relevance_scores(dict(r), None)
            channels = _channel_recommendation(scores, r["category"])
            column = _guess_column(dict(r))
            scored.append({
                "row": r,
                "scores": scores,
                "channels": channels,
                "column": column,
            })

        # Sort by total score descending
        scored.sort(key=lambda x: x["scores"]["total"], reverse=True)

        # Top 3
        print(f"\033[1mTop 3 by Relevance Score:\033[0m")
        for i, s in enumerate(scored[:3], 1):
            r = s["row"]
            title = (r["title"] or "")[:70]
            print(f"  {i}. [{s['scores']['total']:>2}/50] {title}")
            print(f"     Column: {s['column']}  |  Category: {r['category']}  |  Status: {r['status']}")

        # Full table
        print(f"\n\033[1mFull Candidate List:\033[0m")
        print(f"  {'#':>3} {'Score':>5} {'Category':<13} {'Column':<18} {'Status':<11} {'Title':<40}")
        print(f"  {'─' * 3} {'─' * 5} {'─' * 13} {'─' * 18} {'─' * 11} {'─' * 40}")
        for i, s in enumerate(scored, 1):
            r = s["row"]
            title = (r["title"] or "")[:40]
            print(f"  {i:>3} {s['scores']['total']:>5} {r['category']:<13} {s['column']:<18} {r['status']:<11} {title:<40}")
        print(f"  {'─' * 96}")

        # Channel distribution
        print(f"\n\033[1mChannel Distribution:\033[0m")
        channel_counts = {"公众号": 0, "周报": 0, "知识库": 0, "朋友圈": 0, "忽略": 0}
        for s in scored:
            for ch, info in s["channels"].items():
                if info["pass"] and ch in channel_counts:
                    channel_counts[ch] += 1

        for ch, count in channel_counts.items():
            bar = "█" * min(count, 10)
            print(f"  {ch:<8} {count:>2}  {bar}")

        # Weekly recommendations
        print(f"\n\033[1mWeekly Recommendations:\033[0m")
        weekly_candidates = [
            s for s in scored
            if s["channels"]["周报"]["pass"]
        ]
        if weekly_candidates:
            # Take top 5 for weekly, preferring diverse columns
            seen_columns = set()
            weekly_top = []
            for s in weekly_candidates:
                if s["column"] not in seen_columns or len(weekly_top) < 3:
                    weekly_top.append(s)
                    seen_columns.add(s["column"])

            for s in weekly_top[:5]:
                r = s["row"]
                title = (r["title"] or "")[:60]
                print(f"  ✅ [{s['scores']['total']:>2}/50] [{s['column']}] {title}")
        else:
            print(f"  No candidates meet the weekly threshold (total≥32, SC≥7).")

        # Candidates needing human review
        print(f"\n\033[1mNeeds Human Review:\033[0m")
        needs_review = [s for s in scored if s["channels"]["公众号"]["pass"]]
        if needs_review:
            for s in needs_review:
                r = s["row"]
                title = (r["title"] or "")[:60]
                print(f"  ✏️  #{r['id']} [{s['scores']['total']:>2}/50] {title}")
        else:
            print(f"  No candidates meet the 公众号 threshold (total≥38, CR≥7, DV≥7).")

    finally:
        conn.close()


# ─── Daily Command ───────────────────────────────────────────────────────────

def cmd_daily(args):
    """One-key daily summary. No publishing, no importing."""
    if not DB_PATH.exists():
        print(f"\033[91mDatabase not found at {DB_PATH}\033[0m")
        sys.exit(1)

    cfg = load_thresholds()
    today = datetime.date.today()

    print(f"\n  \033[1mRisk Intel Daily — {today}\033[0m")
    print(f"  {'═' * 56}\n")

    conn = get_db()
    try:
        # ── Status summary ────────────────────────────────────────────────
        print("\033[1m1. Status Summary\033[0m")
        for s in ("candidate", "analyzed", "reviewed", "published", "rejected"):
            row = conn.execute(
                "SELECT COUNT(*) as c FROM candidates WHERE status=?", (s,)
            ).fetchone()
            count = row["c"] if row else 0
            print(f"   {_status_emoji(s)} {s:12s}  {count}")
        total = conn.execute("SELECT COUNT(*) as c FROM candidates").fetchone()["c"]
        print(f"   {'─' * 20}")
        print(f"   TOTAL              {total}")

        # ── Latest import file ─────────────────────────────────────────────
        latest_import = None
        if CANDIDATES_DIR.exists():
            import_files = sorted(CANDIDATES_DIR.glob("import_*.jsonl"), reverse=True)
            if import_files:
                latest_import = import_files[0]
                mtime = datetime.datetime.fromtimestamp(latest_import.stat().st_mtime)
                print(f"\n\033[1m2. Latest Import\033[0m")
                print(f"   File:    {latest_import.name}")
                print(f"   Size:    {latest_import.stat().st_size} bytes")
                print(f"   Updated: {mtime.strftime('%Y-%m-%d %H:%M')}")
            else:
                print(f"\n\033[1m2. Latest Import\033[0m")
                print(f"   \033[3mNo import files found.\033[0m")

        # ── Active candidates with scoring ──────────────────────────────────
        print(f"\n\033[1m3. Active Candidates\033[0m")
        rows = conn.execute(
            "SELECT c.*, a.ai_summary, a.ai_risk_level "
            "FROM candidates c "
            "LEFT JOIN analyses a ON a.candidate_id = c.id "
            "  AND a.id = (SELECT MAX(id) FROM analyses WHERE candidate_id = c.id) "
            "WHERE c.status IN ('candidate', 'analyzed', 'reviewed') "
            "ORDER BY c.initial_score DESC, c.created_at DESC "
            "LIMIT ?",
            (args.limit,),
        ).fetchall()

        if not rows:
            print("   No active candidates.")
        else:
            scored = []
            for r in rows:
                scores = _estimate_relevance_scores(dict(r), None)
                channels = _channel_recommendation(scores, r["category"])
                column = _guess_column(dict(r))
                scored.append((r, scores, channels, column))

            scored.sort(key=lambda x: x[1]["total"], reverse=True)

            # Top 10 table
            print(f"   {'#':>3} {'Score':>5} {'Category':<13} {'Column':<18} {'Title':<50}")
            print(f"   {'─' * 3} {'─' * 5} {'─' * 13} {'─' * 18} {'─' * 50}")
            for i, (r, scores, channels, column) in enumerate(scored[:10], 1):
                title = (r["title"] or "")[:50]
                print(f"   {i:>3} {scores['total']:>5} {r['category']:<13} {column:<18} {title:<50}")

        # ── 公众号 Top 3 ──────────────────────────────────────────────────
        print(f"\n\033[1m4. 公众号 Candidates (Top 3)\033[0m")
        wechat_filtered = [
            (r, s, ch, col) for r, s, ch, col in scored
            if ch.get("\u516c\u4f17\u53f7", {}).get("pass")
        ]
        if wechat_filtered:
            for r, scores, channels, column in wechat_filtered[:3]:
                title = (r["title"] or "")[:60]
                print(f"   \u2705  #{r['id']} [{scores['total']:>2}/50] {title}")
                print(f"       Column: {column} | Source: {r_dict.get('source_name', '')[:20]}")
        else:
            print(f"   \033[3mNo candidates meet the 公众号 threshold.\033[0m")

        # ── 周报 Top 5 ──────────────────────────────────────────────────
        print(f"\n\033[1m5. 周报 Candidates (Top 5)\033[0m")
        weekly_filtered = [
            (r, s, ch, col) for r, s, ch, col in scored
            if ch.get("\u5468\u62a5", {}).get("pass")
        ]
        if weekly_filtered:
            seen_columns = set()
            count = 0
            for r, scores, channels, column in weekly_filtered:
                if count >= 5:
                    break
                title = (r["title"] or "")[:60]
                tag = " \u2606" if column not in seen_columns else ""
                seen_columns.add(column)
                print(f"   \u2705  #{r['id']} [{scores['total']:>2}/50] [{column}]{tag} {title}")
                count += 1
        else:
            print(f"   \033[3mNo candidates meet the 周报 threshold.\033[0m")

        # ── Recommended next steps ─────────────────────────────────────────
        print(f"\n\033[1m6. Recommended Next Steps\033[0m")
        steps = []
        if wechat_filtered:
            cid = wechat_filtered[0][0]["id"]
            steps.append(f"  python3 scripts/ri.py review {cid}  # \u770b\u516c\u4f17\u53f7\u5019\u9009\u8be6\u60c5")
        if weekly_filtered:
            steps.append(f"  python3 scripts/ri.py weekly       # \u67e5\u770b\u5b8c\u6574\u5468\u62a5\u5206\u6790")
        if rows:
            steps.append(f"  python3 scripts/ri.py wizard        # \u5f00\u59cb\u4ea4\u4e92\u5f0f\u5ba1\u7a3f\u6d41\u7a0b")
        steps.append(f"  python3 scripts/ri.py status          # \u67e5\u770b\u5b8c\u6574\u72b6\u6001")
        steps.append(f"  python3 scripts/ri.py import          # \u5bfc\u5165\u6700\u65b0\u91c7\u96c6")
        for s in steps:
            print(s)

    finally:
        conn.close()


# ─── Wizard Command ──────────────────────────────────────────────────────────

def cmd_wizard(args):
    """Interactive semi-automated review/publish flow."""
    if not DB_PATH.exists():
        print(f"\033[91mDatabase not found at {DB_PATH}\033[0m")
        sys.exit(1)

    cfg = load_thresholds()

    print(f"\n  \033[1mRisk Intel Wizard \u2014 \u534a\u81ea\u52a8\u4ea4\u4e92\u6d41\u7a0b\033[0m")
    print(f"  {'═' * 56}")

    # ── Show status ──────────────────────────────────────────────────────
    conn = get_db()
    try:
        print("\n\033[1mCurrent Status:\033[0m")
        for s in ("candidate", "analyzed", "reviewed", "published", "rejected"):
            row = conn.execute(
                "SELECT COUNT(*) as c FROM candidates WHERE status=?", (s,)
            ).fetchone()
            count = row["c"] if row else 0
            print(f"   {_status_emoji(s)} {s:12s}  {count}")
        total = conn.execute("SELECT COUNT(*) as c FROM candidates").fetchone()["c"]
        print(f"   {'─' * 20}")
        print(f"   TOTAL              {total}")
    finally:
        conn.close()

    # ── Ask user preferences ─────────────────────────────────────────────
    default_limit = cfg.get("default_limit", 10)
    min_total = cfg.get("min_total_score", 25)

    try:
        limit_input = _wizard_input(f"\n\u4eca\u5929\u8981\u770b\u591a\u5c11\u6761\u5019\u9009\uff1f", default=str(default_limit))
        limit = int(limit_input.strip() or str(default_limit))
    except ValueError:
        limit = default_limit

    try:
        min_score_input = _wizard_input(f"\u6700\u4f4e\u603b\u5206\u9608\u503c\uff1a", default=str(min_total))
        min_score = float(min_score_input.strip() or str(min_total))
    except ValueError:
        min_score = min_total

    channel_options = ["\u5168\u90e8", "\u516c\u4f17\u53f7", "\u5468\u62a5", "\u77e5\u8bc6\u5e93"]
    channel_default = cfg.get("channel_defaults", "\u5168\u90e8")
    channel_input = _wizard_input(
        f"\u6e20\u9053\u8fc7\u6ee4\uff08{', '.join(channel_options)}\uff09\uff1a",
        default=channel_default,
    ).strip()
    if channel_input not in channel_options:
        channel_filter = channel_default
    else:
        channel_filter = channel_input

    # ── Fetch and score candidates ───────────────────────────────────────
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT c.*, a.ai_summary, a.ai_risk_level "
            "FROM candidates c "
            "LEFT JOIN analyses a ON a.candidate_id = c.id "
            "  AND a.id = (SELECT MAX(id) FROM analyses WHERE candidate_id = c.id) "
            "WHERE c.status IN ('candidate', 'analyzed', 'reviewed') "
            "ORDER BY c.initial_score DESC, c.created_at DESC "
            "LIMIT ?",
            (limit * 2,),
        ).fetchall()

        if not rows:
            print(f"\n\033[93mNo active candidates found.\033[0m")
            return

        # Score and filter
        candidates_pool = []
        for r in rows:
            scores = _estimate_relevance_scores(dict(r), None)
            channels = _channel_recommendation(scores, r["category"])
            if scores["total"] < min_score:
                continue
            if channel_filter != "\u5168\u90e8":
                ch_info = channels.get(channel_filter, {})
                if not ch_info.get("pass"):
                    continue
            candidates_pool.append((r, scores, channels, _guess_column(dict(r))))

        candidates_pool.sort(key=lambda x: x[1]["total"], reverse=True)

        if not candidates_pool:
            print(f"\n\033[93mNo candidates match your criteria (min_score={min_score}, channel={channel_filter}).\033[0m")
            return

        # ── Interactive loop ─────────────────────────────────────────────
        while True:
            print(f"\n\033[1mCandidate List ({len(candidates_pool)} available):\033[0m")
            print(f"   {'#':>3} {'ID':>4} {'Score':>5} {'Category':<13} {'Status':<11} {'Title'}")
            print(f"   {'─' * 3} {'─' * 4} {'─' * 5} {'─' * 13} {'─' * 11} {'─' * 55}")
            for i, (r, scores, channels, column) in enumerate(candidates_pool, 1):
                title = (r["title"] or "")[:55]
                print(f"   {i:>3} #{r['id']:>3} {scores['total']:>5} {r['category']:<13} {r['status']:<11} {title}")

            print()
            sel = _wizard_input(
                f"\u9009\u62e9\u5019\u9009\u7f16\u53f7 (1-{len(candidates_pool)}, \u6216 q=\u9000\u51fa\uff09\uff1a"
            ).strip()

            if sel.lower() in ("q", "quit", "exit"):
                print(f"\n\033[1mWizard exited.\033[0m")
                return

            try:
                idx = int(sel) - 1
                if idx < 0 or idx >= len(candidates_pool):
                    print(f"\033[91mInvalid selection. Choose 1-{len(candidates_pool)}.\033[0m")
                    continue
            except ValueError:
                print(f"\033[91mInvalid input. Enter a number or 'q'.\033[0m")
                continue

            r, scores, channels, column = candidates_pool[idx]
            cid = r["id"]
            r_dict = dict(r)

            # ── Show candidate summary ───────────────────────────────────
            print(f"\n  {'═' * 56}")
            print(f"  \033[1m#{cid}: {r['title'][:70]}\033[0m")
            print(f"  {'═' * 56}")
            print(f"  Status: {_status_emoji(r['status'])} {r['status']}  |  Category: {r['category']}  |  Column: {column}")
            print(f"  Score: {scores['total']}/50  |  Source: {r_dict.get('source_name', '')[:30]}")
            if r_dict.get("source_url", ""):
                print(f"  URL: {r['source_url'][:80]}")

            # Channel pass/fail
            pass_channels = [ch for ch, info in channels.items() if info.get("pass") and ch != "\u5ffd\u7565"]
            if pass_channels:
                print(f"  \u2705 Pass channels: {', '.join(pass_channels)}")
            else:
                print(f"  \u26a0 No channels pass")

            # AI summary if available
            if r_dict.get("ai_summary"):
                print(f"\n  \033[90m{r_dict.get('ai_summary', '')[:200]}\033[0m")

            # Check for accepted review
            conn2 = get_db()
            try:
                has_review = conn2.execute(
                    "SELECT COUNT(*) as c FROM reviews WHERE candidate_id=? AND human_verdict='accept'",
                    (cid,),
                ).fetchone()["c"] > 0
            finally:
                conn2.close()

            review_status = "\u2705 Accepted review exists" if has_review else "\u26a0 No accepted review (publish requires Web Editor)"
            print(f"  {review_status}")

            # ── Action menu ──────────────────────────────────────────────
            print(f"\n  \033[1mActions:\033[0m")
            print(f"    1) \u8df3\u8fc7")
            if pass_channels:
                web_url = f"http://127.0.0.1:5001/editor/candidate/{cid}"
                print(f"    2) \u6253\u5f00 Web Editor ({web_url})")
                if has_review:
                    print(f"    3) dry-run publish")
                    print(f"    4) publish")
                if "\u516c\u4f17\u53f7" in pass_channels:
                    print(f"    5) export wechat")
                if "\u670b\u53cb\u5708" in pass_channels:
                    print(f"    6) export moments")
                print(f"    7) export agent")
            print(f"    q) \u8fd4\u56de\u5019\u9009\u5217\u8868")

            action = _wizard_input("\n\u9009\u62e9\u64cd\u4f5c\uff1a").strip()

            if action == "1":
                continue
            elif action == "2":
                print(f"\n  \u2192 Open in browser: {web_url}")
            elif action == "3" and has_review:
                print(f"\n  \u2192 Dry-run publish #{cid}:\n")
                # Call publish in dry-run mode by creating a mock args object
                class MockArgs:
                    candidate_id = cid
                    dry_run = True
                cmd_publish(MockArgs())
            elif action == "4" and has_review:
                confirm = _wizard_input(
                    f"  \u274c Confirm publish #{cid} (yes/no): ", default="no"
                ).strip().lower()
                if confirm == "yes":
                    print(f"\n  \u2192 Publishing #{cid}:\n")
                    class MockArgs:
                        candidate_id = cid
                        dry_run = False
                    cmd_publish(MockArgs())
                else:
                    print(f"  \u21ba Cancelled.")
            elif action == "5":
                print(f"\n  \u2192 Export wechat for #{cid}:\n")
                class MockArgs:
                    candidate_id = cid
                    channel = "wechat"
                cmd_export(MockArgs())
            elif action == "6":
                print(f"\n  \u2192 Export moments for #{cid}:\n")
                class MockArgs:
                    candidate_id = cid
                    channel = "moments"
                cmd_export(MockArgs())
            elif action == "7":
                print(f"\n  \u2192 Export agent for #{cid}:\n")
                class MockArgs:
                    candidate_id = cid
                    channel = "agent"
                cmd_export(MockArgs())
            elif action.lower() in ("q", "quit", "exit", ""):
                continue
            else:
                print(f"  \u26a0 Unknown action: {action}")

            _wizard_input("\n  \u2192 Press Enter to continue...")


    finally:
        conn.close()

def _wizard_input(prompt: str, default: str = "") -> str:
    """Read user input; shows [default] if provided."""
    if default:
        full_prompt = f"{prompt} \033[90m[{default}]\033[0m "
    else:
        full_prompt = f"{prompt} "
    try:
        return input(full_prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        return default or "q"


# ─── Operator Mode ───────────────────────────────────────────────────────────

def _fetch_scored_candidates(conn, limit: int = 20) -> list:
    """Fetch active (non-published, non-rejected) candidates with scores.
    Returns list of dicts with candidate row, scores, channels, column, real_candidate_id.
    """
    rows = conn.execute(
        "SELECT c.*, a.ai_summary, a.ai_risk_level "
        "FROM candidates c "
        "LEFT JOIN analyses a ON a.candidate_id = c.id "
        "  AND a.id = (SELECT MAX(id) FROM analyses WHERE candidate_id = c.id) "
        "WHERE c.status IN ('candidate', 'analyzed', 'reviewed') "
        "ORDER BY c.initial_score DESC, c.created_at DESC "
        "LIMIT ?",
        (limit,),
    ).fetchall()

    if not rows:
        return []

    scored = []
    for r in rows:
        scores = _estimate_relevance_scores(dict(r), None)
        channels = _channel_recommendation(scores, r["category"])
        column = _guess_column(dict(r))
        scored.append({
            "row": r,
            "real_candidate_id": r["id"],
            "scores": scores,
            "channels": channels,
            "column": column,
        })
    scored.sort(key=lambda x: x["scores"]["total"], reverse=True)
    return scored


def cmd_operator(args):
    """Operator mode — semi-automated editorial workflow.

    Flow:
    1. Display scored candidate list (indexed, not by DB ID)
    2. User selects by index
    3. Confirm: "是否生成发布包？"
    4. Auto chain: show → extract → intelligence → export
    5. Output file paths
    """
    if not DB_PATH.exists():
        print(f"\033[91mDatabase not found at {DB_PATH}\033[0m")
        sys.exit(1)

    cfg = load_thresholds()
    conn = get_db()

    try:
        scored = _fetch_scored_candidates(conn, limit=args.limit)
    finally:
        conn.close()

    if not scored:
        print("No active candidates found.")
        return

    # ── Display indexed list ─────────────────────────────────────────────
    week_num = datetime.date.today().isocalendar()[1]
    print(f"\n  \033[1mRisk Intel Operator — WW{week_num:02d}\033[0m")
    print(f"  {'═' * 60}\n")

    print(f"\033[1m推荐候选列表:\033[0m")
    print(f"  {'#':>3} {'Score':>5} {'Category':<13} {'Column':<18} {'Title':<45}")
    print(f"  {'─' * 3} {'─' * 5} {'─' * 13} {'─' * 18} {'─' * 45}")
    for i, s in enumerate(scored, 1):
        r = s["row"]
        title = (r["title"] or "")[:45]
        print(f"  {i:>3} {s['scores']['total']:>5} {r['category']:<13} {s['column']:<18} {title:<45}")
    print(f"  {'─' * 86}")

    # ── User selection ───────────────────────────────────────────────────
    total = len(scored)
    while True:
        try:
            sel = _wizard_input(
                f"\n请选择要处理的候选编号 (1-{total}, 或 q=退出): "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nOperator exited.")
            return

        if sel.lower() in ("q", "quit", "exit", ""):
            print("\nOperator exited.")
            return

        try:
            idx = int(sel) - 1
            if idx < 0 or idx >= total:
                print(f"\033[91m无效选择。请输入 1-{total}。\033[0m")
                continue
        except ValueError:
            print(f"\033[91m无效输入。请输入数字或 'q'。\033[0m")
            continue

        break

    selected = scored[idx]
    cid = selected["real_candidate_id"]
    r = selected["row"]
    scores = selected["scores"]
    channels = selected["channels"]
    column = selected["column"]
    r_dict = dict(r)

    # ── Show candidate summary ───────────────────────────────────────────
    print(f"\n  {'═' * 60}")
    print(f"  \033[1m候选 #{cid}: {r['title'][:60]}\033[0m")
    print(f"  {'═' * 60}")
    print(f"  状态: {_status_emoji(r['status'])} {r['status']}  |  分类: {r['category']}  |  栏目: {column}")
    print(f"  评分: {scores['total']}/50  |  来源: {r_dict.get('source_name', '')[:30]}")

    pass_channels = [ch for ch, info in channels.items() if info.get("pass") and ch != "忽略"]
    if pass_channels:
        print(f"  推荐渠道: {', '.join(pass_channels)}")
    else:
        print(f"  未达任何渠道标准")

    # ── Single prompt ────────────────────────────────────────────────────
    confirm = _wizard_input("\n是否生成发布包？（将自动完成审查、知识抽取、情报生成和发布文件导出）(y/n): ").strip().lower()
    if confirm not in ("y", "yes"):
        print("\n已取消。")
        return

    print(f"\n  \033[1m开始处理候选 #{cid}...\033[0m")
    print(f"  {'─' * 40}")

    # ── Step 1: Show candidate details ───────────────────────────────────
    print(f"\n  \033[1m[1/5] 查看详情\033[0m")
    print(f"  标题: {r['title']}")
    print(f"  来源: {r_dict.get('source_name', '')} | 分类: {r['category']} | 栏目: {column}")
    if r_dict.get("source_url"):
        print(f"  URL: {r['source_url'][:80]}")
    print(f"  Raw text: {(r_dict.get('raw_text', '') or '')[:200]}")
    print()

    # ── Step 2: Knowledge extraction ─────────────────────────────────────
    print(f"  \033[1m[2/5] 知识抽取\033[0m")

    # Check existing knowledge event
    existing_event = _find_knowledge_event_by_candidate_id(cid)
    if existing_event:
        print(f"  ⚠ 检测到已有知识事件: {existing_event.name}")
        print(f"  \u21ba 复用已有事件")
        event_path = existing_event
    else:
        print(f"  执行知识抽取...")
        event_path = None
        try:
            extract_cmd = [
                sys.executable, str(EXTRACT_SCRIPT),
                "--candidate", str(cid),
            ]
            extract_result = subprocess.run(
                extract_cmd, capture_output=True, text=True, check=True, cwd=str(SITE_DIR),
            )
            if extract_result.stdout:
                saved_path = _save_extracted_event(extract_result.stdout)
                event_path = saved_path
                print(f"  ✅ 知识事件已保存: {saved_path.name}")
            else:
                print(f"  \033[93m知识抽取无输出\033[0m")
                event_path = None
        except subprocess.CalledProcessError as e:
            print(f"  \033[93m知识抽取失败: {e.stderr[:200]}\033[0m")
            event_path = None

    # If we have no event_path, try to find by source
    if event_path is None:
        source_name = r_dict.get("source_name", "")
        title_hint = r.get("title", "")
        event_path = _find_knowledge_event_by_source(source_name, title_hint)

    if event_path is None:
        print(f"  \033[91m无法继续：无知识事件可用\033[0m")
        return

    # ── Step 3: Intelligence generation ──────────────────────────────────
    print(f"\n  \033[1m[3/4] 情报生成\033[0m")
    print(f"  基于事件: {event_path.name}")
    try:
        intel_cmd = [
            sys.executable, str(INTELLIGENCE_SCRIPT),
            "--event", str(event_path),
            "--format", "all",
        ]
        subprocess.run(intel_cmd, check=True, cwd=str(SITE_DIR))
    except subprocess.CalledProcessError as e:
        print(f"  \033[91m情报生成失败: {e}\033[0m")
        return

    # ── Step 4: Output file paths ────────────────────────────────────────
    print(f"\n  \033[1m[4/4] 输出文件\033[0m")

    # Read the generated outputs
    source_name = r_dict.get("source_name", "unknown").lower().replace(" ", "_")
    intel_prefix = source_name
    intel_out_dir = INTELLIGENCE_DIR / "outputs"

    # Find generated files
    candidate_outputs = {}
    for f in sorted(intel_out_dir.iterdir()):
        if intel_prefix in f.stem:
            candidate_outputs[f.name] = f

    wechat_draft_path = intel_out_dir / f"{intel_prefix}_wechat_draft.md"
    moments_path = intel_out_dir / f"{intel_prefix}_moments.md"
    analyst_path = intel_out_dir / f"{intel_prefix}_analyst_note.md"
    intel_json = intel_out_dir / f"{intel_prefix}_intelligence.json"

    print(f"\n  📄 公众号稿:      {wechat_draft_path}")
    if wechat_draft_path.exists():
        wc = len(wechat_draft_path.read_text(encoding="utf-8"))
        print(f"     字数: {wc}")
        print(f"\n     预览:\n")
        content = wechat_draft_path.read_text(encoding="utf-8")
        # Show first ~500 chars
        preview_lines = content.strip().split("\n")[:15]
        for line in preview_lines:
            print(f"     {line}")
        print(f"     ...")

    print(f"\n  📄 朋友圈文案:    {moments_path}")
    if moments_path.exists():
        content = moments_path.read_text(encoding="utf-8")
        print(f"     字数: {len(content)}")
        print(f"\n     内容:\n")
        print(f"     {content.strip()}")

    print(f"\n  📄 分析师简报:     {analyst_path}")
    print(f"  📄 情报JSON:      {intel_json}")
    print(f"  📄 知识事件:       {event_path}")

    # Summary
    print(f"\n  {'═' * 60}")
    print(f"  ✅ 发布包生成完成")
    print(f"  候选 #{cid}: {r['title'][:50]}")
    print(f"  {'═' * 60}")
    print()


# ─── Knowledge Extraction Commands ────────────────────────────────────────────

KNOWLEDGE_DIR = SITE_DIR / "knowledge"
EVENTS_DIR = KNOWLEDGE_DIR / "events"
EXTRACT_SCRIPT = SITE_DIR / "scripts" / "extract_knowledge.py"
INTELLIGENCE_DIR = SITE_DIR / "intelligence"
INTELLIGENCE_SCHEMA = INTELLIGENCE_DIR / "schema" / "intelligence_v1.json"


def _safe_event_path(filename: str) -> Path:
    """Generate unique file path, avoid overwriting existing files."""
    path = EVENTS_DIR / filename
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    counter = 2
    while True:
        candidate = EVENTS_DIR / f"{stem}-{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def _save_extracted_event(event_json: str, source_name: str = "") -> Path:
    """Parse extraction JSON output and save to events dir with dedup."""
    event = json.loads(event_json)
    source = event.get("source", {}).get("name", source_name) or "unknown"
    event_id = event.get("meta", {}).get("event_id", "unknown")
    slug = source.lower().replace(" ", "_").replace("/", "_")
    filename = f"{slug}_{event_id}.json"
    out_path = _safe_event_path(filename)
    EVENTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(event, f, ensure_ascii=False, indent=2)
    return out_path


def cmd_extract(args):
    """Extract knowledge from a candidate by ID."""
    if not EXTRACT_SCRIPT.exists():
        print(f"ERROR: extract_knowledge.py not found at {EXTRACT_SCRIPT}", file=sys.stderr)
        sys.exit(1)

    dry_run_flag = ["--dry-run"] if args.dry_run else []
    cmd = [sys.executable, str(EXTRACT_SCRIPT), "--candidate", str(args.candidate_id)] + dry_run_flag

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as e:
        print(f"ERROR: Extraction failed (exit {e.returncode})", file=sys.stderr)
        if e.stderr:
            print(e.stderr, file=sys.stderr)
        sys.exit(1)

    if args.dry_run:
        print(result.stdout)
        return

    out_path = _save_extracted_event(result.stdout)
    print(f"Extracted knowledge event: {out_path}")


def cmd_extract_all(args):
    """Batch extract knowledge from all candidates in a JSONL file."""
    jsonl_path = Path(args.from_file)
    if not jsonl_path.exists():
        print(f"ERROR: JSONL file not found: {jsonl_path}", file=sys.stderr)
        sys.exit(1)

    dry_run_flag = ["--dry-run"] if args.dry_run else []
    results = []

    with open(jsonl_path, "r", encoding="utf-8") as f:
        lines = [l.strip() for l in f if l.strip()]

    print(f"Processing {len(lines)} candidates from {jsonl_path.name}...")

    for i, line in enumerate(lines, 1):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError as e:
            print(f"  [{i}/{len(lines)}] SKIP: JSON parse error: {e}", file=sys.stderr)
            results.append({"index": i, "status": "error", "error": str(e)})
            continue

        title = candidate.get("title", f"candidate_{i}")[:60]
        print(f"  [{i}/{len(lines)}] {title}")

        # Build formatted text matching extract_knowledge.py's format_candidate_text
        text_parts = []
        if candidate.get("title"):
            text_parts.append(f"Title: {candidate['title']}")
        if candidate.get("relevance_reason"):
            text_parts.append(f"Relevance: {candidate['relevance_reason']}")
        if candidate.get("raw_summary"):
            text_parts.append(f"Body: {candidate['raw_summary']}")
        formatted_text = "\n\n".join(text_parts)

        # Write temp file for extract_knowledge.py
        tmp_dir = SITE_DIR / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_file = tmp_dir / f"extract_batch_{i}.txt"
        tmp_file.write_text(formatted_text, encoding="utf-8")

        # Run extraction
        cmd = [sys.executable, str(EXTRACT_SCRIPT), "--file", str(tmp_file)] + dry_run_flag
        try:
            proc_result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        except subprocess.CalledProcessError as e:
            print(f"    ERROR: Extraction failed: {str(e.stderr)[:200]}")
            results.append({"index": i, "status": "error", "error": str(e)})
            tmp_file.unlink(missing_ok=True)
            continue

        if args.dry_run:
            lines_out = proc_result.stdout.strip().split("\n")
            for l in lines_out[:8]:
                print(f"    {l}")
            if len(lines_out) > 8:
                print(f"    ... ({len(lines_out)} lines total)")
        else:
            source_name = candidate.get("source", "")
            out_path = _save_extracted_event(proc_result.stdout, source_name)
            print(f"    Saved: {out_path.name}")
            results.append({"index": i, "status": "ok", "path": str(out_path)})

        tmp_file.unlink(missing_ok=True)

    ok_count = sum(1 for r in results if r["status"] == "ok")
    err_count = sum(1 for r in results if r["status"] == "error")
    if args.dry_run:
        print(f"\nDry-run complete: {ok_count} OK, {err_count} errors (no files written)")
    else:
        print(f"\nExtraction complete: {ok_count} events saved, {err_count} errors")


def cmd_knowledge_list(args):
    """List all extracted knowledge events."""
    if not EVENTS_DIR.exists():
        print("No knowledge events directory found.")
        return

    files = sorted(EVENTS_DIR.iterdir())
    if not files:
        print("No knowledge events extracted yet.")
        return

    print(f"{'File':<45} {'Event Type':<25} {'Source':<20} {'Date':<12}")
    print("-" * 102)
    for f in files:
        if f.suffix == ".json":
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                event_type = data.get("classification", {}).get("event_type", "?")
                source = data.get("source", {}).get("name", "?")
                date = data.get("meta", {}).get("extracted_at", "?")[:10]
                print(f"{f.name:<45} {event_type:<25} {source:<20} {date:<12}")
            except (json.JSONDecodeError, KeyError):
                print(f"{f.name:<45} {'<parse error>':<25} {'':<20} {'':<12}")


def cmd_knowledge_show(args):
    """Show a single knowledge event."""
    path = EVENTS_DIR / args.event_id
    if not (path.exists() and path.is_file()) and EVENTS_DIR.exists():
        candidates_list = sorted(EVENTS_DIR.iterdir())
        matches = [f for f in candidates_list if args.event_id in f.name]
        if len(matches) == 1:
            path = matches[0]
        elif len(matches) > 1:
            print(f"Multiple matches for '{args.event_id}':")
            for m in matches:
                print(f"  {m.name}")
            return
        else:
            print(f"Event not found: {args.event_id}")
            print("Use 'knowledge-list' to see available events.")
            return

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        print(json.dumps(data, ensure_ascii=False, indent=2))
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in {path}: {e}", file=sys.stderr)


# ─── Knowledge LLM Commands ───────────────────────────────────────────────────

EXTRACT_LLM_SCRIPT = SITE_DIR / "scripts" / "extract_knowledge_llm.py"
CANDIDATES_JSONL = SITE_DIR / "candidates" / "import_20260605.jsonl"


def cmd_knowledge_llm(args):
    """Generate an LLM extraction prompt for a candidate (JSONL index, 1-based)."""
    if not EXTRACT_LLM_SCRIPT.exists():
        print(f"ERROR: extract_knowledge_llm.py not found at {EXTRACT_LLM_SCRIPT}", file=sys.stderr)
        sys.exit(1)

    cmd = [sys.executable, str(EXTRACT_LLM_SCRIPT),
           "--jsonl", str(CANDIDATES_JSONL),
           "--jsonl-idx", str(args.candidate_id)]

    if args.prompt_only:
        cmd.append("--prompt-only")
    if args.output_dir:
        cmd.extend(["--output-dir", args.output_dir])

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as e:
        print(f"ERROR: LLM prompt generation failed (exit {e.returncode})", file=sys.stderr)
        if e.stderr:
            print(e.stderr, file=sys.stderr)
        sys.exit(1)

    print(result.stdout)


def cmd_knowledge_apply(args):
    """Apply LLM output to a V1 baseline and merge into hybrid event."""
    # Find baseline.json for this candidate
    poc_dir = SITE_DIR / "knowledge" / "events_llm_poc" / str(args.candidate_id)
    baseline_path = poc_dir / "baseline.json"

    if not baseline_path.exists():
        print(f"ERROR: Baseline not found at {baseline_path}", file=sys.stderr)
        print("Run 'knowledge-llm' first to generate the baseline.", file=sys.stderr)
        sys.exit(1)

    llm_output_path = Path(args.llm_output)
    if not llm_output_path.exists():
        print(f"ERROR: LLM output not found at {llm_output_path}", file=sys.stderr)
        sys.exit(1)

    # Import and run merge
    sys.path.insert(0, str(SITE_DIR / "scripts"))
    from extract_knowledge_llm import apply_llm_output, print_diff, diff_events

    if args.dry_run:
        # Show diff without writing
        merged = apply_llm_output(str(baseline_path), str(llm_output_path))
        # Find the output path it would write to
        out_path = SITE_DIR / "knowledge" / "events" / f"hybrid_{merged['meta']['event_id']}.json"
        print(f"\nDry-run: would write to {out_path}")
        print(f"Changes ({len(merged['meta']['llm_changes'])}):")
        for c in merged['meta']['llm_changes']:
            v1_short = str(c['v1_value'])[:60]
            llm_short = str(c['llm_value'])[:60]
            print(f"  {c['field']}: '{v1_short}' -> '{llm_short}'")
        print("\nFull merged output:")
        print(json.dumps(merged, ensure_ascii=False, indent=2))
    else:
        # Determine output path
        if args.output:
            out_path = args.output
        else:
            merged = apply_llm_output(str(baseline_path), str(llm_output_path))
            out_path = str(SITE_DIR / "knowledge" / "events" / f"hybrid_{merged['meta']['event_id']}.json")
            # Re-run with output path
            merged = apply_llm_output(str(baseline_path), str(llm_output_path), output_path=out_path)

        print(f"Hybrid event written to: {out_path}")
        print(f"  Event ID: {merged['meta']['event_id']}")
        print(f"  Method: {merged['meta']['extraction_method']}")
        print(f"  Fields changed: {len(merged['meta']['llm_changes'])}")


def cmd_knowledge_diff(args):
    """Diff two knowledge event JSON files."""
    sys.path.insert(0, str(SITE_DIR / "scripts"))
    from extract_knowledge_llm import diff_events, print_diff

    # If only one argument, try to find the second automatically
    if args.event_b:
        path_a = args.event_a
        path_b = args.event_b
    else:
        # Treat as a single event file — try to find its hybrid/baseline counterpart
        path = Path(args.event_a)
        if not path.exists():
            # Try relative to events dir
            path = EVENTS_DIR / args.event_a
        if not path.exists():
            print(f"ERROR: Event file not found: {args.event_a}", file=sys.stderr)
            sys.exit(1)
        path_a = str(path)

        # Try to find counterpart: for a baseline, look for hybrid; for hybrid, look for baseline
        if "hybrid_" in path.name:
            # Current is hybrid — diff against baseline by looking for the original
            baseline_id = "baseline_" + path.name.replace("hybrid_", "")
            path_b = str(EVENTS_DIR / baseline_id)
            if not Path(path_b).exists():
                # Try finding any baseline version
                base_name = path.name.replace("hybrid_", "")
                path_b = str(EVENTS_DIR / base_name)
        elif "baseline_" in path.name:
            path_b = str(EVENTS_DIR / path.name.replace("baseline_", "hybrid_"))
        else:
            # Generic: try hybrid then baseline
            path_b = str(EVENTS_DIR / path.name)
            if not Path(path_b).exists():
                path_b_candidate = path.parent / f"hybrid_{path.name}"
                if path_b_candidate.exists():
                    path_b = str(path_b_candidate)
                else:
                    path_b_candidate = path.parent / f"baseline_{path.name}"
                    if path_b_candidate.exists():
                        path_b = str(path_b_candidate)

        if not Path(path_b).exists():
            print(f"ERROR: Could not find counterpart for {path.name}", file=sys.stderr)
            print("Specify both files explicitly.", file=sys.stderr)
            sys.exit(1)

    result = diff_events(path_a, path_b)
    if args.json_output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_diff(result)


# ─── Intelligence Generation Commands ────────────────────────────────────────

INTELLIGENCE_SCRIPT = SITE_DIR / "scripts" / "generate_intelligence.py"


def _find_knowledge_event_by_candidate_id(candidate_id: int) -> Optional[Path]:
    """Find existing knowledge event file by candidate_id in references.candidate_id."""
    if not EVENTS_DIR.exists():
        return None
    for f in sorted(EVENTS_DIR.iterdir()):
        if f.suffix != ".json":
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            ref_cid = data.get("references", {}).get("candidate_id")
            src_cid = data.get("meta", {}).get("source_candidate_id")
            if ref_cid == candidate_id or src_cid == candidate_id:
                return f
        except (json.JSONDecodeError, OSError):
            continue
    return None


def _find_knowledge_event_by_source(source_name: str, title_hint: str = "") -> Optional[Path]:
    """Fallback: find knowledge event by source name or title hint in filename."""
    if not EVENTS_DIR.exists():
        return None
    slug = source_name.lower().replace(" ", "_").replace("/", "_")
    for f in sorted(EVENTS_DIR.iterdir()):
        if f.suffix != ".json":
            continue
        if slug in f.name:
            return f
    if title_hint:
        slug2 = title_hint.lower().replace(" ", "_")[:20]
        for f in sorted(EVENTS_DIR.iterdir()):
            if slug2 in f.name:
                return f
    return None


def _find_intelligence_output(id_or_prefix: str) -> Optional[Path]:
    """Find an intelligence JSON file by ID or prefix in intelligence/outputs/."""
    out_dir = INTELLIGENCE_DIR / "outputs"
    if not out_dir.exists():
        return None
    files = sorted(out_dir.iterdir())
    # Exact match
    for f in files:
        if f.name == id_or_prefix or f.stem == id_or_prefix:
            return f
    # Prefix match (only JSON files)
    json_files = [f for f in files if f.suffix == ".json"]
    for f in json_files:
        if id_or_prefix in f.stem or id_or_prefix in f.name:
            return f
    return None


def _list_intelligence_outputs() -> List[Path]:
    """List all intelligence JSON outputs."""
    out_dir = INTELLIGENCE_DIR / "outputs"
    if not out_dir.exists():
        return []
    return sorted(f for f in out_dir.iterdir() if f.suffix == ".json" and "intelligence" in f.stem)


def cmd_intelligence(args):
    """Generate intelligence briefs from a knowledge event."""
    if not INTELLIGENCE_SCRIPT.exists():
        print(f"ERROR: generate_intelligence.py not found at {INTELLIGENCE_SCRIPT}", file=sys.stderr)
        sys.exit(1)

    # The event arg can be a filename or path
    event_path = args.event_id
    # Check if it exists as-is, or relative to events dir
    if not Path(event_path).exists():
        candidate = EVENTS_DIR / event_path
        if candidate.exists():
            event_path = str(candidate)
        else:
            # Try adding .json
            candidate2 = EVENTS_DIR / f"{event_path}.json"
            if candidate2.exists():
                event_path = str(candidate2)
            else:
                print(f"ERROR: Event not found: {args.event_id}", file=sys.stderr)
                print("Looked in:", EVENTS_DIR)
                sys.exit(1)

    cmd = [sys.executable, str(INTELLIGENCE_SCRIPT), "--event", event_path]
    if args.format:
        cmd.extend(["--format", args.format])
    if args.prompt_only:
        cmd.append("--json-output")
        result = subprocess.run(cmd, capture_output=True, text=True)
        print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        return

    subprocess.run(cmd, check=True)


def cmd_intelligence_weekly(args):
    """Generate a weekly insight from recent knowledge events."""
    if not EVENTS_DIR.exists():
        print("No knowledge events directory found.")
        return

    files = sorted(EVENTS_DIR.iterdir())
    json_files = [f for f in files if f.suffix == ".json"]

    if not json_files:
        print("No knowledge events to process.")
        return

    limit = args.limit
    recent = json_files[-limit:] if limit else json_files

    print(f"Weekly Insight — Generated from {len(recent)} events\n")
    print("=" * 60)

    all_bullets = []
    for f in recent:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue

        source = data.get("source", {}).get("name", "?")
        event_type = data.get("classification", {}).get("event_type", "?")
        topic = data.get("classification", {}).get("topic", "?")
        urgency = data.get("classification", {}).get("urgency", "?")

        title_en = data.get("meta", {}).get("title_en", "")
        if title_en.startswith("Title:"):
            title_en = title_en[6:].strip().split("\n")[0][:80]
        title_cn = data.get("meta", {}).get("title_cn", "")

        title = title_cn or title_en or f.name
        all_bullets.append(f"- [{source}] {title} (紧迫度: {urgency})")

    print("## 本周合规动态\n")
    for b in all_bullets:
        print(b)

    print(f"\n---\n共 {len(recent)} 个事件 | 生成: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}")


def cmd_intelligence_show(args):
    """Show a generated intelligence JSON."""
    path = _find_intelligence_output(args.intel_id)
    if not path:
        print(f"Intelligence output not found: {args.intel_id}")
        print("Generate first with: ri.py intelligence <event_id>")
        return

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # Summary view
        print(f"\nID: {data['meta']['intelligence_id']}")
        print(f"Headline: {data['headline']}")
        print(f"Source: {data['source']['name']} ({data['source']['jurisdiction']})")
        print(f"Confidence: {data['meta']['confidence']}")

        print(f"\n--- Executive Summary ---")
        print(data['executive_summary'])

        print(f"\n--- Why It Matters ---")
        print(data['why_it_matters'])

        print(f"\n--- Formats ---")
        for fmt_name, fmt_data in data.get("format_outputs", {}).items():
            wc = fmt_data.get("word_count", 0)
            print(f"  {fmt_name}: {wc} chars")

        if args.verbose:
            print(f"\n\n=== Full JSON ===")
            print(json.dumps(data, ensure_ascii=False, indent=2))
    except (json.JSONDecodeError, KeyError) as e:
        print(f"ERROR: Failed to parse {path}: {e}", file=sys.stderr)


def cmd_intelligence_export(args):
    """Export a single format markdown from intelligence JSON."""
    path = _find_intelligence_output(args.intel_id)
    if not path:
        print(f"Intelligence output not found: {args.intel_id}")
        sys.exit(1)

    fmt_map = {
        "analyst": "analyst_note",
        "executive": "executive_brief",
        "weekly": "weekly_insight",
        "wechat": "wechat_draft",
    }
    internal_fmt = fmt_map.get(args.format, args.format)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in {path}: {e}", file=sys.stderr)
        sys.exit(1)

    fmt_output = data.get("format_outputs", {}).get(internal_fmt, {})
    if isinstance(fmt_output, dict):
        markdown = fmt_output.get("markdown", "")
    else:
        markdown = str(fmt_output)

    if not markdown:
        print(f"Format '{args.format}' not found in {path.name}")
        print(f"Available: {', '.join(data.get('format_outputs', {}).keys())}")
        sys.exit(1)

    # Save to output dir or print
    if args.output:
        out_path = Path(args.output)
        out_path.write_text(markdown, encoding="utf-8")
        print(f"Exported to {out_path}")
    else:
        print(markdown)


# ─── Visual Layer Commands ─────────────────────────────────────────────────────

def _find_event_json(id_or_path: str) -> Optional[Path]:
    """Resolve a visual/event_id to an event JSON path.

    Accepts:
      - An absolute or relative path to a JSON file
      - A filename in knowledge/events/
      - A prefix matching knowledge/events/ JSON filenames
    """
    p = Path(id_or_path)
    if p.exists() and p.is_file():
        return p

    # Try relative to knowledge/events/
    candidate = EVENTS_DIR / id_or_path
    if candidate.exists():
        return candidate
    candidate2 = EVENTS_DIR / f"{id_or_path}.json"
    if candidate2.exists():
        return candidate2

    # Try prefix match in knowledge/events/
    if EVENTS_DIR.exists():
        for f in sorted(EVENTS_DIR.iterdir()):
            if f.suffix == ".json" and id_or_path.lower() in f.stem.lower():
                return f

    return None


def cmd_visual(args):
    """Generate cover.png, insight.png, action.png from a knowledge event."""
    if not VISUALS_SCRIPT.exists():
        print(f"ERROR: generate_visuals.py not found at {VISUALS_SCRIPT}", file=sys.stderr)
        sys.exit(1)

    event_path = _find_event_json(args.event_id)
    if not event_path:
        print(f"ERROR: Event not found: {args.event_id}", file=sys.stderr)
        print(f"Looked in: {EVENTS_DIR}")
        sys.exit(1)

    cmd = [sys.executable, str(VISUALS_SCRIPT), "--event", str(event_path)]
    if args.output_dir:
        cmd.extend(["--output-dir", args.output_dir])

    result = subprocess.run(cmd, cwd=str(SITE_DIR))
    if result.returncode != 0:
        sys.exit(result.returncode)


def cmd_visual_all(args):
    """Generate visuals for all knowledge events."""
    if not VISUALS_SCRIPT.exists():
        print(f"ERROR: generate_visuals.py not found at {VISUALS_SCRIPT}", file=sys.stderr)
        sys.exit(1)

    if not EVENTS_DIR.exists():
        print("No knowledge events directory found.")
        return

    json_events = sorted(f for f in EVENTS_DIR.iterdir() if f.suffix == ".json")
    if not json_events:
        print("No knowledge events found.")
        return

    success = 0
    for f in json_events:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            event_id = data.get("meta", {}).get("event_id", f.stem)
        except (json.JSONDecodeError, OSError):
            event_id = f.stem

        slug = event_id.lower().replace(" ", "_").replace("/", "_")
        out_dir = (SITE_DIR / "visual" / "outputs" / slug)
        print(f"\n  [{success + 1}/{len(json_events)}] {f.name}")
        print(f"  Output: {out_dir}/")

        cmd = [sys.executable, str(VISUALS_SCRIPT), "--event", str(f),
               "--output-dir", str(out_dir)]
        r = subprocess.run(cmd, cwd=str(SITE_DIR))
        if r.returncode == 0:
            success += 1

    print(f"\n{'═' * 50}")
    print(f"Generated visuals for {success}/{len(json_events)} events")


# ─── Phase 0 Validation ──────────────────────────────────────────────────────

VALIDATION_DIR = SITE_DIR / "validation"
LOGS_DIR = VALIDATION_DIR / "logs"
METRICS_PATH = VALIDATION_DIR / "metrics.json"
REPORTS_DIR = VALIDATION_DIR / "reports"

CATEGORIES = [
    "监管信号",
    "执法观察",
    "支付运营",
    "市场机会",
    "稳定币",
    "KYB/AML",
]


def _save_validation_entry(entry: dict) -> str:
    """Write a validation entry JSON to logs/ and return its entry_id."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    # Assign sequenced entry_id
    existing = sorted(LOGS_DIR.glob("*.json"))
    seq = len(existing) + 1
    today = datetime.date.today().strftime("%Y-%m-%d")
    entry_id = f"{today}-{seq:03d}"
    entry["entry_id"] = entry_id
    entry["recorded_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    path = LOGS_DIR / f"{entry_id}.json"
    path.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
    _recalc_metrics()
    return entry_id


def _load_validation_logs() -> list:
    """Load all validation logs, sorted by recorded_at ascending."""
    logs = []
    if not LOGS_DIR.exists():
        return logs
    for path in sorted(LOGS_DIR.glob("*.json")):
        try:
            logs.append(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return logs


def _recalc_metrics():
    """Regenerate validation/metrics.json from all log entries."""
    logs = _load_validation_logs()

    summary = {
        "total_views": 0,
        "total_reposts": 0,
        "total_comments": 0,
        "total_new_contacts": 0,
        "total_private_messages": 0,
        "total_group_shares": 0,
        "total_consultation_requests": 0,
        "avg_score": None,
    }
    by_category = {}
    scores = []

    for entry in logs:
        m = entry.get("metrics", {})
        summary["total_views"] += m.get("views", 0)
        summary["total_reposts"] += m.get("reposts", 0)
        summary["total_comments"] += m.get("comments", 0)
        summary["total_new_contacts"] += m.get("new_contacts", 0)
        summary["total_private_messages"] += m.get("private_messages", 0)
        summary["total_group_shares"] += m.get("group_shares", 0)
        summary["total_consultation_requests"] += m.get("consultation_requests", 0)

        cat = entry.get("category", "未分类")
        if cat not in by_category:
            by_category[cat] = {"count": 0, "total_views": 0, "total_reposts": 0, "total_private_messages": 0, "total_score": 0, "score_count": 0}
        by_category[cat]["count"] += 1
        by_category[cat]["total_views"] += m.get("views", 0)
        by_category[cat]["total_reposts"] += m.get("reposts", 0)
        by_category[cat]["total_private_messages"] += m.get("private_messages", 0)
        if entry.get("subjective_score") is not None:
            by_category[cat]["total_score"] += entry["subjective_score"]
            by_category[cat]["score_count"] += 1
            scores.append(entry["subjective_score"])

    if scores:
        summary["avg_score"] = round(sum(scores) / len(scores), 1)

    # Top articles
    def _score(e):
        m = e.get("metrics", {})
        s = m.get("views", 0) + m.get("reposts", 0) * 3 + m.get("comments", 0) * 2
        if e.get("subjective_score"):
            s += e["subjective_score"] * 10
        return s

    sorted_logs = sorted(logs, key=lambda e: _score(e), reverse=True)

    top_views = sorted(logs, key=lambda e: e.get("metrics", {}).get("views", 0), reverse=True)[:5]
    top_reposts = sorted(logs, key=lambda e: e.get("metrics", {}).get("reposts", 0), reverse=True)[:5]
    top_score = [e for e in sorted_logs if e.get("subjective_score") is not None][:5]

    articles_index = [{"entry_id": e["entry_id"], "title": e.get("article_title", ""), "category": e.get("category", ""), "published_at": e.get("published_at", "")} for e in logs]

    metrics = {
        "last_updated": datetime.datetime.now().isoformat(timespec="seconds"),
        "total_articles": len(logs),
        "by_category": by_category,
        "summary": summary,
        "top_articles": {
            "by_views": [{"entry_id": e["entry_id"], "title": e.get("article_title", ""), "value": e.get("metrics", {}).get("views", 0)} for e in top_views],
            "by_reposts": [{"entry_id": e["entry_id"], "title": e.get("article_title", ""), "value": e.get("metrics", {}).get("reposts", 0)} for e in top_reposts],
            "by_score": [{"entry_id": e["entry_id"], "title": e.get("article_title", ""), "value": _score(e)} for e in top_score],
        },
        "articles": articles_index,
    }

    METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
    METRICS_PATH.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")


def _gen_monthly_report(month: str) -> str:
    """Generate a monthly validation report markdown string."""
    logs = _load_validation_logs()
    # Filter to month
    filtered = [e for e in logs if e.get("published_at", "").startswith(month)]
    if not filtered:
        filtered = logs  # fall back to all if none match

    lines = []
    lines.append(f"# Risk Intel Phase 0 Validation Report — {month}\n")
    lines.append(f"生成时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"文章总数: {len(filtered)}\n")

    # Overview
    total_views = sum(e.get("metrics", {}).get("views", 0) for e in filtered)
    total_reposts = sum(e.get("metrics", {}).get("reposts", 0) for e in filtered)
    total_comments = sum(e.get("metrics", {}).get("comments", 0) for e in filtered)
    total_contacts = sum(e.get("metrics", {}).get("new_contacts", 0) for e in filtered)
    total_pms = sum(e.get("metrics", {}).get("private_messages", 0) for e in filtered)
    total_consults = sum(e.get("metrics", {}).get("consultation_requests", 0) for e in filtered)
    lines.append("## 总览\n")
    lines.append(f"| 指标 | 数值 |")
    lines.append(f"|------|------|")
    lines.append(f"| 总阅读量 | {total_views} |")
    lines.append(f"| 总转发 | {total_reposts} |")
    lines.append(f"| 总评论 | {total_comments} |")
    lines.append(f"| 新增好友 | {total_contacts} |")
    lines.append(f"| 私聊 | {total_pms} |")
    lines.append(f"| 咨询请求 | {total_consults} |")
    lines.append("")

    # By category
    lines.append("## 按分类统计\n")
    lines.append("| 分类 | 文章数 | 平均阅读 | 平均转发 | 平均评分 |")
    lines.append("|------|--------|----------|----------|----------|")
    cat_data = {}
    for e in filtered:
        cat = e.get("category", "未分类")
        if cat not in cat_data:
            cat_data[cat] = {"count": 0, "views": 0, "reposts": 0, "pms": 0, "scores": []}
        cat_data[cat]["count"] += 1
        cat_data[cat]["views"] += e.get("metrics", {}).get("views", 0)
        cat_data[cat]["reposts"] += e.get("metrics", {}).get("reposts", 0)
        cat_data[cat]["pms"] += e.get("metrics", {}).get("private_messages", 0)
        if e.get("subjective_score"):
            cat_data[cat]["scores"].append(e["subjective_score"])
    for cat, d in sorted(cat_data.items(), key=lambda x: -x[1]["count"]):
        avg_views = round(d["views"] / d["count"], 1) if d["count"] else 0
        avg_reposts = round(d["reposts"] / d["count"], 1) if d["count"] else 0
        avg_score = round(sum(d["scores"]) / len(d["scores"]), 1) if d["scores"] else "-"
        lines.append(f"| {cat} | {d['count']} | {avg_views} | {avg_reposts} | {avg_score} |")
    lines.append("")

    # Top by composite
    def _comp_score(e):
        m = e.get("metrics", {})
        return m.get("views", 0) + m.get("reposts", 0) * 3 + m.get("comments", 0) * 2 + m.get("private_messages", 0) * 5
    top5 = sorted(filtered, key=_comp_score, reverse=True)[:5]
    lines.append("## 综合表现 Top 5\n")
    for i, e in enumerate(top5, 1):
        m = e.get("metrics", {})
        lines.append(f"{i}. **{e.get('article_title', '无标题')}** ({e.get('category', '未分类')})")
        lines.append(f"   - 阅读 {m.get('views', 0)} | 转发 {m.get('reposts', 0)} | 评论 {m.get('comments', 0)} | 私聊 {m.get('private_messages', 0)}")
        if e.get("subjective_score"):
            lines.append(f"   - 主观评分: {e['subjective_score']}/5")
        if e.get("notes"):
            lines.append(f"   - 备注: {e['notes']}")
    lines.append("")

    # Most consultation-driving
    consult_items = [e for e in filtered if e.get("metrics", {}).get("consultation_requests", 0) > 0]
    if consult_items:
        consult_sorted = sorted(consult_items, key=lambda e: e["metrics"]["consultation_requests"], reverse=True)
        lines.append("## 高咨询转化文章\n")
        for e in consult_sorted:
            m = e.get("metrics", {})
            lines.append(f"- **{e.get('article_title', '无标题')}** → {m.get('consultation_requests', 0)} 次咨询")
        lines.append("")

    # Recommendations
    lines.append("## 运营建议\n")
    best_cats = sorted(cat_data.items(), key=lambda x: -(x[1]["reposts"] * 3 + x[1]["pms"] * 5 + x[1]["views"] * 0.1))
    if best_cats:
        best = best_cats[0][0]
        lines.append(f"- **继续深耕**: {best} 类别表现最好，建议保持输出节奏")
    if len(best_cats) > 1:
        worst = best_cats[-1][0]
        if cat_data[worst]["count"] >= 2:
            lines.append(f"- **考虑调整**: {worst} 类别参与度较低，可减少频率或改变角度")
    if total_pms > total_contacts:
        lines.append("- **私聊活跃**: 读者更倾向深度交流，可主动约 1-on-1 了解具体需求")
    elif total_contacts > total_pms:
        lines.append("- **人脉增长**: 新增好友较多，建议拉群或建立读者社群")
    if total_consults >= 2:
        lines.append(f"- **咨询转化**: {total_consults} 次咨询请求，说明内容触达了有真实需求的从业者")
    lines.append("")

    # All articles table
    lines.append("## 全部文章\n")
    lines.append("| 日期 | 标题 | 分类 | 阅读 | 转发 | 私聊 | 评分 |")
    lines.append("|------|------|------|------|------|------|------|")
    for e in sorted(filtered, key=lambda x: x.get("published_at", "")):
        m = e.get("metrics", {})
        score = e.get("subjective_score", "-")
        if score is None:
            score = "-"
        lines.append(f"| {e.get('published_at', '')} | {e.get('article_title', '')} | {e.get('category', '')} | {m.get('views', 0)} | {m.get('reposts', 0)} | {m.get('private_messages', 0)} | {score} |")
    lines.append("")

    return "\n".join(lines)


def cmd_validate(args):
    """Record a Phase 0 validation entry."""
    if args.batch:
        # Read JSON from stdin
        raw = sys.stdin.read().strip()
        if not raw:
            print("Error: --batch expects JSON on stdin", file=sys.stderr)
            sys.exit(1)
        try:
            entry = json.loads(raw)
        except json.JSONDecodeError as e:
            print(f"Error: invalid JSON on stdin: {e}", file=sys.stderr)
            sys.exit(1)
        # Validate required fields
        if not entry.get("article_title"):
            print("Error: article_title is required", file=sys.stderr)
            sys.exit(1)
        if "metrics" not in entry:
            entry["metrics"] = {}
        _ensure_metric_fields(entry["metrics"])
        entry.setdefault("category", "未分类")
        entry.setdefault("published_at", datetime.date.today().strftime("%Y-%m-%d"))
        entry.setdefault("source", "manual")
        entry.setdefault("subjective_score", None)
        entry.setdefault("notes", "")
        entry_id = _save_validation_entry(entry)
        print(f"✅ Validation entry saved: {entry_id}")
        return

    # Interactive mode
    print("=== Risk Intel Phase 0 Validation ===")
    print()

    title = input("1. 文章标题: ").strip()
    if not title:
        print("Error: 文章标题不能为空", file=sys.stderr)
        sys.exit(1)

    pub_date = input(f"2. 发布时间 (YYYY-MM-DD) [{datetime.date.today()}]: ").strip()
    if not pub_date:
        pub_date = datetime.date.today().strftime("%Y-%m-%d")

    print("3. 分类:")
    for i, cat in enumerate(CATEGORIES, 1):
        print(f"   {i}. {cat}")
    cat_input = input(f"   选择 [1-6]: ").strip()
    if cat_input.isdigit() and 1 <= int(cat_input) <= 6:
        category = CATEGORIES[int(cat_input) - 1]
    else:
        category = "未分类"

    def _ask_int(prompt, default=0):
        val = input(prompt).strip()
        if not val:
            return default
        try:
            return int(val)
        except ValueError:
            return default

    views = _ask_int(f"4. 阅读量 [{0}]: ")
    reposts = _ask_int(f"5. 转发 [{0}]: ")
    comments = _ask_int(f"6. 评论 [{0}]: ")
    new_contacts = _ask_int(f"7. 新增好友 [{0}]: ")
    private_msgs = _ask_int(f"8. 私聊 [{0}]: ")
    group_shares = _ask_int(f"9. 群分享 [{0}]: ")
    consult_reqs = _ask_int(f"10. 咨询请求 [{0}]: ")

    score_input = input(f"11. 主观评分 (1-5) [留空跳过]: ").strip()
    subjective_score = None
    if score_input:
        try:
            s = int(score_input)
            if 1 <= s <= 5:
                subjective_score = s
        except ValueError:
            pass

    notes = input(f"12. 备注 [留空跳过]: ").strip()

    entry = {
        "article_title": title,
        "published_at": pub_date,
        "category": category,
        "source": "manual",
        "source_id": None,
        "metrics": {
            "views": views,
            "likes": 0,
            "reposts": reposts,
            "comments": comments,
            "new_contacts": new_contacts,
            "private_messages": private_msgs,
            "group_shares": group_shares,
            "consultation_requests": consult_reqs,
        },
        "subjective_score": subjective_score,
        "notes": notes,
    }

    entry_id = _save_validation_entry(entry)
    print(f"\n✅ Validation entry saved: {entry_id}")


def _ensure_metric_fields(metrics: dict):
    """Ensure all metric fields exist with defaults."""
    defaults = {"views": 0, "likes": 0, "reposts": 0, "comments": 0,
                "new_contacts": 0, "private_messages": 0, "group_shares": 0,
                "consultation_requests": 0}
    for k, v in defaults.items():
        metrics.setdefault(k, v)


def cmd_metrics(args):
    """Show current Phase 0 validation metrics."""
    logs = _load_validation_logs()
    if not logs:
        print("No validation data yet. Use `ri validate` to record entries.")
        return

    # Filter by category if specified
    if args.category:
        if args.category.isdigit():
            idx = int(args.category) - 1
            if 0 <= idx < len(CATEGORIES):
                cat_name = CATEGORIES[idx]
            else:
                cat_name = args.category
        else:
            cat_name = args.category
        logs = [e for e in logs if e.get("category") == cat_name]

    total = len(logs)
    total_views = sum(e.get("metrics", {}).get("views", 0) for e in logs)
    total_reposts = sum(e.get("metrics", {}).get("reposts", 0) for e in logs)
    total_pms = sum(e.get("metrics", {}).get("private_messages", 0) for e in logs)
    total_consults = sum(e.get("metrics", {}).get("consultation_requests", 0) for e in logs)
    scores = [e["subjective_score"] for e in logs if e.get("subjective_score") is not None]
    avg_score = round(sum(scores) / len(scores), 1) if scores else None

    if args.json:
        result = {
            "total_articles": total,
            "total_views": total_views,
            "total_reposts": total_reposts,
            "total_private_messages": total_pms,
            "total_consultation_requests": total_consults,
            "avg_score": avg_score,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    # Human-readable output
    print("=== Risk Intel Phase 0 Metrics ===\n")
    print(f"文章总数:    {total}")
    print(f"总阅读量:    {total_views}")
    print(f"总转发:      {total_reposts}")
    print(f"总私聊:      {total_pms}")
    print(f"咨询请求:    {total_consults}")
    print(f"平均评分:    {avg_score if avg_score else '-'}")
    print()

    # By category
    cat_counts = {}
    for e in logs:
        cat = e.get("category", "未分类")
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
    print("按分类:")
    print(f"  {'分类':<12} {'文章数':>6} {'占比':>8}")
    print(f"  {'-'*28}")
    for cat, count in sorted(cat_counts.items(), key=lambda x: -x[1]):
        pct = round(count / total * 100, 1)
        print(f"  {cat:<12} {count:>6} {pct:>7}%")
    print()

    # Top 5 by views
    def _sort_key(e, field):
        return e.get("metrics", {}).get(field, 0)
    top5_views = sorted(logs, key=lambda e: _sort_key(e, "views"), reverse=True)[:5]
    print("阅读量 Top 5:")
    for i, e in enumerate(top5_views, 1):
        views = e.get("metrics", {}).get("views", 0)
        title = e.get("article_title", "")
        print(f"  {i}. [{views}] {title}")
    print()

    # Top 5 by reposts
    top5_reposts = sorted(logs, key=lambda e: _sort_key(e, "reposts"), reverse=True)[:5]
    print("转发 Top 5:")
    for i, e in enumerate(top5_reposts, 1):
        reposts = e.get("metrics", {}).get("reposts", 0)
        title = e.get("article_title", "")
        print(f"  {i}. [{reposts}] {title}")
    print()

    if scores:
        print(f"主观评分: {avg_score}/5 (基于 {len(scores)} 条评分)")


def cmd_report(args):
    """Generate a monthly validation report."""
    month = args.month or datetime.date.today().strftime("%Y-%m")
    report = _gen_monthly_report(month)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"{month}.md"
    report_path.write_text(report, encoding="utf-8")
    print(f"Report generated: {report_path}")


# ─── Argument parser ─────────────────────────────────────────────────────────

def _add_subcommands(subparsers):
    """Define all subcommand parsers."""

    # status
    p = subparsers.add_parser("status", help="DB health + counts + recent ops")
    p.set_defaults(func=cmd_status)

    # import
    p = subparsers.add_parser("import", help="Import candidates from JSONL")
    p.add_argument("files", nargs="*", help="JSONL file(s) to import")
    p.add_argument("--dry-run", action="store_true", help="Validate only, no DB writes")
    p.add_argument("--verbose", action="store_true", help="Show detailed progress")
    p.set_defaults(func=cmd_import)

    # list
    p = subparsers.add_parser("list", help="List candidates")
    p.add_argument("--status", "-s", default="", help="Filter by status")
    p.add_argument("--category", "-c", default="", help="Filter by category")
    p.add_argument("--limit", "-l", type=int, default=30, help="Max rows (default: 30)")
    p.set_defaults(func=cmd_list)

    # show
    p = subparsers.add_parser("show", help="Show candidate details")
    p.add_argument("candidate_id", type=int, help="Candidate ID")
    p.set_defaults(func=cmd_show)

    # review
    p = subparsers.add_parser("review", help="Editorial recommendations (non-interactive)")
    p.add_argument("candidate_id", type=int, help="Candidate ID")
    p.set_defaults(func=cmd_review)

    # publish
    p = subparsers.add_parser("publish", help="Publish a candidate")
    p.add_argument("candidate_id", type=int, help="Candidate ID")
    p.add_argument("--dry-run", action="store_true", help="Show what would be published")
    p.set_defaults(func=cmd_publish)

    # export
    p = subparsers.add_parser("export", help="Export published output files")
    p.add_argument("candidate_id", type=int, help="Candidate ID")
    p.add_argument("channel", nargs="?", default="all",
                   choices=["wechat", "moments", "agent", "all"],
                   help="Output channel (default: all)")
    p.set_defaults(func=cmd_export)

    # weekly
    p = subparsers.add_parser("weekly", help="Weekly editorial recommendations")
    p.add_argument("--limit", "-l", type=int, default=20, help="Max candidates to evaluate")
    p.set_defaults(func=cmd_weekly)

    # daily
    p = subparsers.add_parser("daily", help="One-key daily summary (no import/publish)")
    p.add_argument("--limit", "-l", type=int, default=10, help="Max candidates to evaluate")
    p.set_defaults(func=cmd_daily)

    # wizard
    p = subparsers.add_parser("wizard", help="Interactive semi-automated review/publish flow")
    p.set_defaults(func=cmd_wizard)

    # operator
    p = subparsers.add_parser("operator", help="Semi-automated editorial workflow (auto chain)")
    p.add_argument("--limit", "-l", type=int, default=20, help="Max candidates to evaluate")
    p.set_defaults(func=cmd_operator)

    # extract
    p = subparsers.add_parser("extract", help="Extract knowledge from a candidate (calls extract_knowledge.py)")
    p.add_argument("candidate_id", type=int, help="Candidate ID from Editor DB")
    p.add_argument("--dry-run", action="store_true", help="Show classification only, no file output")
    p.set_defaults(func=cmd_extract)

    # extract-all
    p = subparsers.add_parser("extract-all", help="Batch extract knowledge from JSONL candidates")
    p.add_argument("--from", dest="from_file", required=True, help="JSONL file with candidate records")
    p.add_argument("--dry-run", action="store_true", help="Show classification only, no file output")
    p.set_defaults(func=cmd_extract_all)

    # knowledge-list
    p = subparsers.add_parser("knowledge-list", help="List all extracted knowledge events")
    p.set_defaults(func=cmd_knowledge_list)

    # knowledge-show
    p = subparsers.add_parser("knowledge-show", help="Show a knowledge event JSON")
    p.add_argument("event_id", help="Event filename or partial name to match")
    p.set_defaults(func=cmd_knowledge_show)

    # knowledge-llm
    p = subparsers.add_parser("knowledge-llm", help="Generate LLM extraction prompt for a candidate")
    p.add_argument("candidate_id", type=int, help="Candidate index in JSONL (1-based)")
    p.add_argument("--prompt-only", action="store_true", help="Save prompt+baseline+schema to output dir")
    p.add_argument("--output-dir", type=str, default=None,
                   help="Output directory for prompt artifacts (default: knowledge/events_llm_poc/<id>/)")
    p.set_defaults(func=cmd_knowledge_llm)

    # knowledge-apply
    p = subparsers.add_parser("knowledge-apply", help="Apply LLM output to V1 baseline and merge")
    p.add_argument("candidate_id", type=int, help="Candidate index in JSONL (1-based)")
    p.add_argument("llm_output", help="Path to LLM output JSON file")
    p.add_argument("--dry-run", action="store_true", help="Show changes without writing")
    p.add_argument("--output", "-o", type=str, default=None, help="Output path for merged event")
    p.set_defaults(func=cmd_knowledge_apply)

    # knowledge-diff
    p = subparsers.add_parser("knowledge-diff", help="Diff two knowledge event JSONs")
    p.add_argument("event_a", help="Path to first event JSON (or single file to auto-locate counterpart)")
    p.add_argument("event_b", nargs="?", default=None, help="Path to second event JSON (optional)")
    p.add_argument("--json", "-j", dest="json_output", action="store_true", help="Output as JSON")
    p.set_defaults(func=cmd_knowledge_diff)

    # intelligence
    p = subparsers.add_parser("intelligence", help="Generate intelligence briefs from knowledge events")
    p.add_argument("event_id", help="Knowledge event filename or partial name")
    p.add_argument("--format", "-f", type=str, default="all",
                   choices=["all", "analyst_note", "executive_brief", "weekly_insight", "wechat_draft",
                            "analyst", "executive", "weekly", "wechat"],
                   help="Output format (default: all)")
    p.add_argument("--prompt-only", action="store_true",
                   help="Output full intelligence JSON to stdout (for inspection/piping)")
    p.set_defaults(func=cmd_intelligence)

    # intelligence-weekly
    p = subparsers.add_parser("intelligence-weekly", help="Generate weekly insight from recent events")
    p.add_argument("--limit", "-l", type=int, default=10, help="Max recent events to include")
    p.set_defaults(func=cmd_intelligence_weekly)

    # intelligence-show
    p = subparsers.add_parser("intelligence-show", help="Show a generated intelligence brief")
    p.add_argument("intel_id", help="Intelligence ID or filename prefix")
    p.add_argument("--verbose", "-v", action="store_true", help="Show full JSON")
    p.set_defaults(func=cmd_intelligence_show)

    # intelligence-export
    p = subparsers.add_parser("intelligence-export", help="Export a single format markdown")
    p.add_argument("intel_id", help="Intelligence ID or filename prefix")
    p.add_argument("format", choices=["analyst", "executive", "weekly", "wechat"],
                   help="Format to export")
    p.add_argument("--output", "-o", type=str, default=None,
                   help="Output file path (default: print to stdout)")
    p.set_defaults(func=cmd_intelligence_export)

    # format-wechat
    p = subparsers.add_parser("format-wechat", help="Convert markdown article to WeChat-ready HTML")
    p.add_argument("markdown_file", help="Path to markdown file")
    p.add_argument("--output-dir", default=None, help="Output directory (default: outputs/)")
    p.set_defaults(func=cmd_format_wechat)

    # format-xhs
    p = subparsers.add_parser("format-xhs", help="Convert markdown article to Xiaohongshu-style post")
    p.add_argument("markdown_file", help="Path to markdown file")
    p.add_argument("--output-dir", default=None, help="Output directory (default: outputs/)")
    p.set_defaults(func=cmd_format_xhs)

    # visual (deprecated — use ChatGPT for image generation)
    p = subparsers.add_parser("visual", help="[DEPRECATED] Generate 3 visual images (cover/insight/action) for an event")
    p.add_argument("event_id", help="Knowledge event filename or prefix")
    p.add_argument("--output-dir", "-o", type=str, default=None,
                   help="Output directory (default: visual/outputs/<slug>)")
    p.set_defaults(func=cmd_visual)

    # visual-all (deprecated)
    p = subparsers.add_parser("visual-all", help="[DEPRECATED] Generate visuals for ALL knowledge events")
    p.set_defaults(func=cmd_visual_all)

    # validate (Phase 0)
    p = subparsers.add_parser("validate", help="Record a Phase 0 validation entry")
    p.add_argument("--batch", action="store_true", help="Read JSON entry from stdin")
    p.set_defaults(func=cmd_validate)

    # metrics (Phase 0)
    p = subparsers.add_parser("metrics", help="Show Phase 0 validation metrics")
    p.add_argument("--category", "-c", type=str, default=None,
                   help="Filter by category name or number")
    p.add_argument("--json", "-j", action="store_true",
                   help="Output as JSON")
    p.set_defaults(func=cmd_metrics)

    # report (Phase 0)
    p = subparsers.add_parser("report", help="Generate monthly validation report")
    p.add_argument("--month", "-m", type=str, default=None,
                   help="Month in YYYY-MM format (default: current)")
    p.set_defaults(func=cmd_report)


def main():
    parser = argparse.ArgumentParser(
        description="Risk Intel CLI — Local interface to Risk Intel Editor",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    subparsers = parser.add_subparsers(title="commands", dest="command")
    _add_subcommands(subparsers)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()
