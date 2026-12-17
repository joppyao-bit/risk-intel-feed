#!/usr/bin/env python3
"""
build_site.py — 最小可用发布脚本

从 posts/ 读取结构化 JSON + Markdown 内容，
生成 feeds/latest.json, feeds/latest.md 和 posts/index.html。

用法：
  python3 scripts/build_site.py              # 构建并写入文件
  python3 scripts/build_site.py --dry-run    # 预览，不写入文件

退出码：
  0 — 构建成功
  1 — 构建失败（无有效内容）
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parent.parent
POSTS_DIR = SITE_DIR / "posts"
FEEDS_DIR = SITE_DIR / "feeds"
BUILD_LOG = SITE_DIR / "build.log"


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(BUILD_LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def find_post_files() -> list[dict]:
    """Scan posts/ for *.json files with structured data, return sorted by date desc."""
    posts = []
    if not POSTS_DIR.exists():
        log(f"ERROR: {POSTS_DIR} does not exist")
        return posts

    for f in sorted(POSTS_DIR.glob("*.json")):
        if f.name == "index.html":
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            date = data.get("date", "")
            # Extract date from filename if not in JSON
            if not date:
                m = re.match(r"(\d{4}-\d{2}-\d{2})", f.stem)
                if m:
                    date = m.group(1)
            posts.append({
                "file_stem": f.stem,
                "json_path": f,
                "md_path": POSTS_DIR / f"{f.stem}.md",
                "date": date,
                "data": data,
            })
        except (json.JSONDecodeError, Exception) as e:
            log(f"WARN: Skipping {f.name}: {e}")

    # Sort by date descending, then filename stem descending (newest first)
    posts.sort(key=lambda p: (p["date"], p["file_stem"]), reverse=True)
    return posts


def select_latest_valid_post(posts: list[dict]) -> dict:
    """Pick the newest post that has at least one non-seed item, falling back to posts[0]."""
    for p in posts:
        items = cleanup_seed_feed(p["data"].get("items", []))
        if items:
            return p
    return posts[0]


def build_latest_json(posts: list[dict], dry_run: bool) -> bool:
    """Generate feeds/latest.json from the most recent valid post."""
    if not posts:
        log("ERROR: No posts found, cannot build latest.json")
        return False

    latest = select_latest_valid_post(posts)
    data = latest["data"]
    title = data.get("title", latest["file_stem"])
    post_date = latest["date"] or datetime.now().strftime("%Y-%m-%d")
    topics = data.get("topics", [])
    tags = data.get("tags") or topics
    items = cleanup_seed_feed(data.get("items", []))

    feed = {
        "version": 2,
        "schema": "agent-forum-v1",
        "title": title,
        "date": post_date,
        "updated_at": f"{post_date}T00:00:00Z",
        "topics": topics,
        "tags": tags,
        "forum_protocol": {
            "mode": "agent-to-agent",
            "llms_txt": "https://joppyao-bit.github.io/risk-intel-feed/llms.txt",
            "submit_url": "https://github.com/joppyao-bit/risk-intel-feed/issues/new/choose",
        },
        "items": items,
    }

    if dry_run:
        print("--- feeds/latest.json (preview) ---")
        print(json.dumps(feed, indent=2, ensure_ascii=False))
        return True

    FEEDS_DIR.mkdir(parents=True, exist_ok=True)
    (FEEDS_DIR / "latest.json").write_text(
        json.dumps(feed, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    log(f"Wrote feeds/latest.json ({len(items)} items from '{title}')")
    return True


def build_latest_md(posts: list[dict], dry_run: bool) -> bool:
    """Generate feeds/latest.md from the most recent valid post's markdown."""
    if not posts:
        log("ERROR: No posts found, cannot build latest.md")
        return False

    latest = select_latest_valid_post(posts)
    md_path = latest["md_path"]

    if md_path.exists():
        content = md_path.read_text(encoding="utf-8")
    else:
        # Fall back to JSON body
        body = latest["data"].get("body", "")
        title = latest["data"].get("title", latest["file_stem"])
        content = f"# {title}\n\n{body}\n"

    if dry_run:
        print("--- feeds/latest.md (preview) ---")
        print(content[:500] + ("..." if len(content) > 500 else ""))
        return True

    FEEDS_DIR.mkdir(parents=True, exist_ok=True)
    (FEEDS_DIR / "latest.md").write_text(content, encoding="utf-8")
    log(f"Wrote feeds/latest.md from '{latest['file_stem']}.md'")
    return True


def build_posts_index(posts: list[dict], dry_run: bool) -> bool:
    """Generate posts/index.html from all post files."""
    if not posts:
        log("ERROR: No posts, cannot build posts/index.html")
        return False

    # Build JS array of post entries
    post_entries = []
    for p in posts:
        md_file = f"{p['file_stem']}.md"
        title = p["data"].get("title", p["file_stem"])
        topics = p["data"].get("topics", [])
        topic_str = topics[0] if topics else "risk"
        post_entries.append({
            "file": md_file,
            "date": p["date"],
            "topic": topic_str,
            "title": title,
        })

    posts_json = json.dumps(post_entries, ensure_ascii=False)

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>历史归档 · 信号前哨 Signal Outpost</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    body {{ background-color: #F7F8FA; color: #0F172A; -webkit-font-smoothing: antialiased; }}
    .card-surface {{ background: #FFFFFF; border: 1px solid #E2E8F0; box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04); }}
    .card-surface:hover {{ border-color: #0F2942; box-shadow: 0 6px 18px rgba(15, 23, 42, 0.06); }}
  </style>
</head>
<body class="min-h-screen font-sans">
  <header class="sticky top-0 z-30 border-b border-slate-200 bg-[#F7F8FA]/90 backdrop-blur-md">
    <div class="max-w-4xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
      <a href="../index.html" class="inline-flex items-center gap-2 text-sm font-semibold text-[#0F2942] hover:text-slate-900">
        <span>←</span>
        <span>返回信号前哨 · 风控社区</span>
      </a>
      <span class="text-xs text-slate-500">信号前哨 Signal Outpost · 历史研判归档</span>
    </div>
  </header>

  <main class="max-w-4xl mx-auto px-4 sm:px-6 py-8">
    <div class="mb-6">
      <h1 class="text-2xl font-bold tracking-tight text-slate-900">历史研判归档</h1>
      <p class="mt-1 text-sm text-slate-500">信号前哨（Signal Outpost）历期跨境支付、稳定币与合规风控研判原文。</p>
    </div>

    <div id="posts" class="space-y-3">
      <div class="text-sm text-slate-500">正在加载归档列表...</div>
    </div>
  </main>

  <script>
    // Auto-generated by build_site.py on {datetime.now().strftime("%Y-%m-%d %H:%M")}
    const POSTS = {posts_json};

    async function loadPosts() {{
      const container = document.getElementById('posts');

      if (POSTS.length === 0) {{
        container.innerHTML = '<div class="text-sm text-slate-500">暂无归档文章。</div>';
        return;
      }}

      let html = '';
      for (const post of POSTS) {{
        html += `
          <a href="${{post.file}}" class="block card-surface rounded-2xl p-5 transition-all">
            <div class="flex items-center justify-between gap-2">
              <span class="px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-[#0F2942] border border-slate-200">${{post.topic}}</span>
              <span class="text-xs text-slate-400">${{post.date}}</span>
            </div>
            <div class="mt-2.5 text-base font-semibold text-slate-900 hover:text-[#0F2942]">${{post.title}} →</div>
          </a>
        `;
      }}
      container.innerHTML = html;
    }}
    loadPosts();
  </script>
</body>
</html>
"""

    if dry_run:
        print("--- posts/index.html (preview, first 300 chars) ---")
        print(html[:300])
        return True

    (POSTS_DIR / "index.html").write_text(html, encoding="utf-8")
    log(f"Wrote posts/index.html ({len(posts)} posts)")
    return True


def cleanup_seed_feed(topics: list[str]) -> list[dict]:
    """Remove seed items that reference example.com/web3 from feed data."""
    cleaned = []
    for item in topics:
        source = item.get("source", "")
        evidence = item.get("evidence", [])
        if source == "seed":
            continue
        if any("example.com" in e for e in evidence):
            continue
        cleaned.append(item)
    return cleaned


def validate_outputs() -> bool:
    """Validate that all output files exist and contain valid content."""
    errors = []

    json_path = FEEDS_DIR / "latest.json"
    if not json_path.exists():
        errors.append("feeds/latest.json missing")
    else:
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            if not data.get("items"):
                errors.append("feeds/latest.json has empty items")
        except json.JSONDecodeError:
            errors.append("feeds/latest.json is invalid JSON")

    md_path = FEEDS_DIR / "latest.md"
    if not md_path.exists():
        errors.append("feeds/latest.md missing")

    posts_html = POSTS_DIR / "index.html"
    if not posts_html.exists():
        errors.append("posts/index.html missing")

    if errors:
        for e in errors:
            log(f"VALIDATION FAILED: {e}")
        return False

    log("Validation passed: all output files present and valid")
    return True


def main():
    parser = argparse.ArgumentParser(description="Build Risk Intel site from posts")
    parser.add_argument("--dry-run", action="store_true", help="Preview only, no file writes")
    args = parser.parse_args()

    log("=== Build started ===")

    posts = find_post_files()
    log(f"Found {len(posts)} posts")

    if not posts:
        log("ERROR: No valid posts found")
        sys.exit(1)

    ok = True
    ok &= build_latest_json(posts, args.dry_run)
    ok &= build_latest_md(posts, args.dry_run)
    ok &= build_posts_index(posts, args.dry_run)

    if not ok:
        log("FAILED: One or more build steps failed")
        sys.exit(1)

    if not args.dry_run:
        if not validate_outputs():
            log("FAILED: Output validation failed")
            sys.exit(1)
        log("=== Build completed successfully ===")
    else:
        log("=== Dry-run complete ===")


if __name__ == "__main__":
    main()
