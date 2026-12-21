"""Produce safe paragraphs and sentence offsets from inert article snapshots."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin,urlsplit
import gzip,re
import offline,sentences

def public(base,href):
    url=urljoin(base,href or '')
    try:
        parsed=urlsplit(url)
        if href and parsed.scheme=='https' and parsed.hostname and not parsed.username:return url
    except ValueError:pass
    return ''

@lru_cache(maxsize=12)
def structured(path,mtime,url):
    from xml.etree import ElementTree
    import trafilatura
    with gzip.open(path,'rb') as file:
        data=file.read(8_000_001)
    xml=trafilatura.extract(data,url=url,include_formatting=True,include_comments=False,
        include_tables=True,include_links=True,include_images=True,output_format='xml',favor_precision=True)
    if not xml:return []
    main=ElementTree.fromstring(xml).find('main')
    if main is None:return []
    blocks=[]
    def block(node,kind):
        runs=[]
        def add(text,style='',link=''):
            if text:runs.append(dict(text=text,style=style,href=link))
        def inline(el,style='',link=''):
            if el.tag=='graphic':
                src=public(url,el.get('src'))
                if src:runs.append(dict(image=src,alt=el.get('alt','')[:300]))
                return
            if el.tag=='hi':style='em' if el.get('rend') in ['#i','#italic'] else 'strong'
            if el.tag=='ref':link=public(url,el.get('target'))
            if el.tag=='code':style='code'
            if el.tag=='lb':add('\n')
            if el.tag in ('p','cell','item') and runs:add('  ' if el.tag=='cell' else '\n')
            add(el.text,style,link)
            for child in el:
                inline(child,style,link)
                add(child.tail,style,link)
        inline(node)
        if runs:blocks.append(dict(kind=kind,runs=runs))
    def visit(node):
        if node.tag in ('main','list','table','div'):
            for child in node:
                if child.tag=='item':block(child,'ol' if node.get('rend')=='ol' else 'ul')
                else:visit(child)
        else:
            kind={'head':node.get('rend','h2'),'code':'pre','quote':'blockquote','row':'row'}.get(node.tag,'p')
            block(node,kind)
    visit(main)
    return blocks

def reading(item):
    path=offline.path_for(item)
    if item.get('kind') not in ('视频','资讯','博客','播客'):raise ValueError('该类型没有可用的英文导读')
    blocks=[]
    if offline.exists(path) and path.suffix=='.txt':
        text=path.read_text(encoding='utf8')
        label='英文正文'
        archive=path.with_suffix('.html.gz')
        if offline.exists(archive):
            try:
                blocks=structured(archive,archive.stat().st_mtime_ns,item.get('url',''))
                if sum(len(r.get('text','')) for b in blocks for r in b['runs'])<len(text)*.6:blocks=[]
            except Exception:blocks=[]
    elif item.get('sub') and Path(item['sub']).is_file():
        import server
        text='\n'.join(t for _,_,t in server.sentence_rows(item['id']))
        label='英文字幕'
    else:
        text=(item.get('summary') or item.get('intro') or '').strip()
        label='节目简介' if item['kind'] in ('视频','播客') else '英文摘要'
        if len(text)<25:
            text=item['title']
            label='英文标题'
    if not blocks:
        blocks=[dict(kind='p',runs=[dict(text=line.strip())]) for line in text.splitlines() if line.strip()]
    rows=[]
    output=[]
    for b in blocks:
        line=''.join(r.get('text','') for r in b['runs'])
        words=list(re.finditer(r'\S+',line))
        spans=[]
        start=0
        for i,w in enumerate(words):
            if i==len(words)-1 or sentences.endmark(w[0],words[i+1][0]):
                a,z=words[start].start(),w.end()
                # JS indexes UTF-16 code units. Keep the server's sentence text exact.
                spans.append([len(line[:a].encode('utf-16-le'))//2,len(line[:z].encode('utf-16-le'))//2,len(rows)])
                rows.append(line[a:z])
                start=i+1
        output.append(dict(**b,spans=spans))
    return dict(label=label,rows=rows,blocks=output)
