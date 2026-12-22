"""Local A4 handouts built from the same article or sentence rows as the reader."""
import hashlib
import re
import threading
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright, Error as BrowserError

import library as lib
import clip_sync
import reader

OUTPUT = lib.ROOT / "05_打印讲义"
render_lock = threading.Lock()

STYLE = """
@page {size:A4; margin:18mm 16mm 19mm}
*{box-sizing:border-box}
body{margin:0;color:#162133;font:12pt/1.63 Georgia,"Microsoft YaHei",serif;overflow-wrap:anywhere}
aside{position:fixed;top:0;bottom:0;right:0;width:41mm;border-left:.25mm solid #c7d1dc;padding-left:4mm;
 font:9pt "Microsoft YaHei";color:#637186}
aside div{height:8mm;border-bottom:.2mm solid #e3e7ed}
main{width:131mm}
main.full{width:100%}
header{break-inside:avoid;break-after:avoid;border-bottom:1.2pt solid #274b80;padding-bottom:4mm;margin-bottom:5mm}
h1,h2,h3,small,time{font-family:"Segoe UI","Microsoft YaHei",sans-serif}
h1{font-size:21pt;line-height:1.18;letter-spacing:-.35pt;margin:2mm 0 0}
small{font-size:9pt;color:#32588a}
h2,h3{line-height:1.32;font-size:15pt;margin:6mm 0 2mm;break-after:avoid;break-inside:avoid}
h3{font-size:13pt}
p,blockquote,pre{margin:0 0 3.3mm;orphans:3;widows:3;white-space:pre-line}
blockquote{border-left:2pt solid #8b9cb2;padding-left:4mm;font-style:italic}
ul,ol{padding-left:6mm;margin:0 0 3mm}
li{margin-bottom:1mm;orphans:2;widows:2}
pre,code{white-space:pre-wrap;font:10pt/1.5 Consolas,monospace}
.cue{position:relative;padding-left:17mm;break-inside:avoid}
time{position:absolute;left:0;top:1mm;font-size:9pt;color:#365582;font-variant-numeric:tabular-nums}
.zh{display:block;margin-top:1mm;color:#47536a;font:10.5pt/1.6 "Microsoft YaHei"}
.origin{border-top:.6pt solid #b9c2d0;padding-top:2mm;font:8.5pt/1.4 "Segoe UI";color:#536379;break-before:avoid;break-inside:avoid}
"""

def article_html(item):
    article = reader.reading(item)
    if article['label'] != '英文正文':
        raise ValueError('未取得完整正文，无法制作讲义。请先获取正文。')
    tags = {'h1':'h2', 'h2':'h2', 'h3':'h3', 'h4':'h3', 'h5':'h3', 'h6':'h3',
            'blockquote':'blockquote', 'pre':'pre', 'row':'pre', 'ul':'li', 'ol':'li'}
    result = []
    group = None
    for block in article['blocks']:
        parts = []
        for run in block['runs']:
            text = escape(run.get('text',''))
            style = run.get('style')
            if style in ('strong','em','code'):
                text = f'<{style}>{text}</{style}>'
            parts.append(text)
        body = ''.join(parts).strip()
        if not body:
            continue
        kind = block['kind']
        tag = tags.get(kind,'p')
        if group and kind != group:
            result.append(f'</{group}>')
            group = None
        if tag == 'li' and not group:
            group = kind
            result.append(f'<{group}>')
        result.append(f'<{tag}>{body}</{tag}>')
    if group:
        result.append(f'</{group}>')
    if not result:
        raise ValueError('没有可打印的正文。')
    return ''.join(result)

def transcript_html(rows, translations):
    if not rows:
        raise ValueError('没有可打印的英文字幕。请先添加带英文字幕的媒体。')
    if translations is not None:
        if len(rows)!=len(translations) or any(abs(a-x)>.05 or abs(b-y)>.05
                 for (a,b,_),(x,y,_) in zip(rows,translations)):
            raise ValueError('中文字幕与英文时间不匹配，请改用英文讲义。')
    result = []
    for i,(start,_,line) in enumerate(rows):
        minutes,seconds = divmod(int(start),60)
        zh = '<span class="zh">'+escape(translations[i][2])+'</span>' if translations else ''
        result.append(f'<p class="cue"><time>{minutes:02}:{seconds:02}</time>{escape(line)}{zh}</p>')
    return ''.join(result)

def make(item, rows=None, translations=None, notes=True):
    transcript = rows is not None
    body = transcript_html(rows, translations) if transcript else article_html(item)
    label = ('双语字幕' if translations else '英文字幕') if transcript else '英文阅读'
    meta = '　·　'.join(filter(None,[label,item.get('source'),item.get('date')]))
    title = item['title']
    margin = '<aside>笔记'+'<div></div>'*31+'</aside>' if notes else ''
    url = item.get('url') or ''
    origin = '<div class="origin">'+escape(url)+'</div>' if url.startswith(('https://','http://')) else ''
    html = f"""<!doctype html><meta charset="utf-8"><title>{escape(title)}</title>
    <style>{STYLE}</style>{margin}<main class="{'notes' if notes else 'full'}">
    <header><small>{escape(meta)}</small><h1>{escape(title)}</h1></header>{body}{origin}</main>"""
    slug = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_',title)[:68].strip(' .')
    digest = hashlib.sha256(html.encode()).hexdigest()[:10]
    path = OUTPUT / f"拾贝 - {slug} - {label}{'·笔记版' if notes else ''} - {digest}.pdf"
    with render_lock:
        if path.is_file() and path.stat().st_size>0:
            return path
        engine = next((p for p in (Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                      Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")) if p.is_file()),None)
        footer = """<div style="width:100%;padding:0 16mm;display:flex;justify-content:space-between;font:9pt Microsoft YaHei;color:#51627a">
            <span>拾贝　/　AI 英语</span><span><span class="pageNumber"></span>　/　<span class="totalPages"></span></span></div>"""
        try:
            with sync_playwright() as w:
                browser = w.chromium.launch(executable_path=engine)
                page = browser.new_page(offline=True,java_script_enabled=False)
                page.set_content(html)
                pdf = page.pdf(format='A4',prefer_css_page_size=True,print_background=True,
                               display_header_footer=True,header_template='<span></span>',footer_template=footer)
                browser.close()
        except BrowserError as exc:
            raise ValueError('无法排版，请检查本机 Edge 或 Chrome 是否可用。') from exc
        clip_sync.save(path,pdf)
    return path
