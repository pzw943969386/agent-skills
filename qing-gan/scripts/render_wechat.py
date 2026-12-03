import argparse
import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT = "'Songti SC','SimSun','STSong',serif"

def inline(text):
    return re.sub(r'\*\*(.+?)\*\*', r'<strong style="color:#0088b8;font-weight:bold;">\1</strong>', html.escape(text))

def render(text):
    parts = re.split(r'\n\s*\n', text.strip().replace('\r\n', '\n'))
    blocks = []
    index = 0
    expected = 1
    if parts and parts[0].isdigit():
        raise ValueError('开篇应为无编号引言')
    while index < len(parts):
        p = parts[index].strip()
        if p.isdigit():
            if int(p) != expected:
                raise ValueError('章节编号必须从 1 开始连续')
            if index + 1 >= len(parts):
                raise ValueError('序号下面缺少小标题')
            title = parts[index + 1].strip()
            if '\n' in title or title.isdigit() or len(title) > 45 or title.startswith('#'):
                raise ValueError('小标题必须独立成段，与正文之间空一行')
            blocks.append(f'''<section style="margin:32px 0 30px;text-align:center;">
<p style="margin:0 auto;width:4px;height:6px;background-color:#438dad;line-height:6px;font-size:0;">&nbsp;</p>
<p style="margin:3px auto;width:30px;height:30px;border-radius:50%;background-color:#438dad;color:#fff;font-family:Arial,sans-serif;font-size:22px;line-height:30px;text-align:center;">{p}</p>
<p style="margin:3px auto 0;width:4px;height:6px;background-color:#438dad;line-height:6px;font-size:0;">&nbsp;</p>
<h3 style="display:block;margin:15px 0 0;padding:0;color:#0088b8;font-family:{FONT};font-size:17px;font-weight:bold;line-height:1.85;letter-spacing:1px;text-align:center;">{html.escape(title)}</h3>
</section>''')
            expected += 1
            index += 2
            continue
        blocks.append(f'<p style="margin:0 0 27px;color:#292929;font-family:{FONT};font-size:16px;line-height:1.85;letter-spacing:1px;text-align:left;">{inline(p)}</p>')
        index += 1
    if expected == 1:
        raise ValueError('缺少编号章节及小标题')
    return f'<section style="background-color:#fff;padding:12px 24px 28px;font-family:{FONT};word-wrap:break-word;">' + '\n'.join(blocks) + '</section>'

def main():
    parser = argparse.ArgumentParser(description='生成白底宋体蓝色章节标题的公众号 HTML')
    parser.add_argument('path', type=Path)
    parser.add_argument('--title')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    article = render(args.path.read_text(encoding='utf-8-sig'))
    template = (ROOT / 'assets/wechat-template.html').read_text(encoding='utf-8')
    title = html.escape(args.title or args.path.stem)
    result = template.replace('{{TITLE}}', title).replace('{{ARTICLE}}', article)
    output = args.output or args.path.with_suffix('.html')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(result, encoding='utf-8')
    print(output)

if __name__ == '__main__':
    main()
