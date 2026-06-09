#!/usr/bin/env python3
"""
Visual Layer MVP — Generate Risk Intel brand images locally using Pillow.

Generates 3 images per event:
  1. cover.png   (900×383)  — WeChat article cover
  2. insight.png (1080×1080) — Core insight card for WeChat Moments/groups
  3. action.png  (1080×1920) — Action checklist card for work groups

Usage:
    python3 scripts/generate_visuals.py --event <knowledge_event_json>
    python3 scripts/generate_visuals.py --event <path> --output-dir visual/outputs/
"""

import argparse
import json
import os
import sys
import datetime
import textwrap
from pathlib import Path

# Ensure project root is on sys.path for importing sibling modules
_HERE = Path(__file__).resolve().parent
_PROJECT = _HERE.parent
if str(_PROJECT) not in sys.path:
    sys.path.insert(0, str(_PROJECT))

from PIL import Image, ImageDraw, ImageFont

# ══════════════════════════════════════════════════════════════════════════
# Constants
# ══════════════════════════════════════════════════════════════════════════

SITE_DIR = _PROJECT
INTELLIGENCE_DIR = SITE_DIR / "intelligence"
VISUAL_DIR = SITE_DIR / "visual"
OUTPUT_DIR = VISUAL_DIR / "outputs"

BRAND_RED = (233, 69, 96)
DARK_BLUE = (26, 26, 46)
WHITE = (255, 255, 255)
DARK_GRAY = (51, 51, 51)
MEDIUM_GRAY = (84, 84, 84)
LIGHT_GRAY = (138, 138, 154)
VERY_LIGHT = (245, 245, 247)

# ══════════════════════════════════════════════════════════════════════════
# Font handling
# ══════════════════════════════════════════════════════════════════════════

# PingFang SC indices: 0=Thin, 1=Light, 2=Regular, 3=Medium, 4=Semibold
_PINGFANG_PATH = (
    "/System/Library/AssetsV2/com_apple_MobileAsset_Font8/"
    "86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc"
)

# TTC font index mapping
_PF_REGULAR = 2
_PF_MEDIUM = 3
_PF_SEMIBOLD = 4


def _font(size: int, weight: str = "regular") -> ImageFont.FreeTypeFont:
    """Load PingFang SC at given size. Falls back to default."""
    index = {"regular": _PF_REGULAR, "medium": _PF_MEDIUM, "bold": _PF_SEMIBOLD}.get(weight, _PF_REGULAR)
    try:
        return ImageFont.truetype(_PINGFANG_PATH, size, index=index)
    except (OSError, IOError):
        # Fallback: try system default Arial/Helvetica for basic rendering
        try:
            return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)
        except OSError:
            return ImageFont.load_default()


def check_fonts() -> bool:
    """Verify Chinese fonts are available. Returns True if OK."""
    try:
        f = _font(20)
        # Render a Chinese character to verify
        img = Image.new("RGB", (10, 10))
        d = ImageDraw.Draw(img)
        d.text((0, 0), "中", font=f, fill=(0, 0, 0))
        return True
    except Exception:
        return False


# ══════════════════════════════════════════════════════════════════════════
# Text layout helpers
# ══════════════════════════════════════════════════════════════════════════

def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int, draw: ImageDraw) -> list[str]:
    """Wrap text to fit within max_width pixels. Returns list of lines."""
    lines = []
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            lines.append("")
            continue
        # Handle Chinese text (char by char is too slow; use approx char width)
        avg_char_width = font.getbbox("测")[2] - font.getbbox("测")[0]
        chars_per_line = max(1, max_width // avg_char_width)

        while len(paragraph) > chars_per_line:
            # Find a good break point (句号, 逗号, or space)
            break_at = chars_per_line
            search_start = max(chars_per_line - 10, 0)
            search_end = min(chars_per_line + 5, len(paragraph))
            for pos in range(search_end, search_start - 1, -1):
                ch = paragraph[pos - 1] if pos > 0 else ""
                if ch in "。，；：、！？）" or ch == " ":
                    break_at = pos
                    break

            lines.append(paragraph[:break_at].strip())
            paragraph = paragraph[break_at:].strip()

        if paragraph:
            lines.append(paragraph)
    return lines


def _draw_centered_text(
    draw: ImageDraw, text: str, font: ImageFont.FreeTypeFont,
    y: int, image_width: int, fill: tuple = DARK_BLUE, max_width: int = None
) -> int:
    """Draw centered text. Returns the y position after drawing."""
    lines = _wrap_text(text, font, max_width or (image_width - 80), draw)
    for line in lines:
        if not line:
            y += font.getbbox("测")[3] - font.getbbox("测")[1] + 4
            continue
        bbox = font.getbbox(line)
        line_w = bbox[2] - bbox[0]
        x = (image_width - line_w) // 2
        draw.text((x, y), line, font=font, fill=fill)
        y += bbox[3] - bbox[1] + 6
    return y


def _draw_left_text(
    draw: ImageDraw, text: str, font: ImageFont.FreeTypeFont,
    x: int, y: int, fill: tuple = DARK_BLUE, max_width: int = None,
    line_spacing: int = None
) -> int:
    """Draw left-aligned text with wrapping. Returns the y position after."""
    if line_spacing is None:
        line_spacing = font.getbbox("测")[3] - font.getbbox("测")[1] + 6
    lines = _wrap_text(text, font, max_width or 800, draw)
    for line in lines:
        if not line:
            y += line_spacing
            continue
        draw.text((x, y), line, font=font, fill=fill)
        y += line_spacing
    return y


# ══════════════════════════════════════════════════════════════════════════
# Content extraction
# ══════════════════════════════════════════════════════════════════════════

def _get_title(event: dict) -> str:
    meta = event.get("meta", {})
    return (meta.get("title_cn", "").strip()
            or meta.get("title_en", "").strip()
            or "风险情报")


def _get_source_name(event: dict) -> str:
    return event.get("source", {}).get("name", "") or "Risk Intel"


def _get_date(event: dict) -> str:
    pub = event.get("meta", {}).get("published_at", "")
    if pub:
        return pub[:10]
    return datetime.datetime.now().strftime("%Y-%m-%d")


def _get_topic_label(event: dict) -> str:
    """Get a Chinese category label from classification."""
    topic = event.get("classification", {}).get("topic", "")
    labels = {
        "stablecoin": "稳定币", "card_acquiring": "卡收单",
        "cross_border_payment": "跨境支付", "virtual_asset": "虚拟资产",
        "aml_compliance": "反洗钱", "sanctions_compliance": "制裁合规",
        "market_entry": "市场准入", "consumer_protection": "消费者保护",
        "data_privacy": "数据隐私", "sanctions": "制裁",
        "aml": "反洗钱", "cross_border": "跨境支付",
        "card": "卡收单",
    }
    return labels.get(topic, "")


def _get_core_insight(event: dict) -> str:
    """Extract / synthesize a single core judgment sentence."""
    impact = event.get("impact", {})
    biz = impact.get("business_impact", "")
    if biz and len(biz) > 15:
        return biz[:80] + ("…" if len(biz) > 80 else "")

    # Fallback: build from classification
    source_name = event.get("source", {}).get("name", "行业")
    topic = event.get("classification", {}).get("topic", "")
    topic_label = _get_topic_label(event)
    return f"{source_name}在{topic_label}领域的新动态，值得跨境支付从业者关注。"


def _get_insight_explanation(event: dict) -> str:
    """2-3 line explanation for the insight card."""
    parts = []
    biz = event.get("impact", {}).get("business_impact", "")
    if biz and len(biz) > 20:
        parts.append(biz[:100])
    china = event.get("impact", {}).get("china_relevance_detail", "")
    if china:
        parts.append(china[:80])
    if not parts:
        return "监管环境持续趋严，建议提前做好合规准备。"
    return "\n".join(parts[:2])


def _get_actions(event: dict) -> list[dict]:
    """Extract 3 actionable items."""
    action_types = event.get("action", {}).get("action_type", [])
    topic = event.get("classification", {}).get("topic", "")

    action_labels = {
        "update_sanctions_screening": "更新制裁筛查名单",
        "update_aml_program": "更新反洗钱合规计划",
        "update_kyc_cdd_policy": "更新KYC/CDD政策",
        "update_transaction_monitoring_rules": "更新交易监控规则",
        "conduct_impact_assessment": "开展影响评估",
        "review_partner_agreements": "审查合作伙伴协议",
        "file_regulatory_filing": "提交监管备案",
        "engage_counsel": "咨询法律顾问",
        "train_staff": "开展员工培训",
        "review_license_application": "审查牌照申请要求",
        "adjust_pricing_fee_structure": "调整定价和费率结构",
        "update_terms_of_service": "更新服务条款",
        "enhance_due_diligence": "加强尽职调查",
        "implement_travel_rule": "实施Travel Rule合规",
        "monitor_sanctions_updates": "跟踪制裁名单更新",
        "update_compliance_manual": "更新合规手册",
    }

    actions = []
    for at in action_types[:5]:
        label = action_labels.get(at, at)
        if not label:
            continue
        # Assign an object
        if "筛查" in label or "制裁" in label or "名单" in label:
            obj = "合规团队"
        elif "费率" in label or "定价" in label:
            obj = "业务部门"
        elif "系统" in label or "交易监控" in label:
            obj = "技术团队"
        elif "合同" in label or "服务条款" in label:
            obj = "法务部门"
        elif "培训" in label or "staff" in at or "员工" in label:
            obj = "HR/培训"
        elif "报告" in label or "监管" in label:
            obj = "合规团队"
        elif "尽调" in label or "due" in at:
            obj = "风控部门"
        elif "Travel" in label:
            obj = "合规团队"
        else:
            obj = "相关部门"
        actions.append({"object": obj, "action": label, "reason": f"应对{topic}监管变化"})
        if len(actions) >= 3:
            break

    if not actions:
        # Fallback: topic-based actions
        fallback = {
            "stablecoin": [
                {"object": "合规团队", "action": "评估稳定币储备要求", "reason": "HKMA新规落地"},
                {"object": "业务部门", "action": "检查现有稳定币合作方合规状态", "reason": "合规要求升级"},
                {"object": "技术团队", "action": "评估月度报告系统需求", "reason": "报告义务增加"},
            ],
            "card": [
                {"object": "合规团队", "action": "核对收单行合同退单条款", "reason": "Visa/Mastercard更新"},
                {"object": "技术团队", "action": "调整争议处理系统", "reason": "新退单码需要适配"},
                {"object": "业务部门", "action": "评估费率调整对商户影响", "reason": "成本传导风险"},
            ],
            "sanctions": [
                {"object": "合规团队", "action": "更新内部制裁筛查名单", "reason": "新实体已生效"},
                {"object": "技术团队", "action": "检查存量交易影响", "reason": "可能涉及历史交易"},
                {"object": "HR/培训", "action": "开展制裁合规培训", "reason": "合规意识强化"},
            ],
        }
        for key, items in fallback.items():
            if key in topic:
                return items
        return [
            {"object": "合规团队", "action": "评估新规对现有业务的影响", "reason": "监管趋严"},
            {"object": "业务部门", "action": "关注过渡期安排", "reason": "避免合规断档"},
            {"object": "技术团队", "action": "调整内部合规系统", "reason": "新规则需要适配"},
        ]

    return actions


# ══════════════════════════════════════════════════════════════════════════
# Image generators
# ══════════════════════════════════════════════════════════════════════════

def generate_cover(event: dict, output_path: Path):
    """Generate cover.png (900×383) — WeChat article cover."""
    W, H = 900, 383
    img = Image.new("RGB", (W, H), DARK_BLUE)
    draw = ImageDraw.Draw(img)

    title = _get_title(event)
    source = _get_source_name(event)
    date = _get_date(event)
    topic_label = _get_topic_label(event)

    # ── Top bar: brand + tag ──
    font_brand = _font(14, "regular")
    brand_text = "Risk Intel"
    bw = font_brand.getbbox(brand_text)[2] - font_brand.getbbox(brand_text)[0]
    draw.text((24, 18), brand_text, font=font_brand, fill=LIGHT_GRAY)

    # Category tag
    if topic_label:
        font_tag = _font(12, "medium")
        tag_x = 24 + bw + 14
        draw.text((tag_x, 20), topic_label, font=font_tag, fill=BRAND_RED)

    # Date
    font_date = _font(13, "regular")
    draw.text((W - 24 - font_date.getbbox(date)[2], 18), date, font=font_date, fill=LIGHT_GRAY)

    # ── Center: title ──
    # Clean up title (remove trailing ellipsis, truncate for display)
    display_title = title.strip()
    if display_title.endswith("..."):
        display_title = display_title[:-3].strip()
    # If title is in English, make it shorter for display
    has_chinese = any("\u4e00" <= c <= "\u9fff" for c in display_title)
    if not has_chinese and len(display_title) > 50:
        display_title = display_title[:50] + "…"

    font_title = _font(28, "bold") if has_chinese else _font(24, "bold")
    font_sub = _font(16, "medium")

    # Calculate total text height for vertical centering
    title_lines = _wrap_text(display_title, font_title, W - 100, draw)
    total_h = len(title_lines) * (font_title.getbbox("测")[3] + 6)
    start_y = (H - total_h) // 2 - 10

    y = start_y
    for i, line in enumerate(title_lines):
        bbox = font_title.getbbox(line)
        line_w = bbox[2] - bbox[0]
        x = (W - line_w) // 2
        draw.text((x, y), line, font=font_title, fill=WHITE)
        y += bbox[3] - bbox[1] + 6

    # Source at bottom
    source_line = f"{source} · {topic_label}" if topic_label else source
    font_source = _font(13, "regular")
    sw = font_source.getbbox(source_line)[2] - font_source.getbbox(source_line)[0]
    draw.text(((W - sw) // 2, H - 32), source_line, font=font_source, fill=LIGHT_GRAY)

    img.save(output_path, "PNG")
    return output_path


def generate_insight(event: dict, output_path: Path):
    """Generate insight.png (1080×1080) — Core insight for Moments/groups."""
    W, H = 1080, 1080
    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)

    # ── Left accent bar ──
    draw.rectangle([0, 0, 8, H], fill=BRAND_RED)

    margin = 60
    content_width = W - margin * 2 - 20  # leave room for accent bar

    # ── Big quote mark ──
    font_quote = _font(80, "bold")
    draw.text((margin + 8, 90), '\u201c', font=font_quote, fill=BRAND_RED)

    # ── Core insight headline ──
    insight = _get_core_insight(event)
    font_headline = _font(36, "bold")
    y = _draw_left_text(draw, insight, font_headline, margin + 12, 200,
                         fill=DARK_BLUE, max_width=content_width)

    # ── Explanation ──
    y += 20
    explanation = _get_insight_explanation(event)
    font_body = _font(22, "regular")
    y = _draw_left_text(draw, explanation, font_body, margin + 12, y,
                         fill=MEDIUM_GRAY, max_width=content_width)

    # ── Signature ──
    y = H - 80
    font_sign = _font(18, "medium")
    sign_text = "—— Risk Intel 主理人"
    draw.text((margin + 12, y), sign_text, font=font_sign, fill=DARK_BLUE)

    # ── Source ──
    source = _get_source_name(event)
    date = _get_date(event)
    font_src = _font(15, "regular")
    src_text = f"来源：{source} · {date}"
    draw.text((margin + 12, y + 30), src_text, font=font_src, fill=LIGHT_GRAY)

    img.save(output_path, "PNG")
    return output_path


def generate_action(event: dict, output_path: Path):
    """Generate action.png (1080×1920) — Action checklist for work groups."""
    W, H = 1080, 1920
    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)

    # ── Top accent ──
    draw.rectangle([0, 0, W, 6], fill=BRAND_RED)

    margin = 70
    content_width = W - margin * 2

    # ── Title ──
    font_title = _font(34, "bold")
    title_text = "接下来 30-90 天看这三件事"
    bbox = font_title.getbbox(title_text)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) // 2, 65), title_text, font=font_title, fill=DARK_BLUE)

    # ── Subtitle ──
    source = _get_source_name(event)
    date = _get_date(event)
    font_sub = _font(16, "regular")
    sub_text = f"基于 {source} · {date}"
    bw = font_sub.getbbox(sub_text)[2] - font_sub.getbbox(sub_text)[0]
    draw.text(((W - bw) // 2, 115), sub_text, font=font_sub, fill=LIGHT_GRAY)

    # ── Action items ──
    actions = _get_actions(event)
    font_num = _font(48, "bold")
    font_obj = _font(18, "medium")
    font_action = _font(24, "bold")
    font_reason = _font(18, "regular")

    y_start = 210
    item_h = 450  # space per item (3 items = 1350px, leaving room)

    for i, item in enumerate(actions[:3]):
        y = y_start + i * item_h

        # Number circle
        num_text = str(i + 1)
        num_size = 60
        cx, cy = margin + 30, y + 30
        draw.ellipse([cx - num_size // 2, cy - num_size // 2,
                      cx + num_size // 2, cy + num_size // 2],
                     fill=BRAND_RED)

        # White number on red circle
        font_num = _font(32, "bold")
        nb = font_num.getbbox(num_text)
        nw = nb[2] - nb[0]
        nh = nb[3] - nb[1]
        draw.text((cx - nw // 2, cy - nh // 2 - 2), num_text, font=font_num, fill=WHITE)

        # Object label
        obj_text = f"责任方：{item['object']}"
        font_obj = _font(16, "medium")
        draw.text((margin + 80, y + 10), obj_text, font=font_obj, fill=BRAND_RED)

        # Action text
        font_action = _font(26, "bold")
        action_x = margin + 80
        action_y = y + 45
        lines = _wrap_text(item["action"], font_action, content_width - 80, draw)
        for line in lines:
            draw.text((action_x, action_y), line, font=font_action, fill=DARK_BLUE)
            action_y += font_action.getbbox("测")[3] - font_action.getbbox("测")[1] + 6

        # Reason
        font_reason = _font(18, "regular")
        reason_y = y + 110
        reason_text = f"为什么：{item['reason']}"
        lines = _wrap_text(reason_text, font_reason, content_width - 80, draw)
        for line in lines:
            draw.text((action_x, reason_y), line, font=font_reason, fill=MEDIUM_GRAY)
            reason_y += font_reason.getbbox("测")[3] - font_reason.getbbox("测")[1] + 4

        # Separator line (except after last item)
        if i < 2:
            line_y = y + item_h - 20
            draw.line([(margin + 20, line_y), (W - margin - 20, line_y)],
                      fill=VERY_LIGHT, width=1)

    # ── Footer ──
    font_footer = _font(14, "regular")
    footer_text = "—— Risk Intel 主理人 · 仅供参考，不构成专业建议"
    bw = font_footer.getbbox(footer_text)[2] - font_footer.getbbox(footer_text)[0]
    draw.text(((W - bw) // 2, H - 50), footer_text, font=font_footer, fill=LIGHT_GRAY)

    img.save(output_path, "PNG")
    return output_path


# ══════════════════════════════════════════════════════════════════════════
# Main entry point
# ══════════════════════════════════════════════════════════════════════════

def generate_all(event: dict, output_dir: Path) -> dict:
    """Generate all 3 images for the given event. Returns dict of paths."""
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = {}
    try:
        cover_path = output_dir / "cover.png"
        generate_cover(event, cover_path)
        paths["cover"] = str(cover_path)
        print(f"  cover.png → {cover_path}")
    except Exception as e:
        print(f"  cover.png ERROR: {e}", file=sys.stderr)

    try:
        insight_path = output_dir / "insight.png"
        generate_insight(event, insight_path)
        paths["insight"] = str(insight_path)
        print(f"  insight.png → {insight_path}")
    except Exception as e:
        print(f"  insight.png ERROR: {e}", file=sys.stderr)

    try:
        action_path = output_dir / "action.png"
        generate_action(event, action_path)
        paths["action"] = str(action_path)
        print(f"  action.png → {action_path}")
    except Exception as e:
        print(f"  action.png ERROR: {e}", file=sys.stderr)

    return paths


def main():
    parser = argparse.ArgumentParser(
        description="Risk Intel Visual Layer MVP — Generate 3 brand images per event."
    )
    parser.add_argument("--event", "-e", type=str, required=True,
                        help="Path to knowledge event JSON or intelligence JSON")
    parser.add_argument("--output-dir", "-o", type=str, default=None,
                        help="Output directory (default: visual/outputs/<slug>)")
    parser.add_argument("--check-fonts", action="store_true",
                        help="Just check font availability and exit")
    args = parser.parse_args()

    # Font check mode
    if args.check_fonts:
        ok = check_fonts()
        print(f"Font check: {'OK' if ok else 'FAILED'}")
        return

    # Load event
    event_path = Path(args.event)
    if not event_path.exists():
        # Try relative to knowledge/events/
        alt = _PROJECT / "knowledge" / "events" / args.event
        if alt.exists():
            event_path = alt
        else:
            print(f"ERROR: Event file not found: {args.event}", file=sys.stderr)
            sys.exit(1)

    with open(event_path, "r", encoding="utf-8") as f:
        event = json.load(f)

    # Determine output directory
    if args.output_dir:
        out_dir = Path(args.output_dir)
    else:
        # Generate a slug from event meta
        meta = event.get("meta", {})
        event_id = meta.get("event_id", "unknown")
        slug = event_id.lower().replace(" ", "_")
        out_dir = OUTPUT_DIR / slug

    # Check fonts
    if not check_fonts():
        print("ERROR: Chinese fonts not available. Cannot generate images.",
              file=sys.stderr)
        # Try to give helpful message
        print("  Expected PingFang SC at:", _PINGFANG_PATH, file=sys.stderr)
        sys.exit(1)

    # Generate
    paths = generate_all(event, out_dir)

    if not paths:
        print("No images generated.", file=sys.stderr)
        sys.exit(1)

    print(f"\nGenerated {len(paths)} images in {out_dir}")


if __name__ == "__main__":
    main()
