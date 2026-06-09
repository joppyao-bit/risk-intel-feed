#!/usr/bin/env python3
"""Markdown → 微信公众号排版转换器

用法:
  python3 scripts/format_wechat.py <markdown_file> [--output-dir <dir>]

输出:
  outputs/wechat_ready.html       — 适合复制到公众号编辑器的 HTML
  outputs/wechat_copy_guide.md    — 手动操作说明（含 md.doocs 增强建议）

规则:
  - h1 → 段前大号加粗文字（微信不支持 h1 样式）
  - h2/h3 → 保留标题样式
  - 引用 → 左侧灰色竖线 + 灰色文字
  - 代码块 → 浅灰背景 + 等宽字体
  - 不搞复杂样式、边框、背景色
"""

import argparse
import re
import sys
from pathlib import Path


def convert_markdown_to_wechat_html(md_text: str) -> str:
    """Convert markdown text to WeChat-friendly HTML."""
    lines = md_text.split("\n")
    html_parts = []
    in_code_block = False
    code_buffer = []
    in_list = False
    list_type = None

    def close_list():
        nonlocal in_list, list_type
        if in_list:
            html_parts.append(f"</{list_type}>")
            in_list = False
            list_type = None

    for line in lines:
        # Code block
        if line.startswith("```"):
            if in_code_block:
                # End code block
                code = "\n".join(code_buffer)
                html_parts.append(
                    f'<pre style="background:#f5f5f5;padding:0.8em 1em;'
                    f'border-radius:4px;overflow-x:auto;font-size:14px;'
                    f'line-height:1.6;font-family:Menlo,Consolas,monospace;">'
                    f'{_escape_html(code)}</pre>'
                )
                code_buffer = []
                in_code_block = False
            else:
                is_first = not html_parts
                close_list()
                if not is_first:
                    html_parts.append(
                        '<p style="margin:0.5em 0;">&nbsp;</p>'
                    )
                in_code_block = True
            continue

        if in_code_block:
            code_buffer.append(line)
            continue

        # Empty line
        if not line.strip():
            close_list()
            continue

        # Headings
        if line.startswith("### "):
            close_list()
            text = line[4:].strip()
            html_parts.append(
                f'<h3 style="margin:1.2em 0 0.6em;font-size:16px;'
                f'font-weight:bold;color:#333;">{_escape_html(text)}</h3>'
            )
            continue

        if line.startswith("## "):
            close_list()
            text = line[3:].strip()
            html_parts.append(
                f'<h2 style="margin:1.4em 0 0.6em;font-size:18px;'
                f'font-weight:bold;color:#222;">{_escape_html(text)}</h2>'
            )
            continue

        if line.startswith("# "):
            close_list()
            text = line[2:].strip()
            html_parts.append(
                f'<p style="margin:1.4em 0 0.8em;font-size:20px;'
                f'font-weight:bold;color:#222;text-align:center;">'
                f'{_escape_html(text)}</p>'
            )
            continue

        # Horizontal rule
        if line.strip() in ("---", "***", "___"):
            close_list()
            html_parts.append(
                '<hr style="border:none;border-top:1px solid #ddd;'
                'margin:1.5em 0;">'
            )
            continue

        # Blockquote
        if line.startswith("> "):
            close_list()
            text = line[2:].strip()
            # Handle multi-line blockquotes that don't start with >
            html_parts.append(
                f'<blockquote style="margin:0.8em 0;padding:0.5em 0 0.5em 1em;'
                f'border-left:3px solid #ccc;color:#888;">'
                f'<p style="margin:0;font-size:15px;line-height:1.7;">'
                f'{_parse_inline(text)}</p></blockquote>'
            )
            continue

        # Unordered list
        if re.match(r'^[-*+]\s', line):
            if not in_list:
                close_list()
                in_list = True
                list_type = "ul"
                html_parts.append('<ul style="padding-left:1.5em;list-style:disc;">')
            text = re.sub(r'^[-*+]\s', '', line).strip()
            html_parts.append(
                f'<li style="margin:0.3em 0;font-size:15px;line-height:1.7;color:#333;">'
                f'{_parse_inline(text)}</li>'
            )
            continue

        # Ordered list
        if re.match(r'^\d+[\.\)]\s', line):
            if not in_list:
                close_list()
                in_list = True
                list_type = "ol"
                html_parts.append('<ol style="padding-left:1.5em;">')
            text = re.sub(r'^\d+[\.\)]\s', '', line).strip()
            html_parts.append(
                f'<li style="margin:0.3em 0;font-size:15px;line-height:1.7;color:#333;">'
                f'{_parse_inline(text)}</li>'
            )
            continue

        # Regular paragraph
        close_list()
        if line.strip():
            html_parts.append(
                f'<p style="margin:0.5em 0;font-size:15px;'
                f'line-height:1.75;color:#333;">'
                f'{_parse_inline(line.strip())}</p>'
            )

    close_list()

    result = "\n".join(html_parts)

    # Wrap in section
    result = (
        '<section style="padding:0 0.5em;max-width:600px;margin:0 auto;">\n'
        + result
        + '\n</section>'
    )

    return result


def _parse_inline(text: str) -> str:
    """Parse inline markdown formatting (bold, italic, code, links, images)."""
    # Bold + italic
    text = re.sub(r'\*\*\*(.+?)\*\*\*', r'<strong><em>\1</em></strong>', text)
    # Bold
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    # Italic
    text = re.sub(r'\*(.+?)\*', r'<em>\1</em>', text)
    # Inline code
    text = re.sub(
        r'`(.+?)`',
        r'<code style="background:#f0f0f0;padding:2px 4px;'
        r'border-radius:3px;font-size:14px;font-family:Menlo,monospace;">\1</code>',
        text,
    )
    # Images
    text = re.sub(
        r'!\[([^\]]*)\]\(([^)]+)\)',
        r'<img src="\2" alt="\1" style="max-width:100%;margin:0.5em 0;">',
        text,
    )
    # Links
    text = re.sub(
        r'\[([^\]]+)\]\(([^)]+)\)',
        r'<a href="\2" style="color:#1a73e8;text-decoration:none;">\1</a>',
        text,
    )
    return text


def _escape_html(text: str) -> str:
    """Escape HTML special characters."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def generate_copy_guide(md_path: Path, html_path: Path) -> str:
    """Generate manual instructions for copying to WeChat editor."""
    guide = f"""# 公众号排版发布指南

> 源文件: {md_path.name}
> HTML 输出: {html_path.name}

## 方式一：直接粘贴 HTML（推荐）

1. 打开公众号编辑器
2. 粘贴 `{html_path.name}` 的全部内容
3. 公众号编辑器会自动保留基础样式（标题、加粗、引用、段距）
4. 手动微调格式不理想的部分

## 方式二：md.doocs 增强排版（适合含代码/表格的文章）

如果文章包含代码块或表格，本地转换效果可能不够理想：

1. 打开 https://md.doocs.org
2. 将原始 Markdown 文件粘贴到左侧编辑区
3. 右侧实时预览排版效果
4. 点击工具栏"复制"按钮 → 粘贴到公众号编辑器
5. 手动微调不理想的样式

## 注意事项

- 微信对 CSS 支持有限，部分样式可能丢失
- 代码块在微信中建议改为截图
- 图片需要单独上传到公众号图床
- 最终排版建议在手机上预览确认
"""
    return guide


def main():
    parser = argparse.ArgumentParser(
        description="Convert Markdown to WeChat-ready HTML"
    )
    parser.add_argument("markdown_file", help="Path to markdown file")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Output directory (default: outputs/)",
    )
    args = parser.parse_args()

    md_path = Path(args.markdown_file)
    if not md_path.exists():
        print(f"ERROR: File not found: {md_path}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.output_dir) if args.output_dir else Path("outputs")
    out_dir.mkdir(parents=True, exist_ok=True)

    md_text = md_path.read_text(encoding="utf-8")

    # Convert
    html = convert_markdown_to_wechat_html(md_text)
    html_path = out_dir / "wechat_ready.html"
    html_path.write_text(html, encoding="utf-8")
    print(f"✅ 公众号 HTML: {html_path} ({len(html)} bytes)")

    # Copy guide
    guide = generate_copy_guide(md_path, html_path)
    guide_path = out_dir / "wechat_copy_guide.md"
    guide_path.write_text(guide, encoding="utf-8")
    print(f"✅ 发布指南:    {guide_path}")

    print(f"\n下一步:")
    print(f"  1. 打开 {html_path}")
    print(f"  2. Ctrl+A → Ctrl+C 复制全部内容")
    print(f"  3. 粘贴到公众号编辑器")
    print(f"  4. 在手机上预览确认排版")
    print(f"  5. 如需更好代码/表格排版 → 使用 md.doocs 手动增强")


if __name__ == "__main__":
    main()
