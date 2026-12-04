#!/usr/bin/env python3
"""Render yangsheng Markdown draft into WeChat-compliant HTML with one-click copy.

Supported Markdown syntax (article main title is NOT included in body):
  - `## 判断句小标题`          -> 20px #d0021b bold underlined heading
  - `**核心判断**`             -> #d0021b bold inline highlight (2-4 per article)
  - `==事实与数字关键==`        -> #3f3f3f underlined bold inline highlight (4-6 per article)
  - `> 免责声明`               -> 14px #6b6b6b centered disclaimer at the end
  - Plain paragraphs           -> 16px #3f3f3f <p><span leaf="">...</span></p>

All inline styles inside #article strictly obey WeChat verify-article-structure-spec:
no font-family, no width, no height, no !important, no opacity:0, no empty <p>.
"""

import argparse
import html
import re
import sys
from pathlib import Path

from count_body import count_characters


TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{page_title} · 公众号排版预览</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#f3f1ee;color:#333;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','Microsoft YaHei',sans-serif}}
.toolbar{{max-width:720px;margin:24px auto 16px;padding:0 20px;display:flex;gap:16px;align-items:center;justify-content:space-between}}
.toolbar h1{{font-size:17px;margin:0 0 6px}}
.toolbar p{{font-size:13px;line-height:1.6;color:#666;margin:0}}
.toolbar button{{border:0;border-radius:8px;background:#d0021b;color:#fff;font-size:14px;padding:12px 18px;cursor:pointer;white-space:nowrap}}
.toolbar button:hover{{background:#b10217}}
.status{{min-height:20px;font-size:12px;color:#d0021b;max-width:720px;margin:0 auto 10px;padding:0 20px}}
.sheet{{max-width:680px;margin:0 auto 48px;background:#ffffff;border:1px solid #e6e2dc;box-shadow:0 8px 30px rgba(0,0,0,.05)}}
.sheet-head{{padding:28px 24px 18px;border-bottom:1px solid #eee}}
.sheet-head h2{{font-size:22px;line-height:1.5;margin:0 0 8px;color:#222}}
.sheet-head p{{font-size:12px;color:#888;margin:0}}
#article{{padding:20px 24px 28px}}
@media(max-width:520px){{.toolbar{{flex-direction:column;align-items:flex-start}}.sheet{{border:0;box-shadow:none}}}}
</style>
</head>
<body>
<!-- 复制方法：用浏览器打开本文件，点击右上角“复制公众号正文”，直接粘贴进公众号编辑器；文章标题单独填写。 -->
<header class="toolbar">
  <div>
    <h1>微信公众号排版预览（养生科普）</h1>
    <p>点击右侧按钮复制正文后粘贴进公众号编辑器，标题请单独填写。</p>
  </div>
  <button type="button" onclick="copyArticle()">复制公众号正文</button>
</header>
<p class="status" id="status" role="status"></p>
<main class="sheet">
  <header class="sheet-head">
    <h2>{page_title}</h2>
    <p>正文预览 · 红字核心判断 / 下划线事实关键 / 符合公众号结构规范</p>
  </header>
  <article id="article">
{article_html}
  </article>
</main>
<script>
async function copyArticle(){{
  const el=document.getElementById('article');
  const status=document.getElementById('status');
  try{{
    if(navigator.clipboard&&window.ClipboardItem){{
      await navigator.clipboard.write([new ClipboardItem({{
        'text/html':new Blob([el.innerHTML],{{type:'text/html'}}),
        'text/plain':new Blob([el.innerText],{{type:'text/plain'}})
      }})]);
      status.textContent='正文已复制，请直接粘贴到公众号编辑器。';
      return;
    }}
  }}catch(e){{}}
  const selection=window.getSelection();
  const range=document.createRange();
  range.selectNodeContents(el);
  selection.removeAllRanges();
  selection.addRange(range);
  let ok=false;
  try{{ok=document.execCommand('copy');}}catch(e){{}}
  if(ok){{selection.removeAllRanges();status.textContent='正文已复制，请直接粘贴到公众号编辑器。';}}
  else{{status.textContent='正文已选中，请按 Ctrl+C（Mac 按 ⌘C）复制。';}}
}}
</script>
</body>
</html>
"""


def render_inline(text: str) -> tuple[str, int, int]:
    """Convert **red bold** and ==underlined bold== into WeChat-safe inline spans."""
    escaped = html.escape(text)
    red_count = 0
    underline_count = 0

    if re.search(r"\*\*[^*]*==|==[^=]*\*\*", escaped):
        raise ValueError(f"同一句不能同时标红又加下划线：{text}")

    def repl_red(match: re.Match[str]) -> str:
        nonlocal red_count
        red_count += 1
        return f'<strong style="color:#d0021b;">{match.group(1)}</strong>'

    def repl_ul(match: re.Match[str]) -> str:
        nonlocal underline_count
        underline_count += 1
        return f'<strong style="text-decoration:underline;">{match.group(1)}</strong>'

    escaped = re.sub(r"\*\*(.+?)\*\*", repl_red, escaped)
    escaped = re.sub(r"==(.+?)==", repl_ul, escaped)
    return escaped, red_count, underline_count


def strip_markup(text: str) -> str:
    text = re.sub(r"^##\s+", "", text)
    text = re.sub(r"^>\s*", "", text)
    text = text.replace("**", "").replace("==", "")
    return text.strip()


def build_article(md_text: str) -> tuple[str, str, dict]:
    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", md_text.strip().replace("\r\n", "\n")) if b.strip()]
    if not raw_blocks:
        raise ValueError("正文不能为空")

    html_blocks: list[str] = []
    plain_lines: list[str] = []
    stats = {
        "headings": 0,
        "red": 0,
        "underline": 0,
        "disclaimer": 0,
        "long_paragraphs": [],
    }

    total = len(raw_blocks)
    for idx, block in enumerate(raw_blocks):
        if "\n" in block:
            block = "".join(line.strip() for line in block.splitlines())

        plain = strip_markup(block)
        plain_lines.append(plain)

        if block.startswith("## "):
            heading_text = html.escape(block[3:].strip())
            if re.match(r"^[一二三四五六七八九十\d]+[、.．]", heading_text):
                raise ValueError(f"小标题不要带编号：{heading_text}")
            stats["headings"] += 1
            html_blocks.append(
                f'<p style="margin:30px 0 14px 0;font-size:20px;line-height:1.6;color:#d0021b;">'
                f'<span leaf=""><strong style="text-decoration:underline;">{heading_text}</strong></span></p>'
            )
            continue

        if block.startswith(">"):
            disc_text = html.escape(block.lstrip(">").strip())
            stats["disclaimer"] += 1
            html_blocks.append(
                f'<p style="margin:24px 0 0 0;font-size:14px;line-height:1.8;color:#6b6b6b;text-align:center;">'
                f'<span leaf="">{disc_text}</span></p>'
            )
            continue

        char_len = count_characters(plain)
        if char_len > 100:
            stats["long_paragraphs"].append((idx + 1, char_len, plain[:24]))

        inline_html, r_cnt, u_cnt = render_inline(block)
        stats["red"] += r_cnt
        stats["underline"] += u_cnt

        next_is_heading_or_disc = idx + 1 < total and (
            raw_blocks[idx + 1].startswith("## ") or raw_blocks[idx + 1].startswith(">")
        )
        margin_bottom = 24 if next_is_heading_or_disc else 16
        html_blocks.append(f'<p style="margin:0 0 {margin_bottom}px 0;"><span leaf="">{inline_html}</span></p>')

    section = (
        '<section style="font-size:16px;line-height:1.75;color:#3f3f3f;letter-spacing:0.6px;text-align:left;">\n'
        + "\n".join(html_blocks)
        + "\n</section>"
    )
    return section, "\n".join(plain_lines), stats


def main() -> int:
    parser = argparse.ArgumentParser(description="生成符合公众号规范的养生科普 HTML 成稿")
    parser.add_argument("path", type=Path, help="临时或源 Markdown 文件路径")
    parser.add_argument("--title", required=True, help="文章标题（仅用于预览页，不混入正文）")
    parser.add_argument("--output", type=Path, required=True, help="输出 HTML 路径")
    parser.add_argument("--min-length", type=int, default=1400)
    parser.add_argument("--max-length", type=int, default=1900)
    args = parser.parse_args()

    md_text = args.path.read_text(encoding="utf-8-sig")
    article_html, plain_text, stats = build_article(md_text)

    char_count = count_characters(plain_text)
    length_ok = args.min_length <= char_count <= args.max_length

    args.output.parent.mkdir(parents=True, exist_ok=True)
    full_html = TEMPLATE.format(page_title=html.escape(args.title), article_html=article_html)
    args.output.write_text(full_html, encoding="utf-8")

    print(f"HTML 已生成: {args.output}")
    print(f"字数: {char_count} (目标 {args.min_length}-{args.max_length}: {'PASS' if length_ok else 'FAIL'})")
    print(
        f"标记统计: 小标题 {stats['headings']} | 红色加粗 {stats['red']} | "
        f"下划线加粗 {stats['underline']} | 免责声明 {stats['disclaimer']}"
    )

    warnings = []
    if stats["disclaimer"] == 0:
        warnings.append("缺少文末免责声明（用 `> 本文仅作健康科普...` 书写）")
    if stats["long_paragraphs"]:
        for idx, length, preview in stats["long_paragraphs"]:
            warnings.append(f"第 {idx} 段共 {length} 字（超过 100 字上限）：{preview}...")
    total_emphasis = stats["headings"] + stats["red"] + stats["underline"]
    if total_emphasis > 16:
        warnings.append(f"强调标记偏多（共 {total_emphasis} 处），建议精简到 12—16 处以内")

    for w in warnings:
        print(f"[提示] {w}")

    return 0 if length_ok and stats["disclaimer"] > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
