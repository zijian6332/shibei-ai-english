"""Build sentence-sized practice units without editing the original subtitles."""
from functools import lru_cache
from pathlib import Path
import hashlib,html,json,logging,re,threading
import library as lib
import clip_sync

CACHE=lib.ROOT/'config/sentence-cache'
LOCK=threading.RLock()
ABBREV={'mr.','mrs.','ms.','dr.','prof.','st.','jr.','sr.','e.g.','i.e.','vs.','no.','fig.','u.s.','u.k.'}

def cues(path):
    text=path.read_text(encoding="utf-8-sig",errors="replace")
    for block in re.split(r"\n\s*\n",text):
        timing = re.search(r"(?m)^((?:\d+:)?\d+:\d+[.,]\d+)\s*-->\s*((?:\d+:)?\d+:\d+[.,]\d+).*\n",block)
        if not timing:
            continue
        def seconds(value):
            result=0
            for part in value.replace(",",".").split(":"):
                result=result*60+float(part)
            return result
        line=html.unescape(re.sub("<[^>]*>", "",block[timing.end():])).replace("\\h"," ")
        yield [seconds(timing[1]),seconds(timing[2])," ".join(line.strip("\ufeff").split())]

def endmark(word,following):
    w=word.rstrip(')"”’\']}')
    if not w.endswith(('.','!','?','。','！','？')):return False
    if w.lower() in ABBREV or re.fullmatch(r'[A-Z]\.',w):return False
    if re.fullmatch(r'(?:[A-Za-z]\.){2,}',w) and following[:1].islower():return False
    return not (w.endswith('...') and following[:1].islower())

def tokenize(cues):
    words=[]
    for i,(start,end,text) in enumerate(cues):
        parts=text.split()
        weights=[max(2,len(w.strip('.,?!:;"')))**.72 for w in parts]
        scale=(end-start)/max(1,sum(weights))
        for token,n in zip(parts,weights):
            words.append([start,start+n*scale,token,i])
            start+=n*scale
    return words

def split(cues,words):
    starts=[0]
    for i,(a,b,w,row) in enumerate(words[:-1]):
        nxt=words[i+1]
        boundary=endmark(w,nxt[2])
        if row!=nxt[3]:
            gap=cues[nxt[3]][0]-cues[row][1]
            if gap>3.0 or (i-starts[-1]>=60 and gap>.35) or i-starts[-1]>=90:boundary=True
        if boundary:starts.append(i+1)
    starts.append(len(words))
    return list(zip(starts,starts[1:]))

def units(cues,media=None):
    words=tokenize(cues)
    if not words:return [],False
    groups=split(cues,words)
    estimate=[w[:] for w in words]
    aligned=False
    if media:
        try:
            import sentence_audio
            work=[w[:3] for w in words]
            aligned=sentence_audio.align(media,work)
            if aligned:
                for w,x in zip(words,work):w[:2]=x[:2]
        except Exception:logging.exception('Using estimated sentence boundaries')
    out=[]
    for k,(a,b) in enumerate(groups):
        left,right=words[a][0],words[b-1][1]
        start=max(0,left-.16) if aligned else left
        end=right+.18 if aligned else right
        if out:
            prev=words[a-1][1]
            if start<out[-1][1]:
                mid=(left+prev)/2
                if mid<=out[-1][0]+.06 or mid>=end-.06:
                    mid=(estimate[a-1][1]+estimate[a][0])/2
                start=out[-1][1]=round(max(out[-1][0]+.08,mid),3)
        text=' '.join(w[2] for w in words[a:b])
        out.append([round(start,3),round(max(end,start+.08),3),text])
    return out,aligned

def _media_stamp(media):
    stat=media.stat() if media and media.is_file() else None
    return stat and (stat.st_size,stat.st_mtime_ns)

def _cache_path(cues,stamp):
    digest=hashlib.sha256(lib.dump(['v1',cues,stamp]).encode()).hexdigest()
    return CACHE/(digest+'.json')

@lru_cache(maxsize=24)
def _subtitle_digest(path,sub_stamp,media_stamp):
    return _cache_path(list(cues(path)),media_stamp)

@lru_cache(maxsize=24)
def _cached_text(path,stamp):
    lines=[' '.join(row[2].split()) for row in json.loads(path.read_text(encoding='utf8'))['rows']]
    return ' '.join(lines),lines

def cached_text(item):
    """Read existing aligned English only. Never run ASR, fetch or write for review."""
    sub=Path(item['sub'])
    media=Path(item['file']) if item.get('file') else None
    cached=_subtitle_digest(sub,_media_stamp(sub),_media_stamp(media))
    return _cached_text(cached,_media_stamp(cached))

def build(item,cues):
    if not cues:return []
    media=Path(item['file']) if item.get('file') else None
    path=_cache_path(cues,_media_stamp(media))
    # Preview clips already have local ASR timings. Avoid decoding up to 20
    # minutes of a long episode and running a second speech model for a preview.
    # Keep existing alignments and the standard full-subtitle path unchanged.
    if item.get('auto_sub') and item.get('excerpt_minutes') and not path.is_file():
        return units(cues)[0]
    with LOCK:
        if path.is_file():return json.loads(path.read_text(encoding='utf8'))['rows']
        rows,aligned=units(cues,media)
        if aligned:
            CACHE.mkdir(exist_ok=True,parents=True)
            clip_sync.save(path,lib.dump(dict(rows=rows,aligned=True)).encode('utf8'))
        return rows
