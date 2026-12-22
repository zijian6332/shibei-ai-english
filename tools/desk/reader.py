"""Produce safe paragraphs and sentence offsets from inert article snapshots."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin,urlsplit
import gzip,re
import offline,sentences

def public(base,href):
    if not href or not href.strip() or '\\' in href:return ''
    try:
        url=urljoin(base,href)
        parsed=urlsplit(url)
        if parsed.scheme=='https' and parsed.hostname and parsed.username is None:return url
    except ValueError:pass
    return ''

def _source_body(data,url):
    # Use the publisher's article container where the full page loses headings and
    # figures. Otherwise keep the general extractor and its stricter noise filter.
    host=urlsplit(url).hostname
    covers={'www.testingcatalog.com':'article .post-image img',
            'news.mit.edu':'article .news-article--images-gallery img'}
    if host not in covers and host not in ('research.google','huggingface.co','www.anthropic.com','the-decoder.com'):
        return data,True,[]
    from bs4 import BeautifulSoup
    dom=BeautifulSoup(data,'lxml',from_encoding='utf-8')
    if host=='the-decoder.com':
        # The title, key points, subscription form and related posts all share
        # the outer article. Only the inner wrapper contains the story itself.
        body=dom.select_one('article .entry-content .content-wrapper')
        if body:
            for extra in body.select('aside, .decoder-ad-wrapper, .ad-padding-wrapper'):
                extra.decompose()
            if len(body.get_text(strip=True))>=500:
                # Preserve the image explanation and credit, which trafilatura
                # otherwise drops when extracting the figure.
                for caption in body.select('figure > figcaption'):
                    caption.name='p'
                    caption.attrs={}
                    caption.parent.insert_after(caption)
                cover=body.parent.select_one(':scope > div > img.w-full')
                return '<html><body><article>'+str(cover or '')+str(body)+'</article></body></html>',False,[]
        return data,True,[]
    if host in ('research.google','huggingface.co'):
        body=dom.select_one('.blog-detail-wrapper')
        if host=='huggingface.co':
            body=next((p.parent for p in dom.select('.blog-content p')
                       if len(p.get_text(strip=True))>=90 and len(p.parent.find_all('p',limit=3))==3),None)
        if body and len(body.get_text(strip=True))>=500:
            lead=dom.select_one('.blog-summary__summary')
            return '<html><body><article>'+str(lead or '')+str(body)+'</article></body></html>',False,[]
        return data,True,[]
    # Some publishers place the cover outside the body or render slides in
    # separate containers. Keep their position without returning any source HTML.
    images=[]
    for img in dom.select(covers.get(host,'article img[alt]')):
        anchor=''
        alt=img.get('alt','')[:300]
        src=public(url,img.get('data-src') or img.get('src'))
        if not src:continue
        if host=='www.anthropic.com':
            p=img.find_previous('p',class_='post-text')
            if not p or not alt:continue
            anchor=' '.join(p.get_text(' ',strip=True).split())[:45]
            if len(anchor)<20:continue
        images.append((anchor,dict(image=src,alt=alt)))
    return data,True,images

@lru_cache(maxsize=12)
def structured(path,mtime,url):
    from xml.etree import ElementTree
    import trafilatura
    with gzip.open(path,'rb') as file:
        data=file.read(8_000_001)
    if len(data)>8_000_000:return []
    data,precise,images=_source_body(data,url)
    xml=trafilatura.extract(data,url=url,include_formatting=True,include_comments=False,
        include_tables=True,include_links=True,include_images=True,output_format='xml',favor_precision=precise)
    if not xml:return []
    main=ElementTree.fromstring(xml).find('main')
    if main is None:return []
    blocks=[]
    def block(node,kind):
        runs=[]
        def add(text,style='',link=''):
            if not text:return
            if kind!='pre' and style!='code':
                text=re.sub(r'\s+',' ',text.replace('(opens in a new window)',''))
                if not runs or runs[-1].get('text','').endswith((' ','\n')):text=text.lstrip()
                if not text.strip():link=''
            if text:runs.append(dict(text=text,style=style,href=link))
        def inline(el,style='',link=''):
            if el.tag=='graphic':
                src=public(url,el.get('src'))
                if src:runs.append(dict(image=src,alt=el.get('alt','')[:300]))
                return
            if el.tag=='hi':style='em' if el.get('rend') in ['#i','#italic'] else 'strong'
            if el.tag=='ref':link=public(url,el.get('target'))
            if el.tag=='code':style='code'
            if runs and el.tag in ('lb','p','cell','item'):
                runs.append(dict(text='  ' if el.tag=='cell' else '\n',style='',href=''))
            add(el.text,style,link)
            for child in el:
                inline(child,style,link)
                add(child.tail,style,link)
        inline(node)
        if kind!='pre':
            while runs and 'text' in runs[-1]:
                runs[-1]['text']=runs[-1]['text'].rstrip()
                if runs[-1]['text']:break
                runs.pop()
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
    if blocks and images:
        seen={r['image'] for b in blocks for r in b['runs'] if 'image' in r}
        lines=[' '.join(''.join(r.get('text','') for r in b['runs']).split()) for b in blocks]
        inserts={}
        for anchor,img in images:
            if img['image'] in seen:continue
            index=0 if not anchor else next((i+1 for i,line in enumerate(lines) if anchor in line),None)
            if index is not None:
                inserts.setdefault(index,[]).append(dict(kind='p',runs=[img]))
                seen.add(img['image'])
        for index in sorted(inserts,reverse=True):blocks[index:index]=inserts[index]
    return blocks

def reading(item):
    path=offline.path_for(item)
    if item.get('kind') not in ('视频','资讯','博客','播客'):raise ValueError('该类型没有可用的英文导读')
    blocks=[]
    text=path.read_text(encoding='utf8') if offline.exists(path) and path.suffix=='.txt' else ''
    if offline.usable_article(text):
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
        previous=offset=0
        for i,w in enumerate(words):
            if i==len(words)-1 or sentences.endmark(w[0],words[i+1][0]):
                a,z=words[start].start(),w.end()
                # JS indexes UTF-16 code units. Keep the server's sentence text exact.
                begin=offset+len(line[previous:a].encode('utf-16-le'))//2
                offset=begin+len(line[a:z].encode('utf-16-le'))//2
                previous=z
                spans.append([begin,offset,len(rows)])
                rows.append(line[a:z])
                start=i+1
        output.append(dict(**b,spans=spans))
    return dict(label=label,rows=rows,blocks=output)
