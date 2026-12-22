"""Verified publisher endpoints, including recent publication lists outside RSS release days."""
from bs4 import BeautifulSoup
import datetime as dt
import feedparser
import html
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
# Public, directly subscribed feeds. These augment lab releases with independent
# reporting, first-person commentary and engineering posts. No social reposts
# or "trending today" timestamps passed off as publication dates.
GITHUB_AI = "https://github.blog/ai-and-ml/feed/"
DAILY_SOURCES = [
    ("TestingCatalog", "AI News", "资讯", "https://www.testingcatalog.com/rss/"),
    ("Ars Technica", "Artificial Intelligence", "资讯", "https://arstechnica.com/ai/feed/"),
    ("The Decoder", "AI News", "资讯", "https://the-decoder.com/feed/"),
    ("Simon Willison", "LLMs", "博客", "https://simonwillison.net/tags/llms.atom"),
    ("Andrej Karpathy", "Karpathy Blog", "博客", "https://karpathy.bearblog.dev/feed/"),
    ("Ethan Mollick", "One Useful Thing", "博客", "https://www.oneusefulthing.org/feed"),
    ("Jack Clark", "Import AI", "博客", "https://jack-clark.net/feed/"),
    ("GitHub Blog", "AI & ML", "博客", GITHUB_AI),
]
DAILY_URLS = {r[3] for r in DAILY_SOURCES}
SOURCES=DAILY_URLS|{r[3] for r in NEW+MORE}|{"https://huggingface.co/blog/feed.xml","https://openai.com/news/rss.xml"}
def install(c):
    if not c.execute("SELECT 1 FROM settings WHERE k='frontier-media-v2'").fetchone():
        c.executemany("INSERT OR IGNORE INTO feeds(source,series,kind,url) VALUES(?,?,?,?)",MORE)
        c.execute("INSERT INTO settings VALUES('frontier-media-v2','1')")
    if not c.execute("SELECT 1 FROM settings WHERE k='frontier-v1'").fetchone():
        c.executemany("INSERT OR IGNORE INTO feeds(source,series,kind,url) VALUES(?,?,?,?)",NEW)
        c.execute("INSERT INTO settings VALUES('frontier-v1','1')")
    # A later unsubscribe must survive restarts and refreshes.
    if not c.execute("SELECT 1 FROM settings WHERE k='frontier-daily-v3'").fetchone():
        c.executemany("INSERT OR IGNORE INTO feeds(source,series,kind,url) VALUES(?,?,?,?)", DAILY_SOURCES)
        c.execute("INSERT INTO settings VALUES('frontier-daily-v3','1')")

def make(f,link,title,date,**fields):
    return dict(id=lib.identity(link),kind=f["kind"],url=link,title=title,source=f["source"],
                platform=f["source"],series=f["series"],feed=f["id"],date=date,front=True,**fields)

def _preview(entry):
    def plain(raw):
        # Feeds can contain entire issues. Use only a short, inert opening.
        raw = raw[:6000]
        if "<" in raw:
            raw = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
        text = " ".join(html.unescape(raw).split())
        return re.sub(r" +([,.?!;:])", r"\1", text)

    snippet = plain(entry.get("summary", ""))
    snippet = re.sub(r"\s+The post .+? appeared first on .+$", "", snippet)
    # Some author feeds put only a slogan in description; add the first
    # paragraph already in the feed. We never fetch articles to fill a page.
    if len(snippet) < 120:
        for item in entry.get("content", []):
            text = plain(item.get("value", ""))
            if text:
                snippet = text if text.startswith(snippet) else (snippet + " " + text).strip()
                break
    return snippet[:1000]


def _daily_articles(f, body):
    entries = feedparser.parse(body).entries
    allowed = {urlsplit(f["url"]).hostname}
    github = f["url"] == GITHUB_AI
    if github:
        allowed.add("blog.github.com")
    result = {}
    for entry in entries[:40]:
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        title = html.unescape(entry.get("title", "")).strip()
        if not stamp or not title:
            continue
        try:
            url = urlsplit(entry.get("link", ""))
            if url.scheme != 'https' or url.hostname not in allowed or url.username is not None or url.port not in (None,443):
                continue
        except ValueError:
            continue
        # GitHub currently redirects the AI feed to a site-wide RSS feed.
        if github and not url.path.startswith('/ai-and-ml/'):
            continue
        if not url.path.strip('/') or url.path.lower().endswith('.pdf'):
            continue
        link = url._replace(fragment='').geturl()
        day = dt.date(*stamp[:3]).isoformat()
        if link not in result:
            result[link] = make(f,link,title[:350],day,summary=_preview(entry))
        if len(result) == 8:
            break
    if not result and not (github and entries):
        raise ValueError('暂未读到带发布日期的英文文章，请检查订阅源。')
    return list(result.values())


def custom(f,body):
    url=f["url"]
    if url in DAILY_URLS:return _daily_articles(f,body)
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
