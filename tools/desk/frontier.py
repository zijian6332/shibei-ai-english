"""Verified publisher endpoints, including recent publication lists outside RSS release days."""
from bs4 import BeautifulSoup
import datetime as dt
from urllib.parse import urljoin,urlsplit
import re
import library as lib
NEW=[
 ("Google DeepMind","DeepMind News","资讯","https://deepmind.google/blog/rss.xml"),
 ("Google Research","Research Blog","博客","https://research.google/blog/rss/"),
 ("Microsoft Research","Research Blog","博客","https://www.microsoft.com/en-us/research/feed/"),
 ("Apple ML","Machine Learning Research","博客","https://machinelearning.apple.com/rss.xml"),
 ("BAIR","Berkeley AI Research","博客","https://bair.berkeley.edu/blog/feed.xml"),
 ("Sebastian Raschka","Ahead of AI","博客","https://magazine.sebastianraschka.com/feed"),
 ("Interconnects","AI Research Commentary","博客","https://www.interconnects.ai/feed"),
 ("Anthropic","Anthropic Research","资讯","https://www.anthropic.com/research"),
]
MORE=[
 ("TechCrunch","AI","资讯","https://techcrunch.com/category/artificial-intelligence/feed/"),
 ("IEEE Spectrum","Artificial Intelligence","资讯","https://spectrum.ieee.org/feeds/topic/artificial-intelligence.rss"),
 ("MIT News","Artificial Intelligence","资讯","https://news.mit.edu/rss/topic/artificial-intelligence2"),
 ("NVIDIA","NVIDIA Blog","博客","https://blogs.nvidia.com/feed/"),
 ("ChinaTalk","ChinaTalk","博客","https://www.chinatalk.media/feed"),
]
SOURCES={r[3] for r in NEW+MORE}|{"https://huggingface.co/blog/feed.xml","https://openai.com/news/rss.xml"}
def install(c):
    if not c.execute("SELECT 1 FROM settings WHERE k='frontier-media-v2'").fetchone():
        c.executemany("INSERT OR IGNORE INTO feeds(source,series,kind,url) VALUES(?,?,?,?)",MORE)
        c.execute("INSERT INTO settings VALUES('frontier-media-v2','1')")
    if not c.execute("SELECT 1 FROM settings WHERE k='frontier-v1'").fetchone():
        c.executemany("INSERT OR IGNORE INTO feeds(source,series,kind,url) VALUES(?,?,?,?)",NEW)
        c.execute("INSERT INTO settings VALUES('frontier-v1','1')")
def make(f,link,title,date,**fields):
    return dict(id=lib.identity(link),kind=f["kind"],url=link,title=title,source=f["source"],
                platform=f["source"],series=f["series"],feed=f["id"],date=date,front=True,**fields)
def custom(f,body):
    url=f["url"]
    if url!="https://www.anthropic.com/research":return None
    doc=BeautifulSoup(body.decode('utf-8','replace'),'html.parser')
    result={}
    for stamp in doc.select('time'):
        try:day=dt.datetime.strptime(stamp.text.strip(),'%b %d, %Y').date().isoformat()
        except ValueError:continue
        for parent in list(stamp.parents)[:5]:
            anchors=[a for a in parent.select('a[href]') if len(a.get_text(strip=True))>=17]
            if anchors:break
        if not anchors:continue
        a=anchors[0]
        href=urljoin(url,a['href'])
        if urlsplit(href).hostname not in ('www.anthropic.com','institute.anthropic.com'):continue
        title=(a.select_one('h2,h3') or a).get_text(" ",strip=True)[:200]
        result[href]=make(f,href,title,day)
        if len(result)>=10:break
    if not result:raise ValueError('未能读取研究列表')
    return list(result.values())
def merge(c,x):
    exists=c.execute("SELECT data FROM items WHERE id=?",(x["id"],)).fetchone()
    if exists and lib.json.loads(exists[0]).get("listening"):
        x={"id":x["id"],"feed":x["feed"]}
    lib.upsert(c,x)
