"""Run directly to check practice in headless Edge without network or personal data."""
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch
import wave

from playwright.sync_api import sync_playwright

import library as lib
import newspaper
import server
from test_quiz import QuizTests, TEXT, QUESTION, response


def exercise(fixture, root):
    client = server.app.test_client()
    errors = []
    requests = []
    collected = []
    audio = root/'test.wav'
    with wave.open(str(audio), 'wb') as stream:
        stream.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
        stream.writeframes(b'\0\0'*8000*4)
    sub = root/'captions.srt'
    sub.write_text('1\n00:00:00,000 --> 00:00:03,000\n'+TEXT,encoding='utf8')
    podcast = dict(id='b'*24, title='Robot delivery', kind='播客', sub=str(sub), file=str(audio),
                   auto_sub=True, excerpt_minutes=5)
    with lib.db() as c:
        lib.upsert(c, podcast)
        newspaper.setup(c)
        stories=[dict(item=k*24,title='Delivery robot report '+k,deck=TEXT) for k in 'cd']
        c.execute('INSERT INTO newspaper VALUES(?,?,?)',('2026-12-22',1,lib.dump(stories)))
    fixture.post.return_value=response(dict(questions=[
        QUESTION, dict(QUESTION,stem='Which item did the robot follow?',evidence=[4])]))

    def handle(route):
        req=route.request
        path=urlsplit(req.url).path
        if path=='/api/quiz':
            data=req.post_data_json
            requests.append(data['op'])
            res=client.post(path, json=data, base_url=server.BASE, headers={
                'Origin':server.BASE,'X-Study':'1','X-Shibei-Session':server.SESSION.decode()})
            return route.fulfill(status=res.status_code,json=res.json)
        if path=='/api/state':
            return route.fulfill(json=dict(items=[],groups=[],words=[],feeds=[],tasks={},listen=dict(pick={})))
        if path=='/api/lookup':
            return route.fulfill(json=dict(lemma=req.post_data_json['word'],meaning='例词'))
        if path=='/api/grammarReview':
            collected.append(req.post_data_json)
            return route.fulfill(json={'ready':False})
        if path.startswith('/media/'):
            return route.fulfill(path=audio,content_type='audio/wav')
        if path.startswith('/api/'):
            return route.fulfill(json={'result':None})
        if path=='/' or path.startswith('/static/'):
            if path in ('/static/review.css','/static/review.js'):
                return route.fulfill(body='',content_type='text/css' if path.endswith('css') else 'application/javascript')
            return route.fulfill(path=lib.HERE/'static'/('index.html' if path=='/' else Path(path).name))
        return route.abort()

    with sync_playwright() as w:
        browser=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
        page=browser.new_page(viewport={'width':1300,'height':820})
        page.set_default_timeout(4500)
        page.route('**/*',handle)
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(server.BASE+'/')
        def click(action):
            page.locator('#shibeiQuiz [data-quiz="'+action+'"]').first.click()
        def start(key):
            page.evaluate('id=>openQuiz({id})',key)
            click('count:1')
            click('start')
            page.locator('.qStem').wait_for()
        def close():
            click('close')
            page.locator('#shibeiQuiz').wait_for(state='detached')
        def tools(selector,collect=False):
            page.locator(selector+' .readWord').first.click()
            page.locator('#shibeiQuiz .wordCard').wait_for()
            page.keyboard.press('Escape')
            page.locator(selector).first.evaluate('''el=>{
                const range=document.createRange()
                range.selectNodeContents(el)
                const sel=getSelection()
                sel.removeAllRanges()
                sel.addRange(range)
                el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}))
            }''')
            page.locator('#shibeiQuiz .scSentence [data-mode="grammar"]').wait_for()
            if collect:
                with page.expect_response('**/api/grammarReview'):
                    page.locator('#shibeiQuiz .scSentence [data-card-action="collect"]').click()
            page.keyboard.press('Escape')
        start(fixture.article['id'])
        assert page.locator('.qOption').count()==4
        assert page.locator('.qMarked,.qReason').count()==0
        for selector in ('.qStem .qStudy','.qOption .qStudy','.qOriginal .qStudy'):
            tools(selector)
            assert page.locator('.qOption.filled').count()==0
        click('advance')
        click('pick:1')
        click('blank')
        click('pick:2')
        click('submit')
        page.locator('.qReason').wait_for()
        assert page.locator('.qPractice h2').inner_text()=='答对 1 / 2'
        assert 'green stripe' in page.locator('.qMarked').inner_text()
        tools('.qMarked')
        click('proof')
        click('retry')
        assert page.locator('.qSteps button').count()==1
        correct=page.locator('.qOption').filter(has_text='A green stripe')
        correct.locator('button.qLetter').click()
        click('submit')
        assert page.locator('.qPractice h2').inner_text()=='答对 1 / 1'
        assert requests==['source','start','grade']
        assert fixture.post.call_count==1
        close()
        start(fixture.article['id'])
        assert '本地缓存' in page.locator('.qSteps').inner_text()
        assert fixture.post.call_count==1
        close()
        start(podcast['id'])
        assert '本机自动字幕 · 前 5 分钟' in page.locator('.qType').inner_text()
        click('pick:1')
        click('advance')
        click('pick:1')
        click('submit')
        page.locator('.qProof:not(:empty)').wait_for()
        tools('.qProof .qStudy')
        click('sub')
        click('speed')
        click('listen')
        page.wait_for_function('''() => {
            const a = document.querySelector('#shibeiQuiz audio')
            return a.currentTime > 1 && a.paused
        }''')
        end=page.locator('#shibeiQuiz audio').evaluate('a=>a.currentTime')
        assert 1 < end < 2.95, end
        print('Playback stopped at',round(end,3),'of 4 s')
        page.set_viewport_size(dict(width=412,height=760))
        assert page.locator('.qPractice').evaluate('el=>el.scrollWidth<=el.clientWidth')
        close()
        assert fixture.post.call_count==2
        page.evaluate("openQuiz({unit:'press',day:'2026-12-22',number:1})")
        click('count:1')
        click('start')
        tools('.qStem .qStudy',collect=True)
        assert collected[-1]['id']=='d'*24
        assert collected[-1]['locator']==dict(unit='press',day='2026-12-22',number=1,index=0)
        close()
        assert not errors,errors
        browser.close()
        print('Reader, lookup, sentence tools, paging, grade, retry, cache, audio and press source passed.')


if __name__=='__main__':
    fixture=QuizTests()
    try:
        fixture.setUp()
        with patch('sentence_audio.align',return_value=False):
            exercise(fixture,fixture.root)
    finally:
        fixture.doCleanups()
