"""Read-only checks against the loopback app, no playback progress or user notes written."""
from pathlib import Path
import time,requests,hashlib,json
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[2]
out=root/'04_学习记录/拾听验收_20261220'
url='http://127.0.0.1:18762'
d=requests.get(url+'/api/state',timeout=10).json()
print(d["review"],len(d['items']))
h=hashlib.sha256((root/'config/daily.json').read_bytes()).hexdigest()
assert h=='2f560fa63292f594a5095cae99f473e39995c5730da716246a484bb75dbf9237'
summary=dict(config_sha256=h,items=len(d['items']),feeds=[dict(source=f['source'],updated=f['updated'],error=f['error']) for f in d['feeds']],media=[])
with sync_playwright() as w:
    b=w.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",headless=True)
    p=b.new_page(viewport={"width":1380,"height":920})
    errors=[]
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.goto(url)
    p.wait_for_selector('.hero',timeout=12000)
    assert p.locator('[data-id=words]').count()
    for x in d['items']:
        if not x["local"]:continue
        r=p.evaluate("""async id=>{
          const media=document.createElement('video');media.src='/media/'+id;media.muted=true;await media.play();
          await new Promise(r=>setTimeout(r,500));media.pause();let res=[media.currentTime,media.duration];media.removeAttribute('src');media.load();return res}""",x['id'])
        sub=requests.get(url+'/api/cues/'+x['id']).json()
        assert r[0]>0 and r[1]>0 and all(0<=a<e and t and '-->' not in t for a,e,t in sub)
        summary["media"].append(dict(title=x['title'],elapsed=r[0],duration=r[1],cues=len(sub)))
        print(x['title'][:35],r,len(sub))
    p.locator('[data-id=words]').click()
    if d['words']:assert p.locator('.recall').count()==len(d['words'])
    print("original links",p.locator('[data-act=origin]').count())
    assert not errors,errors
    b.close()
after=requests.get(url+'/api/state').json()
assert [(x['id'],x['position'],x['done']) for x in d['items']]==[(x['id'],x['position'],x['done']) for x in after['items']]
print("No position/done changes. Same config hash. PASS")
(out/'live.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
