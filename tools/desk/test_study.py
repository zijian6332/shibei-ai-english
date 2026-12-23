"""Integration smoke test for the current desktop study flow on a disposable profile."""
import os
import re
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
import server as s
from study_test_host import offline_profile
from vocab_core import scheduler as sch

ARTICLE = '59a3bc9939b05d6be576fd5b'


class Study(unittest.TestCase):
    def test_study_flow(self):
        with offline_profile(s, ARTICLE) as (root, attach):
            run(root, attach)


def schedule(entry):
    start=int(time.time())
    st,_=sch.apply_rating(None,sch.Rating.Again,start,memory_mode='fsrs')
    good,_=sch.apply_rating(None,sch.Rating.Good,start,memory_mode='fsrs')
    word={'w':'linguaclip:'+entry['word']}
    states={word['w']:st}
    assert not sch.due_queue([word],states,st['due']-1)
    assert sch.due_queue([word],states,st['due'])[0][1]['w']==word['w']
    assert st['due']<good['due']
    print('PASS FSRS boundary',word['w'],'Again',st['due']-start,'Good',good['due']-start)


def run(root,attach):
    out=Path(os.environ.get('SHIBEI_TEST_SHOTS',root/'shots'))
    out.mkdir(parents=True,exist_ok=True)
    initial=s.state()
    k=next(x['id'] for x in initial['items'] if x['title']=='AI: How Neural Networks Work')
    sentences=s.sentence_rows(k)
    idx=next(i for i,(_,_,text) in enumerate(sentences) if text.endswith("called neurons."))
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files\Google\Chrome\Application\chrome.exe',headless=True,
              args=['--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream'])
        ctx=b.new_context(viewport={'width':1460,'height':1020})
        p=ctx.new_page()
        p.set_default_timeout(10000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        p.on('response',lambda r:errors.append(str(r.status)+' '+r.url) if r.status>=400 else None)
        attach(p)
        def act(key):p.locator('[data-act="'+key+'"]').first.click()
        def wait(expr,n=120):
            for _ in range(n):
                if p.evaluate(expr):return
                p.wait_for_timeout(100)
            raise AssertionError(expr)
        def shot(name):p.screenshot(path=out/(name+'.png'))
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
            expect(p.locator('.foldNote,#note,[data-act=note],[data-act=quote]')).to_have_count(0)
            act('explain')
            p.fill('dialog textarea','神经元和神经网络有什么关系？')
            # Exercise the explanation UI without a paid generation.
            with patch.object(s.study,'lesson',return_value={'result':'神经元是神经网络的基本单元。','cached':True}):
                act('ask')
                p.wait_for_selector('.analysisText')
            assert '神经' in p.inner_text('.analysisText')
            shot('explain')
            expect(p.locator('[data-act=saveAnswer]')).to_have_count(0)
            p.keyboard.press('Escape')
            expect(p.locator('dialog')).not_to_be_visible()
            print('AI explanation generated without a note-draft action')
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
            p.wait_for_selector('.wordCard .saved,.wordCard .wcError')
            assert not p.locator('.wordCard .wcError').count(),p.locator('.wcError').all_text_contents()
            p.locator('.wordCard [data-a=close]').click()
            assert s.words()[0]['media_id']==k and s.words()[0]['text']==e[2]
            schedule(s.words()[0])
            p.reload()
            with ctx.expect_page() as opening:
                p.locator('#reviewEntry').click()
            mini=opening.value
            mini.set_default_timeout(10000)
            expect(mini.locator('.rvQuestion')).to_contain_text(s.words()[0]['word'])
            mini.locator('[data-r="answer:unknown"]').click()
            expect(mini.locator('.rvMeaning')).to_be_visible()
            expect(mini.locator('.rvContext, .rvSource')).to_have_count(0)
            mini.screenshot(path=out/'recall.png')
            mini.close()
            # The compact review window shows the meaning. Revisit the clip from 词句收录.
            p.locator('.nav[data-id=saved]').click()
            saved=p.locator('.savedWord').first
            expect(saved.locator('.rvContext').first).to_contain_text(e[2])
            saved.locator('.rvSource').first.click()
            p.wait_for_selector('video')
            p.wait_for_selector('.cue')
            wait("document.querySelector('video').currentTime>="+str(e[0]))
            assert abs(p.locator('video').evaluate('v=>v.currentTime')-e[0])<2
            print('Word to original clip',e[0])
            # Use a known, cached article so today's feed never changes the test.
            p.locator('.nav[data-id=all]').click()
            p.fill('#search','GPT-Live')
            p.locator(f'article[data-id="{ARTICLE}"]').click()
            line=p.locator('#localStory .readLine[data-i="1"]').first
            line.focus()
            p.keyboard.press('Enter')
            p.wait_for_selector('.scUnit.essential')
            print('Article grammar',p.inner_text('.scSyntax')[:72])
            shot('featured')
            p.keyboard.press('Escape')
            p.keyboard.press('Escape')
            p.locator('[data-act=go][data-id=all]').click()
            p.fill('#search','Neural Networks Work')
            p.locator('article[data-id="'+k+'"] [data-act=edit]').click()
            p.fill('[name=tags]','神经网络，标签验收')
            p.locator('dialog [type=submit]').click()
            p.wait_for_selector('dialog',state='hidden')
            p.fill('#search','标签验收')
            assert p.locator('article').count()==1
            row=p.locator('article[data-id="'+k+'"]')
            if not row.locator('[data-act=star].star').count():
                row.locator('[data-act=star]').click()
            expect(row.locator('[data-act=star]')).to_have_class(re.compile(r'\bstar\b'))
            p.locator('[data-act=go][data-id=star]').click()
            assert p.locator("article").filter(has_text="Neural Networks Work").count()==1
            print('Tags, search, star PASS')
            assert not errors,errors
            print('PASS')
        except Exception:
            print('Current DOM', p.evaluate("""() => ['dialog[open]','#localStory','.readLine','article','.scUnit','#player'].map(
                  sel=>[sel,document.querySelectorAll(sel).length])"""))
            p.screenshot(path=out/'study-error.png')
            print('toast',p.locator('#toast').all_text_contents(),errors[:4])
            raise
        finally:
            b.close()

if __name__=='__main__':
    unittest.main()
