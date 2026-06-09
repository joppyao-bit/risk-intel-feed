#!/usr/bin/env python3
"""
Risk Intel Editor — Candidate Pool → AI Analysis → Review → Publish

Usage:
  cd /path/to/agent-site
  python3 editor/app.py
  # Open http://127.0.0.1:5001/
"""

import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Optional

from flask import Flask, jsonify, render_template, request, redirect, url_for, flash
from markdown_it import MarkdownIt

# --- Paths ---
SITE_DIR = Path(__file__).resolve().parent.parent
EDITOR_DIR = Path(__file__).resolve().parent
DB_PATH = EDITOR_DIR / "editor.db"
POSTS_DIR = SITE_DIR / "posts"
OUTPUTS_DIR = SITE_DIR / "outputs"
CANDIDATES_DIR = SITE_DIR / "candidates"
BUILD_SCRIPT = SITE_DIR / "scripts" / "build_site.py"

app = Flask(__name__)
app.secret_key = "risk-intel-editor-dev"  # No auth, single user, dev-only
md = MarkdownIt()


# ─── Jinja2 filters ──────────────────────────────────────────────────────────

@app.template_filter("from_json")
def from_json_filter(val):
    if not val:
        return []
    try:
        return json.loads(val) if isinstance(val, str) else val
    except (json.JSONDecodeError, TypeError):
        return []


# ─── Database ────────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            source_url TEXT DEFAULT '',
            source_name TEXT DEFAULT 'manual',
            category TEXT DEFAULT 'other',
            raw_text TEXT DEFAULT '',
            status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER NOT NULL REFERENCES candidates(id),
            ai_summary TEXT DEFAULT '',
            ai_risk_level TEXT DEFAULT 'medium',
            ai_category TEXT DEFAULT '',
            ai_items_json TEXT DEFAULT '[]',
            ai_full_analysis TEXT DEFAULT '',
            model_used TEXT DEFAULT 'manual',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER NOT NULL REFERENCES candidates(id),
            human_verdict TEXT DEFAULT '',
            human_notes TEXT DEFAULT '',
            edited_title TEXT DEFAULT '',
            edited_body TEXT DEFAULT '',
            edited_items_json TEXT DEFAULT '[]',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS status_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER NOT NULL REFERENCES candidates(id),
            from_status TEXT DEFAULT '',
            to_status TEXT NOT NULL,
            note TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_candidates_status ON candidates(status);
        CREATE INDEX IF NOT EXISTS idx_analyses_candidate ON analyses(candidate_id);
        CREATE INDEX IF NOT EXISTS idx_reviews_candidate ON reviews(candidate_id);
        CREATE INDEX IF NOT EXISTS idx_status_logs_candidate ON status_logs(candidate_id);
        CREATE INDEX IF NOT EXISTS idx_status_logs_created ON status_logs(created_at);
    """)
    conn.commit()

    # Migration: add agent metadata columns (safe for existing DBs)
    new_columns = [
        "source_type TEXT DEFAULT 'manual'",
        "region TEXT DEFAULT ''",
        "tags TEXT DEFAULT '[]'",
        "initial_score REAL DEFAULT 0.0",
        "source_weight REAL DEFAULT 1.0",
        "relevance_reason TEXT DEFAULT ''",
        "published_at TEXT DEFAULT ''",
        "collected_at TEXT DEFAULT ''",
        "entities TEXT DEFAULT '[]'",
    ]
    for col_def in new_columns:
        col_name = col_def.split()[0]
        try:
            conn.execute(f"ALTER TABLE candidates ADD COLUMN {col_def}")
        except sqlite3.OperationalError:
            pass  # Column already exists
    conn.commit()
    conn.close()


# ─── Status logging ──────────────────────────────────────────────────────────

def log_status(candidate_id: int, to_status: str, note: str = "", from_status: str = ""):
    """Log a status transition for ops tracking."""
    conn = get_db()
    if not from_status:
        prev = conn.execute(
            "SELECT status FROM candidates WHERE id=?", (candidate_id,)
        ).fetchone()
        from_status = prev["status"] if prev else ""
    conn.execute(
        "INSERT INTO status_logs (candidate_id, from_status, to_status, note) VALUES (?, ?, ?, ?)",
        (candidate_id, from_status, to_status, note),
    )
    conn.commit()
    conn.close()


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.route("/editor/")
def dashboard():
    conn = get_db()
    counts = {}
    for s in ("candidate", "analyzed", "reviewed", "rejected", "published"):
        row = conn.execute("SELECT COUNT(*) as c FROM candidates WHERE status=?", (s,)).fetchone()
        counts[s] = row["c"] if row else 0

    recent = conn.execute(
        "SELECT c.*, a.ai_summary, r.human_verdict "
        "FROM candidates c "
        "LEFT JOIN analyses a ON a.candidate_id = c.id AND a.id = (SELECT MAX(id) FROM analyses WHERE candidate_id = c.id) "
        "LEFT JOIN reviews r ON r.candidate_id = c.id AND r.id = (SELECT MAX(id) FROM reviews WHERE candidate_id = c.id) "
        "ORDER BY c.updated_at DESC LIMIT 10"
    ).fetchall()

    # Ops stats
    total = sum(counts.values())
    ai_done = counts["analyzed"] + counts["reviewed"] + counts["published"]
    reviewed = counts["reviewed"] + counts["published"]
    rejected = counts["rejected"]

    # Daily stats (last 14 days)
    daily = conn.execute("""
        SELECT DATE(created_at) as day,
               COUNT(*) as total,
               SUM(CASE WHEN to_status='candidate' THEN 1 ELSE 0 END) as candidates,
               SUM(CASE WHEN to_status='published' THEN 1 ELSE 0 END) as published
        FROM status_logs
        WHERE created_at >= DATE('now', '-14 days')
        GROUP BY DATE(created_at)
        ORDER BY day DESC
    """).fetchall()

    conn.close()

    ops = {
        "total": total,
        "ai_analyzed": ai_done,
        "human_reviewed": reviewed,
        "rejected": rejected,
        "published": counts.get("published", 0),
        "daily": daily,
    }
    return render_template("editor/dashboard.html", counts=counts, ops=ops, recent=recent)


@app.route("/editor/candidates/")
def candidate_list():
    conn = get_db()
    status_filter = request.args.get("status", "all")
    if status_filter == "all":
        rows = conn.execute(
            "SELECT c.*, a.ai_summary, r.human_verdict "
            "FROM candidates c "
            "LEFT JOIN analyses a ON a.candidate_id = c.id AND a.id = (SELECT MAX(id) FROM analyses WHERE candidate_id = c.id) "
            "LEFT JOIN reviews r ON r.candidate_id = c.id AND r.id = (SELECT MAX(id) FROM reviews WHERE candidate_id = c.id) "
            "ORDER BY c.updated_at DESC"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT c.*, a.ai_summary, r.human_verdict "
            "FROM candidates c "
            "LEFT JOIN analyses a ON a.candidate_id = c.id AND a.id = (SELECT MAX(id) FROM analyses WHERE candidate_id = c.id) "
            "LEFT JOIN reviews r ON r.candidate_id = c.id AND r.id = (SELECT MAX(id) FROM reviews WHERE candidate_id = c.id) "
            "WHERE c.status=? ORDER BY c.updated_at DESC", (status_filter,)
        ).fetchall()
    conn.close()
    return render_template("editor/candidates.html", rows=rows, current_filter=status_filter)


@app.route("/editor/candidate/new", methods=["GET", "POST"])
def candidate_new():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Title is required", "error")
            return render_template("editor/candidate_form.html")

        conn = get_db()
        cur = conn.execute(
            "INSERT INTO candidates (title, source_url, source_name, category, raw_text, status) VALUES (?, ?, ?, ?, ?, 'candidate')",
            (title, request.form.get("source_url", ""), request.form.get("source_name", "manual"),
             request.form.get("category", "other"), request.form.get("raw_text", "")),
        )
        cid = cur.lastrowid
        conn.commit()
        conn.close()
        log_status(cid, "candidate", "New signal added")
        flash("Candidate added", "success")
        return redirect(url_for("candidate_list"))

    return render_template("editor/candidate_form.html")


@app.route("/editor/candidate/<int:candidate_id>")
def candidate_view(candidate_id):
    conn = get_db()
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,)).fetchone()
    if not c:
        flash("Candidate not found", "error")
        return redirect(url_for("candidate_list"))

    analysis = conn.execute(
        "SELECT * FROM analyses WHERE candidate_id=? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()

    review = conn.execute(
        "SELECT * FROM reviews WHERE candidate_id=? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()

    conn.close()
    return render_template("editor/candidate.html", c=c, analysis=analysis, review=review)


@app.route("/editor/analyze/<int:candidate_id>", methods=["POST"])
def analyze(candidate_id):
    conn = get_db()
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,)).fetchone()
    if not c:
        flash("Candidate not found", "error")
        return redirect(url_for("candidate_list"))

    # Generate AI analysis (local, no API call — manual/rule-based for MVP)
    raw = c["raw_text"] or c["title"]
    summary = _auto_summarize(raw)
    risk_level = _auto_risk_level(raw)
    category = c["category"] if c["category"] != "other" else _auto_category(raw)
    items = _auto_extract_items(raw, risk_level)

    old_status = c["status"]
    conn.execute(
        "INSERT INTO analyses (candidate_id, ai_summary, ai_risk_level, ai_category, ai_items_json, ai_full_analysis, model_used) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (candidate_id, summary, risk_level, category, json.dumps(items, ensure_ascii=False),
         f"Auto-generated summary from raw text.\n\nSource: {c['source_url'] or 'manual'}\n\nRaw: {raw[:500]}", "rule-based"),
    )
    conn.execute("UPDATE candidates SET status='analyzed', updated_at=CURRENT_TIMESTAMP WHERE id=?", (candidate_id,))
    conn.commit()
    conn.close()

    log_status(candidate_id, "analyzed", "AI analysis completed", from_status=old_status)

    flash("AI analysis generated", "success")
    return redirect(url_for("candidate_view", candidate_id=candidate_id))


@app.route("/editor/review/<int:candidate_id>", methods=["GET", "POST"])
def review(candidate_id):
    conn = get_db()
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,)).fetchone()
    if not c:
        flash("Candidate not found", "error")
        return redirect(url_for("candidate_list"))

    analysis = conn.execute(
        "SELECT * FROM analyses WHERE candidate_id=? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()

    existing_review = conn.execute(
        "SELECT * FROM reviews WHERE candidate_id=? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()

    if request.method == "POST":
        verdict = request.form.get("verdict", "")
        notes = request.form.get("notes", "")
        edited_title = request.form.get("edited_title", c["title"])
        edited_body = request.form.get("edited_body", "")
        edited_items_raw = request.form.get("edited_items", "[]")

        try:
            edited_items = json.loads(edited_items_raw)
        except json.JSONDecodeError:
            edited_items = []

        if existing_review:
            conn.execute(
                "UPDATE reviews SET human_verdict=?, human_notes=?, edited_title=?, edited_body=?, edited_items_json=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (verdict, notes, edited_title, edited_body, json.dumps(edited_items, ensure_ascii=False), existing_review["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO reviews (candidate_id, human_verdict, human_notes, edited_title, edited_body, edited_items_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (candidate_id, verdict, notes, edited_title, edited_body, json.dumps(edited_items, ensure_ascii=False)),
            )

        new_status = "reviewed"
        if verdict == "accept":
            new_status = "reviewed"
        elif verdict == "reject":
            new_status = "rejected"

        old_status = c["status"]
        conn.execute("UPDATE candidates SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_status, candidate_id))
        conn.commit()
        conn.close()

        log_status(candidate_id, new_status, notes or verdict, from_status=old_status)

        flash("Review saved", "success")
        return redirect(url_for("candidate_view", candidate_id=candidate_id))

    conn.close()
    return render_template("editor/review.html", c=c, analysis=analysis, review=existing_review)


@app.route("/editor/publish/<int:candidate_id>", methods=["POST"])
def publish(candidate_id):
    conn = get_db()
    c = conn.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,)).fetchone()
    if not c:
        flash("Candidate not found", "error")
        return redirect(url_for("candidate_list"))

    review = conn.execute(
        "SELECT * FROM reviews WHERE candidate_id=? AND human_verdict='accept' ORDER BY created_at DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()

    if not review:
        flash("Cannot publish: no accepted review found", "error")
        return redirect(url_for("candidate_view", candidate_id=candidate_id))

    analysis = conn.execute(
        "SELECT * FROM analyses WHERE candidate_id=? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()

    # Build post files
    title = review["edited_title"] or c["title"]
    body = review["edited_body"] or c["raw_text"] or c["title"]
    try:
        items = json.loads(review["edited_items_json"]) if review["edited_items_json"] else []
    except json.JSONDecodeError:
        items = []

    now = datetime.datetime.now()
    slug = now.strftime("%Y-%m-%d-%H%M%S") + f"-risk-post"

    # Determine topics from items
    topics = list(set(it.get("tags", [None])[0] if it.get("tags") else "risk" for it in items)) if items else ["risk"]

    # Write JSON
    post_json = {
        "title": title,
        "body": body,
        "date": now.strftime("%Y-%m-%d"),
        "topics": topics,
        "items": items,
        "source": "editor",
    }

    # Generate markdown version
    md_body_lines = [f"# {title}", "", body, ""]
    if items:
        md_body_lines.append("---")
        md_body_lines.append("### Risk Items")
        for it in items:
            level_icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(it.get("risk_level", ""), "⚪")
            md_body_lines.append(f"- {level_icon} **{it.get('risk_label', 'risk')}** ({it.get('risk_level', '')}): {it.get('summary', '')}")
            for ev in it.get("evidence", []):
                md_body_lines.append(f"  - {ev}")
    md_body_lines.append("")
    md_body_lines.append(f"---")
    md_body_lines.append(f"*Published: {now.strftime('%Y-%m-%d %H:%M')} | Source: Risk Intel Editor*")

    json_path = POSTS_DIR / f"{slug}.json"
    md_path = POSTS_DIR / f"{slug}.md"

    try:
        json_path.write_text(json.dumps(post_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        md_path.write_text("\n".join(md_body_lines) + "\n", encoding="utf-8")
    except Exception as e:
        flash(f"Failed to write post files: {e}", "error")
        conn.close()
        return redirect(url_for("candidate_view", candidate_id=candidate_id))

    # Run build
    try:
        result = subprocess.run(
            [sys.executable, str(BUILD_SCRIPT)],
            cwd=str(SITE_DIR),
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode != 0:
            flash(f"Build script failed (exit {result.returncode}): {result.stderr[:200]}", "warning")
        else:
            flash("Build successful", "success")
    except subprocess.TimeoutExpired:
        flash("Build script timed out", "warning")
    except Exception as e:
        flash(f"Build error: {e}", "warning")

    # ── Multi-channel outputs ────────────────────────────────────────────
    out_dir = OUTPUTS_DIR / slug
    try:
        out_dir.mkdir(parents=True, exist_ok=True)

        # Convert sqlite3.Row to dict for template-like access
        c_dict = dict(c) if c else {}
        analysis_dict = dict(analysis) if analysis else {}
        review_dict = dict(review) if review else {}

        # Derive final risk level from human-edited items, fallback to analysis
        item_levels = [it.get("risk_level", "") for it in items if it.get("risk_level")]
        if "high" in item_levels:
            final_risk_level = "high"
        elif "medium" in item_levels:
            final_risk_level = "medium"
        elif "low" in item_levels:
            final_risk_level = "low"
        else:
            final_risk_level = analysis_dict.get("ai_risk_level", "medium")

        # 1. agent.json — structured knowledge for agent retrieval
        agent = _generate_agent_json(title, now, c_dict, analysis_dict, review_dict, items, slug, final_risk_level)
        (out_dir / "agent.json").write_text(
            json.dumps(agent, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        # 2. wechat.md — Chinese industry observation
        wechat = _generate_wechat_md(title, c_dict, analysis_dict, review_dict, items, now, final_risk_level)
        (out_dir / "wechat.md").write_text(wechat, encoding="utf-8")

        # 3. moments.txt — WeChat Moments short post
        moments = _generate_moments_txt(title, c_dict, analysis_dict, review_dict, items, final_risk_level)
        (out_dir / "moments.txt").write_text(moments, encoding="utf-8")

        flash(f"Multi-channel outputs written to outputs/{slug}/", "success")
    except Exception as e:
        flash(f"Multi-channel output error: {e}", "warning")

    old_status = c["status"]
    conn.execute("UPDATE candidates SET status='published', updated_at=CURRENT_TIMESTAMP WHERE id=?", (candidate_id,))
    conn.commit()
    conn.close()

    log_status(candidate_id, "published", f"Published as {slug}", from_status=old_status)

    flash(f"Published: {slug}", "success")
    return redirect(url_for("candidate_view", candidate_id=candidate_id))


# ─── API routes ─────────────────────────────────────────────────────────────

@app.route("/editor/api/candidate/<int:candidate_id>/logs")
def api_status_logs(candidate_id):
    conn = get_db()
    rows = conn.execute(
        "SELECT id, from_status, to_status, note, created_at FROM status_logs WHERE candidate_id=? ORDER BY created_at ASC",
        (candidate_id,),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ─── Import routes (Agent-assisted ingestion) ────────────────────────────────

@app.route("/editor/import/")
def import_list():
    """List available JSONL candidate files and show import status."""
    files = []
    if CANDIDATES_DIR.exists():
        for f in sorted(CANDIDATES_DIR.glob("import_*.jsonl"), reverse=True):
            stat = f.stat()
            files.append({
                "name": f.name,
                "size": stat.st_size,
                "mtime": datetime.datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "imported": False,
            })

    # Count agent-sourced candidates in DB
    conn = get_db()
    agent_count = conn.execute(
        "SELECT COUNT(*) as c FROM candidates WHERE source_type != 'manual'"
    ).fetchone()["c"]
    total_candidates = conn.execute(
        "SELECT COUNT(*) as c FROM candidates"
    ).fetchone()["c"]
    conn.close()

    return render_template(
        "editor/import.html",
        files=files,
        agent_count=agent_count,
        total_candidates=total_candidates,
    )


@app.route("/editor/import/<filename>", methods=["POST"])
def import_execute(filename):
    """Execute import of a specific JSONL file into the Candidate Pool."""
    if not filename.endswith(".jsonl"):
        flash("Invalid file type", "error")
        return redirect(url_for("import_list"))

    filepath = CANDIDATES_DIR / filename
    if not filepath.exists():
        flash(f"File not found: {filename}", "error")
        return redirect(url_for("import_list"))

    # Import logic (inline, mirrors scripts/import_candidates.py)
    try:
        text = filepath.read_text(encoding="utf-8")
    except Exception as e:
        flash(f"Cannot read file: {e}", "error")
        return redirect(url_for("import_list"))

    entries = []
    errors = []
    for i, line in enumerate(text.strip().split("\n"), 1):
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"Line {i}: JSON parse error — {e}")
            continue
        if not entry.get("title") or not entry.get("source"):
            errors.append(f"Line {i}: missing required field 'title' or 'source'")
            continue
        entries.append(entry)

    if errors:
        for err in errors:
            flash(err, "warning")

    if not entries:
        flash("No valid entries found in file", "error")
        return redirect(url_for("import_list"))

    # Connect to DB and import
    conn = get_db()
    existing_urls = set(
        r["source_url"] for r in conn.execute(
            "SELECT source_url FROM candidates WHERE source_url != ''"
        ).fetchall()
    )
    existing_titles = [r["title"].strip().lower() for r in conn.execute("SELECT title FROM candidates").fetchall()]

    inserted = 0
    skipped_url = 0
    skipped_title = 0

    for entry in entries:
        title = entry["title"].strip()
        source_url = entry.get("source_url", "").strip()
        category = "other"
        t = (title + " " + entry.get("raw_summary", "")).lower()
        for kw, cat in [("stablecoin","stablecoin"),("card","card"),("chargeback","card"),
                         ("cross-border","crossborder"),("msb","msb"),("kyb","kyb"),
                         ("aml","aml"),("fatf","aml"),("sanctions","aml")]:
            if kw in t:
                category = cat
                break

        # Dedup
        if source_url and source_url in existing_urls:
            skipped_url += 1
            continue
        title_lower = title.lower()
        if title_lower in existing_titles:
            skipped_title += 1
            continue
        # Fuzzy title dedup
        title_words = set(title_lower.split())
        dup_found = False
        if len(title_words) > 2:
            for old in existing_titles:
                old_words = set(old.split())
                if len(old_words) > 2:
                    overlap = len(title_words & old_words) / min(len(title_words), len(old_words))
                    if overlap >= 0.6:
                        skipped_title += 1
                        dup_found = True
                        break
        if dup_found:
            continue

        raw_summary = entry.get("raw_summary", "").strip() or title
        region = json.dumps(entry.get("region", []), ensure_ascii=False) if isinstance(entry.get("region"), list) else (entry.get("region", "") or "")
        tags = json.dumps(entry.get("tags", []), ensure_ascii=False) if isinstance(entry.get("tags"), list) else "[]"
        entities = json.dumps(entry.get("entities", []), ensure_ascii=False) if isinstance(entry.get("entities"), list) else "[]"

        conn.execute(
            """INSERT INTO candidates
               (title, source_url, source_name, category, raw_text, status,
                source_type, region, tags, initial_score, source_weight,
                relevance_reason, published_at, collected_at, entities)
               VALUES (?, ?, ?, ?, ?, 'candidate',
                       ?, ?, ?, ?, ?,
                       ?, ?, ?, ?)""",
            (
                title, source_url, entry.get("source", "agent"), category, raw_summary,
                entry.get("source_type", "agent"),
                region, tags,
                entry.get("initial_score", 0.0), entry.get("source_weight", 1.0),
                entry.get("relevance_reason", ""),
                entry.get("published_at", ""), entry.get("collected_at", ""),
                entities,
            ),
        )
        existing_titles.append(title_lower)
        if source_url:
            existing_urls.add(source_url)
        inserted += 1

    conn.commit()
    conn.close()

    flash(f"Imported {inserted} candidate(s) from {filename}", "success")
    if skipped_url:
        flash(f"Skipped {skipped_url} (duplicate URL)", "info")
    if skipped_title:
        flash(f"Skipped {skipped_title} (duplicate title)", "info")
    return redirect(url_for("candidate_list"))


# ─── Import helper (for scripts/import_candidates.py compatibility) ─────────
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


# ─── Helper functions (rule-based "AI" for MVP) ────────────────────────────

def _auto_summarize(text: str) -> str:
    """Generate a 1-sentence summary from raw text (rule-based)."""
    text = text.strip()
    if len(text) < 60:
        return text
    # Take first sentence
    for sep in ("。", ". ", "！", "！", "\n"):
        if sep in text:
            return text.split(sep)[0][:120] + "."
    return text[:120] + "..."


def _auto_risk_level(text: str) -> str:
    """Heuristic risk level based on keywords."""
    high_words = ["exploit", "hack", "breach", "漏洞", "攻击", "盗窃", "fraud", "scam", " laundering", "sanctions"]
    low_words = ["update", "guidance", "consultation", "proposal", "draft", "讨论", "征求意见"]
    t = text.lower()
    for w in high_words:
        if w in t:
            return "high"
    for w in low_words:
        if w in t:
            return "low"
    return "medium"


def _auto_category(text: str) -> str:
    """Heuristic category."""
    t = text.lower()
    if any(w in t for w in ["stablecoin", "usdt", "usdc", "储备", "reserve"]):
        return "stablecoin"
    if any(w in t for w in ["card", "chargeback", "acquiring", "visa", "mastercard", "外卡", "收单"]):
        return "card"
    if any(w in t for w in ["cross-border", "跨境", "remittance", "汇款", "fx"]):
        return "crossborder"
    if any(w in t for w in ["msb", "mso", "license", "牌照", "海关"]):
        return "msb"
    if any(w in t for w in ["kyb", "onboarding", "due diligence", "尽调"]):
        return "kyb"
    if any(w in t for w in ["aml", "transaction monitoring", "screening", "制裁", "ofac"]):
        return "aml"
    return "other"


def _auto_extract_items(text: str, risk_level: str) -> list[dict]:
    """Extract risk items from raw text (rule-based)."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    items = []
    for line in lines[:5]:
        if len(line) < 20:
            continue
        item = {
            "id": f"RI-{datetime.datetime.now().strftime('%Y%m%d')}-{len(items)+1:04d}",
            "type": "observation",
            "risk_label": _auto_category(line),
            "risk_level": risk_level,
            "summary": line[:120],
            "evidence": [],
            "tags": [_auto_category(line)],
            "source": "editor",
        }
        items.append(item)
    return items


# ─── Multi-channel output generators ─────────────────────────────────────────

def _guess_region(text: str) -> list[str]:
    """Identify relevant regions from text using entity/agency recognition.

    Uses word-boundary matching for short terms to avoid false positives.
    Returns up to 3 most relevant regions, or ['Unknown'] if nothing matched.
    """
    t = text.lower()
    regions = []

    # HKMA / Hong Kong
    if re.search(r'\bhkma\b', t) or re.search(r'hong\s*kong', t) or "香港" in t:
        regions.append("HK")

    # MAS / Singapore
    if re.search(r'\bmas\b', t) and any(w in t for w in ["singapore", "新加坡", "monetary"]):
        regions.append("SG")
    if re.search(r'\bsingapore\b', t) or "新加坡" in t:
        if "SG" not in regions:
            regions.append("SG")

    # US regulators / United States
    us_agencies = ["finCEN", "ofac", "cfpb", "federal reserve", "us treasury",
                   " united states", "ussec", "us cftc"]
    if any(w in t for w in us_agencies) or re.search(r'\bunited\s*states\b', t):
        regions.append("US")

    # EU
    if re.search(r'\be[uc]b\b', t) or re.search(r'\beuropean\s+(union|commission|central)\b', t) or "欧盟" in t:
        regions.append("EU")

    # UK (add explicit checks)
    if re.search(r'\bfca\b', t) or re.search(r'\bbank\s*of\s*england\b', t) or "英国" in t:
        regions.append("UK")

    # India
    if re.search(r'\brbi\b', t) or "印度" in t:
        regions.append("IN")

    # Global bodies
    if re.search(r'\bfatf\b', t):
        regions.append("global")

    if not regions:
        regions.append("Unknown")
    return regions[:3]


def _generate_agent_json(title: str, now: datetime.datetime, c: dict, analysis: Optional[dict],
                         review: dict, items: list[dict], slug: str,
                         risk_level: str = "medium") -> dict:
    """Generate structured agent.json for agent retrieval and QA."""
    date_str = now.strftime("%Y-%m-%d")
    category = analysis["ai_category"] if analysis else c["category"]
    summary = analysis["ai_summary"] if analysis else ""
    raw_text = review["edited_body"] or c["raw_text"] or title

    # Build why_it_matters from risk items
    why_lines = [it.get("summary", "") for it in items[:3]]
    why_it_matters = " ".join(why_lines) if why_lines else summary

    # Region
    region = _guess_region(raw_text + " " + title + " " + (c.get("source_url", "") or ""))

    # Related entities from source
    related = []
    if c.get("source_name"):
        related.append({"type": "source", "name": c["source_name"], "role": "publisher"})
    if c.get("source_url"):
        related.append({"type": "source", "name": c["source_url"], "role": "url"})

    # Compliance notes
    compliance_tags = []
    if category in ("aml", "kyb"):
        compliance_tags.append("regulatory_compliance")
    if category == "stablecoin":
        compliance_tags.append("crypto_asset_regulation")
    if category == "card":
        compliance_tags.append("payment_card_rules")
    if category == "crossborder":
        compliance_tags.append("cross_border_payments")
    if category == "msb":
        compliance_tags.append("money_services_business")

    return {
        "title": title,
        "date": date_str,
        "source": {
            "name": c.get("source_name", "manual"),
            "url": c.get("source_url", ""),
            "category": category,
        },
        "region": region,
        "topic_tags": [category] + compliance_tags,
        "risk_level": risk_level,
        "summary": summary,
        "why_it_matters": why_it_matters,
        "business_impact": f"Signals {risk_level}-priority adjustment in {category} operations. "
                           f"Relevant to compliance, risk, and product teams monitoring {', '.join(region)} regulatory developments.",
        "compliance_notes": f"Category: {category.upper()}. "
                            f"Risk level: {risk_level}. "
                            f"Source credibility: manual editorial review.",
        "related_entities": related,
        "publish_status": "published",
        "publish_timestamp": now.strftime("%Y-%m-%dT%H:%M:%S"),
        "slug": slug,
    }


def _generate_wechat_md(title: str, c: dict, analysis: Optional[dict],
                        review: dict, items: list[dict], now: datetime.datetime,
                        risk_level: str = "medium") -> str:
    """Generate a WeChat-friendly Chinese industry observation article (≤800 chars)."""
    date_str = now.strftime("%Y-%m-%d")
    category = analysis["ai_category"] if analysis else c["category"]
    risk_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(risk_level, "⚪")
    raw_text = review["edited_body"] or c["raw_text"] or title
    source_name = c.get("source_name", "行业消息")

    # Category emoji
    cat_emoji_map = {
        "stablecoin": "💎", "card": "💳", "crossborder": "🌐",
        "msb": "🏦", "kyb": "🔍", "aml": "🛡️",
    }
    cat_emoji = cat_emoji_map.get(category, "📌")

    # Build content sections
    event_desc = raw_text[:300].rstrip(".!。") + "。"

    # Impact analysis
    impact_map = {
        "stablecoin": "稳定币储备规则的调整直接影响发币机构的资金效率和合规成本，"
                      "也对上下游的承兑商、做市商和交易所产生连锁反应。",
        "card": "卡收单规则的更新将影响商户手续费定价、拒付处理流程和风险准备金要求，"
                "收单机构和独立销售组织（ISO）需在过渡期完成系统升级。",
        "crossborder": "跨境汇款监管的变化要求支付机构重新评估结算通道和合规流程，"
                       "可能缩短资金到账时间或增加报告义务。",
        "msb": "MSB/MSO 牌照和监管更新对汇款公司、外币兑换机构的运营资质提出更高要求，"
               "合规成本可能进一步上升。",
        "kyb": "KYB 尽调标准的强化意味着商户准入周期延长，"
               "但有助于降低虚假商户和洗钱风险。",
        "aml": "AML 监控和制裁筛查要求的升级将增加交易监控系统的负担，"
               "STR 报告频率可能显著提高。",
        "other": "这一动态值得从事跨境支付和合规的从业者密切关注，"
                 "建议评估对现有业务的实际影响。",
    }
    impact = impact_map.get(category, impact_map["other"])

    # My observations — more conversational, first-person
    observation = (f"最近{category}领域出了个值得关注的动态。"
                   f"从行业操作角度看，这个信号与近期的监管趋势是一致的。"
                   f"建议从业者们关注实施细则和过渡期安排，提前准备起来。")

    # Risk warnings from items
    risk_warnings = []
    for it in items[:3]:
        lvl = it.get("risk_level", "")
        icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(lvl, "⚪")
        risk_warnings.append(f"- {icon} {it.get('summary', '')[:120]}")
    risk_section = "\n".join(risk_warnings) if risk_warnings else "- ⚪ 暂无具体风险提示，请结合实际情况判断。"

    body = (
        f"{cat_emoji} **{title}**\n\n"
        f"> {date_str} | {risk_emoji} {risk_level.upper()} | {source_name}\n\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f"📋 **事件**\n\n"
        f"{event_desc}\n\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f"🎯 **影响**\n\n"
        f"{impact}\n\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f"👁️ **我的观察**\n\n"
        f"{observation}\n\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f"⚠️ **风险提示**\n\n"
        f"{risk_section}\n\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f"—— Risk Intel 主理人\n"
    )

    # Enforce ~800 char limit by truncating observation if needed
    if len(body) > 800:
        excess = len(body) - 780
        # Trim observation section
        obs_marker = "👁️ **我的观察**\n\n"
        if obs_marker in body:
            before, after = body.split(obs_marker, 1)
            obs_line = after.split("\n\n")[0]
            trimmed = obs_line[:len(obs_line) - excess - 20] + "……"
            body = before + obs_marker + trimmed + "\n\n" + "\n\n".join(after.split("\n\n")[1:])

    return body


def _truncate_at_boundary(text: str, max_len: int) -> str:
    """Truncate text at sentence or word boundary, never mid-word."""
    if len(text) <= max_len:
        return text
    # Try sentence boundary first (。！？.!? followed by space or end)
    for sep in ("。", "！", "？", ". ", "! ", "? "):
        idx = text.rfind(sep, 0, max_len)
        if idx > max_len * 0.3:  # only use if substantial content remains
            return text[:idx + len(sep)].rstrip() + "……"
    # Try last space within limit
    space_idx = text.rfind(" ", 0, max_len)
    if space_idx > max_len * 0.3:
        return text[:space_idx].rstrip(",. ") + "……"
    # Fallback: hard cut at word boundary near limit
    cut = max_len - 3
    while cut > 0 and text[cut] != " ":
        cut -= 1
    if cut > 0:
        return text[:cut].rstrip(",. ") + "……"
    return text[:max_len - 3] + "……"


def _generate_moments_txt(title: str, c: dict, analysis: Optional[dict],
                          review: dict, items: list[dict],
                          risk_level: str = "medium") -> str:
    """Generate a WeChat Moments short post (≤300 chars), conversational tone.
    No hashtags, no hard truncation mid-word or mid-sentence.
    """
    category = analysis["ai_category"] if analysis else c["category"]
    raw_text = review["edited_body"] or c["raw_text"] or title
    source_name = c.get("source_name", "行业消息")

    # Category emoji
    cat_emoji = {
        "stablecoin": "💎", "card": "💳", "crossborder": "🌐",
        "msb": "🏦", "kyb": "🔍", "aml": "🛡️",
    }.get(category, "📌")

    # Risk tag
    risk_tag = {"high": "【重要】", "medium": "【关注】", "low": "【参考】"}.get(risk_level, "")

    # Core message — take first complete sentence up to ~200 chars
    core = raw_text.strip()
    # Find first sentence end
    for sep in ("。", ". ", "！", "?\n"):
        if sep in core:
            core = core.split(sep)[0] + sep.replace(" ", "")
            break
    if len(core) > 200:
        core = _truncate_at_boundary(core, 200)

    # Signature line — natural, no hashtags
    signature = f"——来自 {source_name} 的风险情报"

    # Build moments text
    text = f"{risk_tag}{cat_emoji} {core}\n\n{signature}"

    # Enforce 300 char limit at word boundary
    if len(text) > 300:
        # First try shortening the core
        excess = len(text) - 290
        target_core_len = max(len(core) - excess - 10, 40)
        core = _truncate_at_boundary(raw_text.strip(), target_core_len)
        text = f"{risk_tag}{cat_emoji} {core}\n\n{signature}"

    # Final safety: if still over, hard word-boundary truncate
    if len(text) > 300:
        text = _truncate_at_boundary(text, 300)

    return text


# ─── Boot ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    print(f"Risk Intel Editor starting...")
    print(f"  Database: {DB_PATH}")
    print(f"  Posts dir: {POSTS_DIR}")
    print(f"  URL: http://127.0.0.1:5001/editor/")
    app.run(host="127.0.0.1", port=5001, debug=True)
