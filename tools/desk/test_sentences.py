"""Check full sentences and grammar with a private catalogue and no outside traffic."""
from pathlib import Path
import os
import unittest
from playwright.sync_api import sync_playwright
import server
from study_test_host import offline_profile

KEY='9a7cf64d78ef2b9c49c0221a'


class Sentences(unittest.TestCase):
    def test_sentence_tools(self):
        with offline_profile(server) as (root,attach), sync_playwright() as w:
            out=Path(os.getenv('SHIBEI_TEST_SHOTS',root/'shots'))
            out.mkdir(exist_ok=True,parents=True)
            check(w,attach,out)


def check(w,attach,out):
    browser=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    p=browser.new_page(viewport=dict(width=1460,height=980))
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.set_default_timeout(9000)
    attach(p)
    p.locator('button.nav[data-id=all]').click()
    p.locator('article[data-id="'+KEY+'"]').click()
    v=p.locator('#player')
    p.wait_for_selector('.cue')
    def shot(name):
        p.wait_for_timeout(300)
        p.screenshot(path=out/(name+'.png'))
    def act(name):
        p.locator('[data-act='+name+']').first.click()
    try:
        rows=p.request.get(server.BASE+'/api/sentences/'+KEY).json()
        source=p.request.get(server.BASE+'/api/cues/'+KEY).json()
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
        def diagram(i):
            p.wait_for_selector('.scSyntax .scUnit')
            assert ''.join(''.join(p.locator('.scUnit').all_text_contents()).split())==''.join(rows[i][2].split())
            assert p.locator('.scUnit.essential').count()>0
            assert not p.locator('.scDetail').count()
        diagram(3)
        shot('grammar')
        p.locator('[data-card-action=practice]').click()
        assert p.inner_text('.practice p')==rows[3][2]
        p.locator('#shadow [data-act=grammar]').click()
        diagram(3)
        p.locator('[data-card-action=close]').click()
        act('dual')
        p.wait_for_selector('#c3 .zh')
        assert p.locator('.zh').count()==len(rows)
        shot('practice')
        act('endShadow')
        p.locator('#c4 .term').first.click()
        p.locator('.wordCard [data-a=sentence]').click()
        diagram(4)
        shot('long')
        p.locator('[data-card-action=close]').click()
        with p.expect_response(lambda r:r.url.endswith('/api/lesson') and r.request.post_data_json.get('index')==7) as lookup:
            p.locator('#c7').click(position={'x':4,'y':10})
        p.wait_for_selector('[data-card-action=play]')
        # A cached diagram replaces the button asynchronously.
        if not lookup.value.json().get('result') and lookup.value.request.post_data_json.get('cache_only'):
            p.locator('[data-mode=grammar]').click()
        diagram(7)
        assert not errors,errors
        print('PASS grammar via row, practice, word, sentence menu. Cached answers, bilingual and complete contexts OK.')
    except Exception:
        print(errors)
        shot('failure')
        raise
    finally:browser.close()

if __name__=='__main__':
    unittest.main()
