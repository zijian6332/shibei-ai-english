"""Check the actual desktop UI, blocking all mutations and outside browser traffic."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json
OUT=Path(__file__).resolve().parents[2]/'04_学习记录/整句与语法验收'
OUT.mkdir(exist_ok=True,parents=True)
BASE='http://127.0.0.1:18762/'
KEY='9a7cf64d78ef2b9c49c0221a'
def control(r):
    if not r.request.url.startswith(BASE):return r.abort()
    if r.request.method!='GET' and not r.request.url.endswith(('/lookup','/lesson')):
        return r.fulfill(json={'ok':True})
    r.continue_()
with sync_playwright() as w:
    browser=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    p=browser.new_page(viewport=dict(width=1460,height=980))
    p.route('**/*',control)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.set_default_timeout(9000)
    p.goto(BASE)
    p.locator('button.nav[data-id=all]').click()
    p.locator('article[data-id="'+KEY+'"]').click()
    v=p.locator('#player')
    p.wait_for_selector('.cue')
    def shot(name):
        p.wait_for_timeout(300)
        p.screenshot(path=OUT/(name+'.png'))
    def act(name):
        p.locator('[data-act='+name+']').first.click()
    try:
        rows=p.request.get(BASE+'api/sentences/'+KEY).json()
        source=p.request.get(BASE+'api/cues/'+KEY).json()
        assert ' '.join(r[2] for r in rows)==' '.join(r[2] for r in source)
        print('All words preserved',len(source),'->',len(rows))
        for i,head,tail in [(3,'At Forethought,','more productive.'),(4,'To make','human brain!'),(7,'All of','a biological neural network.')]:
            cell=p.locator('#c'+str(i))
            assert rows[i][2].startswith(head) and rows[i][2].endswith(tail)
            assert rows[i][2] == cell.locator('div').inner_text()
            print(i,rows[i])
        p.locator('#c3 [data-act=seek]').click()
        p.locator('#caption').filter(has_text='At Forethought').wait_for()
        v.evaluate("v=>v.pause()")
        shot('sentences')
        p.locator('#c3 [data-act=grammar]').click()
        p.wait_for_selector('.syntax')
        assert p.locator('.syntax dd').count()==3 and 'tools' in p.inner_text('.syntax')
        assert '本地缓存' in p.inner_text('#grammarResult')
        shot('grammar')
        act('practiceHere')
        assert p.inner_text('.practice p')==rows[3][2]
        p.locator('#shadow [data-act=grammar]').click()
        p.wait_for_selector('.syntax')
        assert '本地缓存' in p.inner_text('#grammarResult')
        act('close')
        act('dual')
        p.wait_for_selector('#c3 .zh')
        assert p.locator('.zh').count()==len(rows)
        shot('practice')
        act('endShadow')
        p.locator('#c4 .term').first.click()
        p.wait_for_selector('#pop')
        assert rows[4][2] in p.inner_text('#pop')
        p.locator('#pop [data-act=grammar]').click()
        p.wait_for_selector('.syntax')
        assert 'other things' in p.inner_text('.syntax') and rows[4][2]==p.inner_text('.sentenceExample')
        shot('long')
        act('close')
        p.locator('#c7').click(position={'x':4,'y':10})
        p.wait_for_selector('[data-act=hearHere]')
        assert p.inner_text('.sentenceExample')==rows[7][2]
        p.locator('dialog [data-act=grammar]').click()
        p.wait_for_selector('.syntax')
        assert 'network' in p.inner_text('.syntax')
        assert not errors,errors
        print('PASS grammar via row, practice, word, sentence menu. Cached answers, bilingual and complete contexts OK.')
    except Exception:
        print(errors)
        shot('failure')
        raise
    finally:browser.close()
