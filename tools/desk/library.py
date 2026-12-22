"""Personal catalogue. A resource has one identity and any number of memberships."""
from contextlib import contextmanager
from pathlib import Path
import concurrent.futures
import datetime as dt
import hashlib
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.parse as url

import feedparser
import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
DB = Path(os.getenv("SHIBEI_LIBRARY_DB", ROOT / "config/desk.sqlite"))
MEDIA = ROOT / "01_入门视频"
FRONT = ROOT / "02_前沿资讯"
FF = HERE.parent / "bin/ffmpeg.exe"
PYTHON = Path(sys.executable).with_name("python.exe")
VIDEO = {".mp4", ".webm", ".mov", ".m4v"}
AUDIO = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
SEEDS = [
    ("01_BBC", "Training Artificial Intelligence", "BBC", "YouTube", "6 Minute English",
     "https://www.youtube.com/watch?v=0R9NLQM4ZKA", "人工智能", 15),
    ("02_BBC", "Should We Fear Chatbots?", "BBC", "YouTube", "6 Minute English",
     "https://www.youtube.com/watch?v=DxR2waii1Ck", "聊天机器人", 17),
    ("03_TED", "How Does Artificial Intelligence Learn?", "TED-Ed", "TED", "TED-Ed",
     "https://www.ted.com/talks/briana_brownell_how_does_artificial_intelligence_learn", "机器学习", 37),
    ("04_Code", "What Is Machine Learning?", "Code.org", "YouTube", "How AI Works",
     "https://www.youtube.com/watch?v=OeU5m6vRyCk", "机器学习", 42),
    ("04a_Code", "Introducing How AI Works", "Code.org", "Code.org", "How AI Works",
     "https://code.org/en-US/curriculum/how-artificial-intelligence-works", "人工智能", 27),
]
DEFAULT_FEEDS = [
    ("OpenAI", "OpenAI News", "资讯", "https://openai.com/news/rss.xml"),
    ("Hugging Face", "Hugging Face Blog", "博客", "https://huggingface.co/blog/feed.xml"),
    ("BBC", "BBC Learning English", "视频", "https://www.youtube.com/feeds/videos.xml?channel_id=UCHaHD477h-FeBbVh9Sh7syA"),
    ("TED-Ed", "TED-Ed", "视频", "https://www.youtube.com/feeds/videos.xml?channel_id=UCsooa4yRKGN_zEE8iknghZA"),
]


def dump(value):
    return json.dumps(value, ensure_ascii=False)


def identity(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def web(value):
    parts = url.urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValueError("请输入有效的 HTTP 或 HTTPS 链接")
    return value


@contextmanager
def db():
    conn = sqlite3.connect(DB, timeout=16)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def upsert(conn, item):
    key = item["id"]
    old = conn.execute("SELECT data FROM items WHERE id=?", (key,)).fetchone()
    if old:
        data = json.loads(old[0])
        # A feed update cannot discard local media or user-edited labels.
        item = {**data, **item}
        if data.get("custom"):
            item.update({k: data[k] for k in ("title", "source", "platform", "series", "tags", "level") if k in data})
    conn.execute("INSERT INTO items(id,data) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                 (key, dump(item)))


def get_item(conn, key):
    row = conn.execute("SELECT data FROM items WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("找不到这条资料")
    return json.loads(row[0])


def init():
    import frontier
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY,data TEXT NOT NULL,
          position REAL DEFAULT 0,done INTEGER DEFAULT 0,touched REAL DEFAULT 0, star INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS groups(id INTEGER PRIMARY KEY,name TEXT NOT NULL,
          parent INTEGER REFERENCES groups(id) ON DELETE RESTRICT);
        CREATE UNIQUE INDEX IF NOT EXISTS group_name ON groups(ifnull(parent,0),name COLLATE NOCASE);
        CREATE TABLE IF NOT EXISTS links(item TEXT REFERENCES items(id) ON DELETE CASCADE,
          gid INTEGER REFERENCES groups(id) ON DELETE CASCADE, PRIMARY KEY(item,gid));
        CREATE TABLE IF NOT EXISTS feeds(id INTEGER PRIMARY KEY,source TEXT,series TEXT,kind TEXT,
          url TEXT UNIQUE,updated TEXT,error TEXT);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
        """)
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM settings WHERE k='initialized'").fetchone():
            c.executemany("INSERT INTO feeds(source,series,kind,url) VALUES(?,?,?,?)", DEFAULT_FEEDS)
            c.execute("INSERT INTO groups(name) VALUES('AI 英语入门')")
            c.execute("INSERT INTO settings VALUES('initialized','1')")
        frontier.install(c)
        if not c.execute("SELECT 1 FROM settings WHERE k='podcast-feeds-v1'").fetchone():
            cfg=json.loads((ROOT/'config/daily.json').read_text(encoding='utf-8-sig'))
            for f in cfg.get('podcasts',[]):
                c.execute("INSERT OR IGNORE INTO feeds(source,series,kind,url) VALUES(?,?,?,?)",
                          (f['name'],f['name']+' Podcast','播客',web(f['rss'])))
            c.execute("INSERT INTO settings VALUES('podcast-feeds-v1','1')")
    for prefix, title, source, platform, series, link, tag, offset in SEEDS:
        key = identity(link)
        with db() as c:
            if c.execute("SELECT 1 FROM items WHERE id=?", (key,)).fetchone():
                continue
        path = next(MEDIA.glob(prefix+"*.mp4"), None)
        if path:
            item = dict(id=key, title=title, kind="视频", source=source, platform=platform,
                        series=series, url=link, tags=[tag], level="beginner", seed=True)
            attach(item, path, offset)
            with db() as c:
                upsert(c, item)
                c.execute("INSERT OR IGNORE INTO links SELECT ?,id FROM groups WHERE name='AI 英语入门' AND parent IS NULL", (key,))
    import_digests()
    scan_downloads()


def attach(item, path, offset=10):
    result = subprocess.run([str(FF), "-hide_banner", "-i", str(path)], capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=20)
    match = re.search(rb"Duration: (\d+):(\d+):([\d.]+)", result.stderr)
    if not match:
        raise ValueError("媒体文件无法读取")
    hours, minutes, seconds = map(float, match.groups())
    item.update(file=str(path), duration=round(hours*3600+minutes*60+seconds))
    for ext in (".en-US.srt", ".en.srt", ".en-GB.srt", ".srt", ".en-orig.srt", ".vtt"):
        sub = path.with_name(path.stem+ext)
        if sub.is_file():
            item["sub"] = str(sub)
            break
    if item["kind"] == "视频":
        cover = HERE / "covers" / (item["id"]+".jpg")
        subprocess.run([str(FF), "-loglevel", "error", "-y", "-ss", str(min(offset, item["duration"]*.4)),
                        "-i", str(path), "-frames:v", "1", "-vf", "scale=800:-2", str(cover)],
                       capture_output=True, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
        item["cover"] = cover.exists()


def import_digests():
    files = sorted(FRONT.glob("*/来源与推荐.json"))
    with db() as c:
        for path in files:
            stamp = str(path.stat().st_mtime_ns)
            flag = "digest:"+path.parent.name
            if c.execute("SELECT 1 FROM settings WHERE k=? AND v=?", (flag, stamp)).fetchone():
                continue
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            rec = data["recommendations"]
            # Old digest files may contain paper picks. Only restore podcast metadata.
            rows=data["podcasts"]
            selected=[r for r in rows if r["id"] in rec][:2] or rows[:2]
            for row in selected:
                key=row["id"].split(":")[1]
                desc=rec.get(row["id"],{})
                item=dict(id=identity(row["id"]),title=row["title"],day=path.parent.name,
                          kind="播客",date=row["date"],url=web(row["url"]),source=row["source"],
                          platform="RSS",series=row["source"],summary=row["summary"],
                          level=desc.get("level",""),intro=desc.get("easy_english",""),
                          reason=desc.get("reason_zh",""),words=desc.get("vocabulary",[]),
                          audio=row["download_url"],episode=key[:8])
                audio=next((FRONT/"播客音频").glob("*_"+key[:8]+".mp3"),None)
                if audio:attach(item,audio)
                upsert(c,item)
            c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(flag,stamp))


def scan_downloads():
    folder = MEDIA / "自选资料"
    with db() as c:
        known = {json.loads(r[0]).get("file") for r in c.execute("SELECT data FROM items")}
    for path in folder.glob("*"):
        if str(path) in known or path.suffix.lower() not in VIDEO | AUDIO:
            continue
        info = path.with_suffix(".info.json")
        meta = json.loads(info.read_text(encoding="utf8")) if info.is_file() else {}
        link = meta.get("webpage_url", "")
        key = identity(link or str(path).lower())
        if re.fullmatch("[a-f0-9]{24}",path.stem):
            with db() as c:
                if c.execute("SELECT 1 FROM items WHERE id=?", (path.stem,)).fetchone():
                    key=path.stem
        item = dict(id=key, title=meta.get("title",path.stem), url=link,
                    kind="视频" if path.suffix.lower() in VIDEO else "播客",
                    platform=meta.get("extractor_key","本地"), source=meta.get("uploader","本地"),
                    series=meta.get("playlist_title") or "")
        try:
            attach(item,path)
        except ValueError:
            continue
        with db() as c:
            upsert(c,item)


def fetch_feed(feed):
    import frontier
    with requests.get(web(feed["url"]), timeout=(8, 20), stream=True) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_content(65536):
            body.extend(chunk)
            if len(body) > 10_000_000:
                raise ValueError("订阅文件超过 10 MB")
    special=frontier.custom(feed,bytes(body))
    if special is not None:return special
    entries = feedparser.parse(bytes(body)).entries
    if not entries:
        raise ValueError("没有解析出 RSS / Atom 条目")
    items = []
    for e in entries[:10]:
        if not e.get("link","").startswith(("https://","http://")):
            continue
        parsed = e.get("published_parsed") or e.get("updated_parsed")
        published = time.strftime("%Y-%m-%d", parsed) if parsed else ""
        series = feed["series"]
        title = html.unescape(e.get("title", e.link))
        if feed["source"] == "BBC" and "6 minute english" in title.lower():
            series = "6 Minute English"
        item = dict(id=identity(e.link), kind=feed["kind"], title=title, url=e.link,
                    source=feed["source"], platform="YouTube" if "youtube.com/" in e.link else feed["source"],
                    series=series, feed=feed["id"], date=published,
                    summary=html.unescape(re.sub("<[^>]+>", " ",e.get("summary","")))[:1400])
        for enclosure in e.enclosures:
            if enclosure.get("type","").startswith("audio/") and enclosure.get("href"):
                item["audio"]=enclosure["href"]
                if feed["kind"]=="播客":
                    guid=e.get('id') or item['audio']
                    episode=hashlib.sha256(guid.encode()).hexdigest()[:16]
                    item.update(id=identity('podcast:'+episode),episode=episode[:8],platform='RSS')
                break
        if feed["url"] in frontier.SOURCES:item["front"]=True
        items.append(item)
    if not items:
        raise ValueError("没有可用的条目链接")
    return items


def refresh_feed(feed):
    import frontier
    try:
        items = fetch_feed(feed)
        with db() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT 1 FROM feeds WHERE id=? AND url=?", (feed["id"],feed["url"])).fetchone():
                return
            for item in items:
                frontier.merge(c,item)
            c.execute("UPDATE feeds SET updated=?,error='' WHERE id=?",
                      (dt.datetime.now().strftime("%m-%d %H:%M"),feed["id"]))
    except Exception as exc:
        with db() as c:
            c.execute("UPDATE feeds SET error=? WHERE id=?",(str(exc)[:140],feed["id"]))


def refresh():
    init()
    with db() as c:
        feeds = [dict(row) for row in c.execute("SELECT * FROM feeds")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(refresh_feed, feeds))
    with db() as c:
        c.execute("INSERT OR REPLACE INTO settings VALUES('last_sync',?)",(str(time.time()),))


if __name__ == "__main__":
    refresh()
    import newspaper
    issue=newspaper.publish()
    print('AI Daily',issue['day'],len(issue['stories']),'stories')
