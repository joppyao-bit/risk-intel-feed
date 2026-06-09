#!/usr/bin/env python3
"""Markdown → 小红书帖子转换器

用法:
  python3 scripts/format_xiaohongshu.py <markdown_file> [--output-dir <dir>]

输出:
  outputs/xhs_post.md            — 小红书正文（800-1000字，短段落，有观点）
  outputs/xhs_title_options.md   — 标题备选（5个，强观点、有冲突）
  outputs/xhs_tags.md            — 标签（8-12个，覆盖支付/合规/稳定币）

小红书规则:
  - 正文控制在 800-1000 字以内
  - 开头 3 秒直接给观点
  - 不铺垫长背景
  - 每段 1-3 行
  - 只留核心观点
  - 多用短句
  - 结尾设选择题/提问
  - 不能像报告、新闻稿、AI 总结
"""

import argparse
import re
import sys
from pathlib import Path

# ─── 小红书风格标签库 ─────────────────────────────────────────────────────────

XHS_TAGS = {
    "stablecoin": ["#稳定币", "#稳定币监管", "#稳定币合规"],
    "cross_border": ["#跨境支付", "#跨境收款", "#跨境合规"],
    "payment": ["#支付行业", "#支付出海", "#支付合规"],
    "compliance": ["#合规", "#反洗钱", "#AML", "#制裁合规"],
    "hongkong": ["#香港金融", "#香港牌照", "#香港稳定币"],
    "fintech": ["#金融科技", "#Web3", "#区块链"],
    "signal": ["#信号前哨"],
    "regulatory": ["#监管动态", "#FATF", "#TravelRule"],
}

DEFAULT_TAGS = [
    "#稳定币",
    "#跨境支付",
    "#支付合规",
    "#合规",
    "#香港稳定币",
    "#反洗钱",
    "#金融科技",
    "#信号前哨",
    "#支付行业",
    "#Web3",
]


def article_to_xhs_post(md_text: str, source_name: str = "") -> str:
    """Convert a markdown article to Xiaohongshu-style post."""
    lines = md_text.split("\n")

    # Extract the first few meaningful paragraphs
    cleaned = []
    in_frontmatter = False
    in_code_block = False

    for line in lines:
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if line.strip() == "---":
            if not in_frontmatter:
                in_frontmatter = True
                continue
            else:
                in_frontmatter = False
                continue
        if in_frontmatter:
            continue

        # Skip: titles list, image captions, formatting sections
        if re.match(r'^## (标题|朋友圈文案|封面图文案|核心观点图文案|行动建议图文案|附录)', line):
            break
        if re.match(r'^\d+\.\s+\*\*', line):
            continue  # title option
        if line.startswith("> 版本") or line.startswith("> 基于") or line.startswith("> 策略") or line.startswith("> 基调"):
            continue

        cleaned.append(line)

    text = "\n".join(cleaned)

    # Remove markdown formatting artifacts
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)  # bold → plain
    text = re.sub(r'\*(.+?)\*', r'\1', text)       # italic → plain
    # Remove headings but keep content
    text = re.sub(r'^#+\s+', '', text, flags=re.MULTILINE)
    # Remove horizontal rules
    text = re.sub(r'\n---+\n', '\n\n', text)
    # Remove blockquote markers
    text = re.sub(r'^>\s*', '', text, flags=re.MULTILINE)

    # Clean up excessive blank lines
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = text.strip()

    # Now rebuild as XHS style: short paragraphs, strong opening
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    # Find the strongest opening line
    xhs_paragraphs = []

    # First: find the core argument/money line
    core_lines = []
    for p in paragraphs:
        # Skip if it's too long (not a strong opener)
        if len(p) < 15:
            continue
        # Skip dialogue openers
        if "吃饭" in p or "聊天" in p or "问到一个问题" in p:
            continue
        core_lines.append(p)

    # Build XHS post: short, punchy paragraphs
    for i, p in enumerate(paragraphs):
        # Skip introductory dialogue
        if i == 0 and ("吃饭" in p or "聊天" in p or "焦虑" in p or "问到一个问题" in p):
            continue

        # Skip "我开这个号" paragraph for XHS (too introductory)
        if "我开这个号" in p:
            continue

        # Split long paragraphs into shorter ones
        sentences = [s.strip() for s in re.split(r'(?<=[。！？])', p) if s.strip()]
        for s in sentences:
            if len(s) > 5:  # skip very short fragments
                xhs_paragraphs.append(s)

    # Assemble XHS post (max 1000 chars)
    post_lines = []
    char_count = 0
    max_chars = 1000

    for para in xhs_paragraphs:
        if char_count + len(para) + 1 > max_chars:
            break
        post_lines.append(para)
        post_lines.append("")
        char_count += len(para) + 2  # +2 for blank line

    post = "\n".join(post_lines).strip()

    # If too long, truncate
    if len(post) > 1000:
        post = post[:997] + "..."

    return post


def generate_title_options(md_text: str) -> list:
    """Generate XHS-style title options from article content."""
    # Extract key themes from the article
    has_stablecoin = "稳定币" in md_text
    has_hongkong = "香港" in md_text
    has_compliance = "合规" in md_text
    has_competition = "竞争" in md_text
    has_license = "牌照" in md_text
    has_cost = "成本" in md_text

    titles = []

    if has_stablecoin and has_compliance:
        titles.append("稳定币合规化，最慌的不是交易所")
        titles.append("全世界都在管稳定币，只有中国支付公司还没动")

    if has_hongkong and has_license:
        titles.append("香港稳定币牌照，不是大机构的游戏")
        titles.append("香港稳定币牌照窗口，比你想象的短")

    if has_compliance and has_competition:
        titles.append("还在吐槽合规是成本？你已经落后了")

    if has_cost:
        titles.append("合规是成本还是门票，取决于你什么时候意识到")

    # Fallback + general
    titles.append("做跨境支付的，该重新看待合规了")
    titles.append("支付合规正在变成入场券，不是成本")

    # Deduplicate and return top 5
    seen = set()
    unique = []
    for t in titles:
        if t not in seen:
            seen.add(t)
            unique.append(t)

    return unique[:5]


def generate_tags(md_text: str) -> list:
    """Generate XHS tags based on article content."""
    matched = set()

    keyword_map = {
        "稳定币": ["#稳定币", "#稳定币监管"],
        "香港": ["#香港稳定币", "#香港金融"],
        "合规": ["#支付合规", "#合规"],
        "制裁": ["#制裁合规"],
        "反洗钱": ["#反洗钱"],
        "AML": ["#反洗钱", "#AML"],
        "跨境": ["#跨境支付", "#跨境合规"],
        "支付": ["#支付行业"],
        "牌照": ["#牌照"],
        "FATF": ["#FATF"],
        "Travel Rule": ["#TravelRule"],
    }

    for keyword, tags in keyword_map.items():
        if keyword in md_text:
            for t in tags:
                matched.add(t)

    # Fill up to 8-12 tags with defaults
    for t in DEFAULT_TAGS:
        matched.add(t)

    return sorted(list(matched))[:12]


def main():
    parser = argparse.ArgumentParser(
        description="Convert markdown article to Xiaohongshu post"
    )
    parser.add_argument("markdown_file", help="Path to markdown file")
    parser.add_argument(
        "--output-dir", default=None, help="Output directory (default: outputs/)"
    )
    args = parser.parse_args()

    md_path = Path(args.markdown_file)
    if not md_path.exists():
        print(f"ERROR: File not found: {md_path}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.output_dir) if args.output_dir else Path("outputs")
    out_dir.mkdir(parents=True, exist_ok=True)

    md_text = md_path.read_text(encoding="utf-8")

    # Generate post
    post = article_to_xhs_post(md_text, source_name=md_path.stem)
    post_path = out_dir / "xhs_post.md"
    post_path.write_text(post, encoding="utf-8")
    print(f"✅ 小红书正文:  {post_path} ({len(post)} 字)")

    # Generate titles
    titles = generate_title_options(md_text)
    titles_path = out_dir / "xhs_title_options.md"
    titles_text = "# 小红书标题备选\n\n"
    for i, t in enumerate(titles, 1):
        titles_text += f"{i}. {t}\n"
    titles_path.write_text(titles_text, encoding="utf-8")
    print(f"✅ 标题备选:    {titles_path} ({len(titles)} 个)")

    # Generate tags
    tags = generate_tags(md_text)
    tags_path = out_dir / "xhs_tags.md"
    tags_text = "# 小红书标签\n\n"
    tags_text += " ".join(tags) + "\n\n---\n\n"
    tags_text += "建议选 8-12 个，放在正文末尾。\n"
    tags_path.write_text(tags_text, encoding="utf-8")
    print(f"✅ 标签:        {tags_path} ({len(tags)} 个)")

    # Preview
    print(f"\n── 正文预览（前 300 字）──")
    print(post[:300])
    print("...")
    print(f"\n── 推荐标题 Top 1 ──")
    print(f"  {titles[0] if titles else '（无）'}")
    print(f"\n── 标签 ──")
    print(f"  {'  '.join(tags[:8])}")

    print(f"\n下一步:")
    print(f"  1. 打开 {post_path}")
    print(f"  2. 复制正文 → 粘贴到小红书编辑器")
    print(f"  3. 从 {titles_path} 选标题")
    print(f"  4. 从 {tags_path} 复制标签")
    print(f"  5. 配图建议见 xhs_post.md 末尾")


if __name__ == "__main__":
    main()
