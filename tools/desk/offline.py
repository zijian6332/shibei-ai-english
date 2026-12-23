"""Only prepare subtitles for the current selection. Source downloads are explicit."""
import re,shutil,threading
from pathlib import Path
from urllib.parse import urlsplit
import requests
import library as lib
import clip_sync

locks=[threading.Lock() for _ in range(19)]
def path_for(x):
    if re.fullmatch(r'\d{4}\.\d{4,5}(v\d+)?',x.get('arxiv','')):
        return lib.FRONT/'论文原文'/(x['arxiv']+'.pdf')
    if x.get('kind') in ('资讯','博客') and re.fullmatch('[a-f0-9]{24}',x['id']):
        return lib.FRONT/'网页原文'/(x['id']+'.txt')
def exists(path):
    return bool(path and path.is_file() and path.stat().st_size>0)
def describe(x):
    path=path_for(x)
    if exists(path):
        x['offline']='PDF 已下载' if path.suffix=='.pdf' else '正文已缓存'
        x['sourcefile']=True
    elif x.get('local'):
        x['offline']='视频已下载' if x['kind']=='视频' else '音频已下载'
    elif x.get('offline_error'):x['offline']='下载未完成'
    elif x.get('kind') in ('视频','播客'):x['offline']='未下载'
    elif x.get('summary'):x['offline']='仅摘要'
    else:x['offline']='仅链接'
    x["ready"]=bool(x.get('local') or x.get('sourcefile'))

def usable_article(text):
    # A successful HTTP response can still be a bot challenge or subscriber gate.
    if not text or len(text.strip())<500:return False
    return not re.search(r"(?im)^\s*(?:just a moment(?:\.\.\.|…)|enable javascript and cookies to continue|"
                         r"verify you are human|(?:sign in|subscribe|log in) to (?:continue reading|read (?:the |this )?(?:full )?(?:story|article))|"
                         r"this (?:story|article) is (?:only )?(?:available |accessible )?(?:to |for )(?:our )?(?:paid )?subscribers\b)",text)

def article(x,path):
    import trafilatura
    def clean(url):
        from ipaddress import ip_address
        import socket
        link=lib.web(url)
        parts=urlsplit(link)
        if parts.port not in (80,443,None):raise ValueError("不支持该地址")
        if not all(ip_address(row[4][0]).is_global for row in socket.getaddrinfo(parts.hostname,None)):
            raise ValueError('当前网络未能确认该网站的公网地址')
        return link
    from urllib.parse import urljoin
    url=x['url']
    for _ in range(6):
        with requests.get(clean(url),stream=True,timeout=(8,22),allow_redirects=False,headers={"User-Agent":"Mozilla/5.0 (compatible; ShitingPersonalReader/1.0)"}) as r:
            if r.is_redirect:
                url=urljoin(url,r.headers["Location"])
                continue
            if r.status_code in (401,402,403,429):
                raise ValueError('来源暂未开放正文，请通过原文链接阅读')
            r.raise_for_status()
            if "html" not in r.headers.get("Content-Type","").lower():raise ValueError("来源未提供网页")
            data=bytearray()
            for b in r.iter_content(65536):
                data.extend(b)
                if len(data)>8_000_000:raise ValueError("网页超过 8 MB")
            break
    else:raise ValueError('重定向过多')
    text=trafilatura.extract(bytes(data),url=url,include_comments=False,include_tables=True,favor_precision=True)
    if not usable_article(text):
        raise ValueError('公开正文不足，已保留原链接和可用摘要')
    # Preserve the response as inert data, expose only plain text for offline reading.
    import gzip
    clip_sync.save(path.with_suffix(".html.gz"),gzip.compress(data))
    clip_sync.save(path,text.encode("utf8"))

def ensure(x):
    if x.get('file') and exists(Path(x['file'])):return
    path=path_for(x)
    def ready():
        if not exists(path):return False
        # A previous release may have cached a login prompt as the article.
        return path.suffix!='.txt' or usable_article(path.read_text(encoding='utf8',errors='replace'))
    if ready():return
    with locks[int(x["id"][:4],16)%len(locks)]:
        if ready():return
        try:
            if shutil.disk_usage(lib.ROOT).free<4*1024**3:raise ValueError("磁盘空间不足 4 GB，暂停自动下载")
            if path and path.suffix=='.pdf':
                from daily_update import download
                status=download({'download_url':'https://arxiv.org/pdf/'+x['arxiv']},path,80*1024**2)
                if not exists(path):raise ValueError(status)
                if b'%%EOF' not in path.read_bytes()[-8192:]:
                    path.replace(path.with_suffix(".incomplete"))
                    raise ValueError("未取得完整 PDF")
            elif path:article(x,path)
            elif x.get("audio"):
                import server
                server.download(x)
            else:raise ValueError('没有可下载的原始附件')
            error=''
        except Exception as exc:
            error=(str(exc)[:110] if isinstance(exc,ValueError) else type(exc).__name__+' · 暂未取得原文')
        with lib.db() as c:
            c.execute('BEGIN IMMEDIATE')
            lib.upsert(c,{'id':x['id'],'offline_error':error})
        if error:raise ValueError(error)

def bilingual(item):
    import server,study,sentences
    cues=server.subtitles(item['id']) if not item.get('sub') else list(server.cues(Path(item['sub'])))
    if not cues:return
    cues=sentences.build(item,cues)
    texts=[]
    for i in range(0,len(cues),12):
        try:
            batch=study.lesson(item,cues,dict(index=i,mode='bilingual'))['result']
        except (ValueError,KeyError):
            batch=study.lesson(item,cues,dict(index=i,mode='bilingual'))['result']
        texts.extend(batch)
    target=Path(item['file']).with_suffix('.sentences.zh-CN.srt')
    def stamp(seconds):
        t=int(round(seconds*1000))
        return f'{t//3600000:02}:{t//60000%60:02}:{t//1000%60:02},{t%1000:03}'
    def write(file,rows):
        payload='\n\n'.join(f'{i+1}\n{stamp(a)} --> {stamp(b)}\n{t}' for i,((a,b,_),t) in enumerate(zip(cues,rows)))
        clip_sync.save(file,(payload+'\n').encode('utf-8'))
    write(Path(item['file']).with_suffix('.sentences.en.srt'),[r[2] for r in cues])
    write(target,texts)

def prepare_listening():
    with lib.db() as c:
        row=c.execute("SELECT item FROM listen_picks ORDER BY day DESC,slot DESC LIMIT 1").fetchone()
        item=lib.get_item(c,row[0]) if row else None
    if not item or not item.get('listening') or not item.get('sub'):return
    if not exists(Path(item['file'])) or not exists(Path(item['sub'])):return
    target=Path(item['file']).with_suffix('.sentences.zh-CN.srt')
    if exists(target) and target.stat().st_mtime>=max(Path(item[k]).stat().st_mtime for k in ('sub','file')):
        print("Selected lesson already prepared",item['title'],flush=True)
        return
    try:
        bilingual(item)
        print("Prepared selected listening only",item['title'],flush=True)
    except Exception as e:print('Listen cache unavailable',type(e).__name__,flush=True)

def refresh():
    lib.refresh()
    import newspaper
    newspaper.publish()

if __name__=="__main__":
    import sys
    if "--front" not in sys.argv:prepare_listening()
