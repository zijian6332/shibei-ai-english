"""Isolated browser and scheduler acceptance. Never open the physical microphone."""
import os,json,shutil,sqlite3,tempfile,threading,time,subprocess,sys,datetime
from pathlib import Path
os.environ["STUDY_DESK_PORT"]="18765"
import server as s
from playwright.sync_api import sync_playwright
from waitress import create_server

OUT=s.ROOT/"04_学习记录/拾听验收_20261220"
V=Path(r"D:\personal_project\doing\vocab-app\vocab-app")
def run(root):
    with s.lib.db() as c,sqlite3.connect(root/"test.sqlite") as d:c.backup(d)
    d.close()
    s.lib.DB=root/"test.sqlite"
    s.lib.FRONT=root/"front"
    s.VAULT=root/'vault'
    (s.VAULT/'.obsidian').mkdir(parents=True)
    s.NOTE_DIR=s.VAULT/'学习记录/AI英语'
    s.clip_sync.BOOK=root/'linguaclip.json'
    s.clip_sync.ARCHIVE=root/'archive.json'
    initial=s.state()
    k=next(x['id'] for x in initial['items'] if x['title']=='AI: How Neural Networks Work')
    sentences=s.sentence_rows(k)
    idx=next(i for i,(_,_,text) in enumerate(sentences) if text.endswith("called neurons."))
    ws=create_server(s.app,host='127.0.0.1',port=s.PORT,threads=8)
    threading.Thread(target=ws.run,daemon=True).start()
    def schedule():
        code="""
import json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'app'))
import scheduler as sch
from linguaclip_book import ClipBook
root=Path(sys.argv[1])
w=ClipBook(root).entries[0]
start=int(time.time())
st,_=sch.apply_rating(None,sch.Rating.Again,start,memory_mode='fsrs')
good,_=sch.apply_rating(None,sch.Rating.Good,start,memory_mode='fsrs')
states={w['w']:st}
assert not sch.due_queue([w],states,st['due']-1)
assert sch.due_queue([w],states,st['due'])[0][1]['w']==w['w']
assert st['due']<good['due']
assert w['context']
(root/'progress.json').write_text(json.dumps(dict(states=states,memory_mode='fsrs')),encoding='utf8')
print('FSRS',w['w'],'again seconds',st['due']-start,'good seconds',good['due']-start,'boundary verified')
"""
        print(subprocess.check_output([str(V/'.venv/Scripts/python.exe'),'-c',code,str(root)],cwd=V,text=True,encoding="utf8").strip())
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True,
              args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
        p=b.new_page(viewport={'width':1460,'height':1020})
        p.set_default_timeout(10000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('response',lambda r:errors.append(str(r.status)+' '+r.url) if r.status>=400 else None)
        p.goto(s.BASE)
        def act(key):p.locator('[data-act="'+key+'"]').first.click()
        def wait(expr,n=120):
            for _ in range(n):
                if p.evaluate(expr):return
                p.wait_for_timeout(100)
            raise AssertionError(expr)
        def shot(name):p.screenshot(path=OUT/(name+'.png'))
        try:
            p.wait_for_selector('.hero')
            p.wait_for_timeout(300)
            shot('home')
            p.locator('button.nav[data-id=all]').click()
            p.locator('article[data-id="'+k+'"]').click()
            p.wait_for_selector('.cue')
            p.locator('.cue [data-act=seek]').nth(idx).click()
            wait("document.querySelector('#caption').textContent.includes('called neurons.')")
            p.wait_for_selector('#caption .term')
            p.locator('video').evaluate('v=>v.pause()')
            act('dual')
            p.wait_for_selector(f'#c{len(sentences)-1} .zh')
            assert p.locator('.zh').count()==len(sentences) and p.locator('#translation').text_content()
            assert all(any('\u4e00'<=ch<='\u9fff' for ch in t) for t in p.locator('.zh').all_text_contents())
            print('Bilingual cache',p.locator('.zh').count(),p.locator('#translation').text_content())
            shot('bilingual')
            act('quote')
            assert '>' in p.input_value('#note')
            act('explain')
            p.fill('dialog textarea','神经元和神经网络有什么关系？')
            act('ask')
            p.wait_for_selector('.analysisText',timeout=65000)
            assert '神经' in p.inner_text('.analysisText')
            shot('explain')
            act('saveAnswer')
            act('note')
            wait("document.querySelector('#note').value===''")
            md=next(s.NOTE_DIR.glob('*.md')).read_text('utf8')
            assert 'AI 讲解' in md and '神经' in md and '>' in md and '本地媒体' in md
            print("Excerpt and AI explanation saved in test vault")
            act('shadow')
            act('listenOne')
            wait("!document.querySelector('video').paused")
            p.locator('video').evaluate("v=>v.currentTime="+str(sentences[idx][1]-.2))
            wait("document.querySelector('video').paused")
            assert abs(p.locator('video').evaluate('v=>v.currentTime')-sentences[idx][1])<.15
            act('record')
            wait("document.querySelector('[data-act=record]').textContent.includes('停止')")
            p.wait_for_timeout(1300)
            act('record')
            p.wait_for_selector('#recording audio')
            p.locator('#recording audio').evaluate('a=>a.play()')
            wait("document.querySelector('#recording audio').currentTime>.2")
            print('Synthetic microphone captured and played',p.locator('#recording audio').evaluate('a=>a.currentTime'))
            shot('shadow')
            act('endShadow')
            act('loop')
            e=sentences[idx]
            p.locator('video').evaluate("v=>{v.currentTime="+str(e[1]-.2)+";v.play()}")
            wait("document.querySelector('video').currentTime<"+str(e[0]+1))
            p.locator("video").evaluate('v=>v.pause()')
            act('loop')
            print('Loop returned to',round(p.locator('video').evaluate('v=>v.currentTime'),2),'from',e[1])
            p.locator('.cue').nth(idx).locator('.term').last.click()
            p.locator('.wordCard [data-a=save]').click()
            p.wait_for_selector('.wordCard .saved')
            p.locator('.wordCard [data-a=close]').click()
            assert s.words()[0]['media_id']==k and s.words()[0]['text']==e[2]
            schedule()
            p.reload()
            p.locator('[data-act=go][data-id=words]').click()
            p.wait_for_selector('.recall')
            assert '已排期' in p.inner_text('.recall')
            print('Word with FSRS',p.inner_text('.recall')[:74])
            shot('recall')
            act('origin')
            wait("document.querySelector('video').currentTime>="+str(e[0]))
            assert abs(p.locator('video').evaluate('v=>v.currentTime')-e[0])<2
            print('Word to original clip',e[0])
            p.locator('[data-act=go][data-id=daily]').click()
            p.locator('.readLine').first.press('Enter')
            if p.locator('[data-mode=grammar]').count():p.locator('[data-mode=grammar]').click()
            p.wait_for_selector('.scUnit',timeout=140000)
            assert p.locator('.scUnit.essential').count()
            print('Featured story grammar',p.inner_text('.scSyntax')[:72])
            shot('featured')
            p.locator('[data-act=go][data-id=all]').click()
            p.fill('#search','Neural Networks Work')
            act('edit')
            p.fill('[name=tags]','神经网络，标签验收')
            p.locator('dialog [type=submit]').click()
            p.wait_for_selector('dialog',state='hidden')
            p.fill('#search','标签验收')
            assert p.locator('article').count()==1
            p.select_option('[data-filter=tags]',label='标签验收')
            act('star')
            p.locator('[data-act=go][data-id=star]').click()
            assert p.locator("article").filter(has_text="Neural Networks Work").count()==1
            print('Tags, search, star PASS')
            assert not errors,errors
            print('PASS')
        except Exception:
            shot("study-error")
            print('toast',p.inner_text('#toast'),errors)
            raise
        finally:
            b.close()
            ws.close()
with tempfile.TemporaryDirectory() as tmp:run(Path(tmp))
