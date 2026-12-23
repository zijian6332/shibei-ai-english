"""Run as a script: Edge smoke test with an isolated study database and word book.
Pass --ai to test the configured provider on the synthetic example only.
Pass --zotero and/or --judge to check local attachments with remote AI calls blocked.
"""
import json
import os
from pathlib import Path
from unittest.mock import Mock, patch
import sqlite3
import sys
import tempfile
import threading

import pymupdf
from playwright.sync_api import sync_playwright, expect
from waitress import create_server

def sample(root):
    doc=pymupdf.open()
    p=doc.new_page()
    p.insert_text((55,75),'Abstract',fontsize=19)
    p.insert_text((55,106),'The model learns patterns from examples.',fontsize=18)
    p.insert_text((55,138),'We use a small table to store the learned patterns.',fontsize=15)
    p.insert_text((55,176),'The model compares each model with a baseline.',fontsize=15)
    p.insert_text((55,215),'We count 6 , 858 items ( 75.5 % ) on May 2, 2026 .',fontsize=15)
    p.insert_text((55,250),'Seeds: (42, 77, 100, 200, 777).',fontsize=15)
    p=doc.new_page()
    p.insert_text((55,75),'Method',fontsize=19)
    p.insert_text((55,106),'The lookup table stores the model predictions.',fontsize=16)
    pix=p.get_pixmap(matrix=pymupdf.Matrix(2,2))
    p=doc.new_page()
    p.insert_image(p.rect,pixmap=pix)
    doc.set_toc([[1,'Abstract',1],[1,'Method',2]])
    dest=root/'Example.pdf'
    doc.save(dest)
    doc.close()
    return dest

def run(root):
    os.environ['STUDY_DESK_PORT']='18778'
    os.environ.update(SHIBEI_LEARNING_DB=str(root/'learning.sqlite'),SHIBEI_VOCAB_USERDATA=str(root/'empty'),
                      SHIBEI_PERSONAL_BOOK=str(root/'book.json'),SHIBEI_WORD_ARCHIVE=str(root/'archive.json'),
                      SHIBEI_NO_REFRESH='1')
    import server as s
    src=sample(root)
    with s.lib.db() as original:
        copy=sqlite3.connect(root/'db.sqlite')
        original.backup(copy)
        copy.close()
    s.lib.DB=root/'db.sqlite'
    s.clip_sync.BOOK=root/'book.json'
    s.clip_sync.ARCHIVE=root/'archive.json'
    s.papers.ROOT=root/'papers'
    ws=create_server(s.app,host='127.0.0.1',port=s.PORT,threads=6)
    threading.Thread(target=ws.run,daemon=True).start()
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
        p=b.new_page(viewport={'width':1350,'height':860})
        p.set_default_timeout(9000)
        errors=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        l=p.locator
        click=lambda key:l('[data-tool="'+key+'"]').click()
        def shot(name):
            if '--screens' in sys.argv:p.screenshot(path=Path(tempfile.gettempdir())/('shibei-'+name+'.png'))
        remote_post=s.study.requests.post
        try:
            p.goto(s.BASE)
            l('.nav[data-id=papers]').click()
            l('.bar [data-act=paperAdd]').click()
            l('#pdfFile').set_input_files(src)
            wds=l('.pdfWords span')
            popup=l('#pdfSelection')
            manual_text=popup.locator('.manualText textarea')
            word_card=popup.locator('.wordCard')
            sentence_card=popup.locator('.studyCardHost')
            word_action=lambda key:word_card.locator('[data-a="'+key+'"]').click()
            card_action=lambda key:sentence_card.locator('[data-card-action="'+key+'"]').click()
            def selection_text():
                card_action('ask')
                text=popup.locator('.quoteAsk blockquote').inner_text()
                click('returnSelection')
                return text
            def drag(first,last):
                a=first.bounding_box()
                z=last.bounding_box()
                p.mouse.move(a['x']+3,a['y']+6)
                p.mouse.down()
                p.mouse.move(z['x']+4,z['y']+6,steps=14)
                p.mouse.up()
            wds.first.wait_for()
            l('[data-part]').first.wait_for()
            print('local',p.title(),l('.paperToolbar strong').inner_text(),wds.count())
            assert 'Example' in l('.paperToolbar strong').inner_text()
            wds.nth(2).click()
            assert not l('#paperCompose #pdfSelection').count()
            assert l('#pdfSelection').is_visible()
            word_card.locator('[data-a=save]').wait_for()
            assert not word_card.locator('[data-a=editOriginal],[data-a=edit]').count()
            assert l('#wordDialog').count()==0
            assert word_card.locator('h2').inner_text()=='model'
            assert not manual_text.is_visible() and l('#paperOutline').is_visible()
            assert abs(popup.bounding_box()['width']-396)<2
            shot('dictionary')
            word_action('save')
            word_card.locator('[data-a=save].saved').wait_for()
            word=json.loads(s.clip_sync.BOOK.read_text(encoding='utf8'))['words'][0]
            print('saved',word['video'],word['word'],word['text'])
            assert word['text']=='The model learns patterns from examples.' and '第 1 页' in word['video']
            if '--ai' in sys.argv:
                word_action('ask')
                popup.locator('.quoteAsk > textarea').fill('这个词在这里是什么意思？')
                popup.locator('.quoteAsk button[type=submit]').click()
                l('[data-cite]').first.wait_for(timeout=90000)
                print('answer',l('#pdfSelection .turn p').first.inner_text())
                l('[data-cite]').first.click()
                l('.pdfWords .marked').first.wait_for()
                shot('answer')
            p.keyboard.press('Escape')
            popup.wait_for(state='hidden')
            drag(wds.nth(1),wds.nth(6))
            copied=l('.pdfViewport').evaluate("""el => {
                const clipboardData = new DataTransfer()
                el.dispatchEvent(new ClipboardEvent('copy', {clipboardData, cancelable:true}))
                return clipboardData.getData('text/plain')
            }""")
            selected=selection_text()
            print('drag',selected)
            assert copied==selected==word['text']
            assert not sentence_card.locator('[data-card-action=edit]').count()
            if '--ai' in sys.argv:
                sentence_card.evaluate("""el => {
                 if(!el.querySelector('.scUnit'))el.querySelector('[data-mode=grammar]').click()
                }""")
                sentence_card.locator('button.scUnit').first.wait_for(timeout=90000)
                sentence_card.locator('button.scUnit').last.click()
                sentence_card.locator('.scDetail').wait_for()
                sentence_card.locator('[data-mode=bilingual]').click()
                sentence_card.locator('.scTranslation').wait_for()
                assert len(sentence_card.locator('.scTranslation').inner_text())>2
                assert not word_card.count() and not l('#pdfSelection .syntaxSentence').count()
                print('grammar',sentence_card.inner_text()[:150])
                shot('grammar')
                p.keyboard.press('Escape')
                wds.nth(2).click()
                with p.expect_response(lambda r:r.url.endswith('/api/paper') and r.request.post_data_json.get('op')=='grammar') as got:
                    word_action('sentence')
                assert got.value.json()['cached']
                sentence_card.locator('button.scUnit').first.wait_for()
                card_action('back')
                word_card.locator('[data-a=save].saved').wait_for()
                word_action('sentence')
                sentence_card.locator('button.scUnit').first.wait_for()
                card_action('ask')
                popup.locator('.quoteAsk > textarea').fill('这句话里的 patterns 是什么意思？')
                popup.locator('.quoteAsk button[type=submit]').click()
                l('#pdfSelection .turn').wait_for(timeout=90000)
                assert l('#paperTurns .turn blockquote').last.text_content()==word['text']
                print('sentence answer',l('.turn p').last.inner_text())
            p.keyboard.press('Escape')
            with p.expect_request('**/api/lookup') as lookup:
                wds.filter(has_text='model').last.click()
            assert lookup.value.post_data_json['occurrence']==2
            word_action('ask')
            assert popup.locator('.quoteAsk blockquote').inner_text()=='model'
            click('returnSelection')
            word_action('close')
            wds.filter(has_text='count').first.dblclick()
            assert selection_text()=='We count 6,858 items (75.5%) on May 2, 2026.'
            card_action('close')
            wds.filter(has_text='Seeds').first.dblclick()
            assert selection_text()=='Seeds: (42, 77, 100, 200, 777).'
            card_action('close')
            click('outline')
            l('#paperOutline [data-part]').filter(has_text='Method').first.click()
            l('.pdfPage[data-page="2"] .paperHeading').first.wait_for()
            assert p.input_value('.pages input')=='2'
            assert not l('.paperToolbar [data-tool=ocr],.paperToolbar [data-tool=next],.paperToolbar [data-tool=prev]').count()
            vp=l('.pdfViewport')
            vp.hover()
            p.mouse.wheel(0,vp.evaluate('v=>v.querySelectorAll(".pdfPage")[1].offsetHeight+16'))
            scan=l('.pdfPage[data-page="3"] .pdfWords span').filter(has_text='lookup').first
            scan.wait_for(timeout=25000)
            expect(l('.pages input')).to_have_value('3')
            assert '恢复' in l('[data-tool=ocr]').inner_text()
            print('ocr',l('.pdfPage[data-page="3"] .pdfWords span').all_text_contents())
            scan.dblclick()
            assert selection_text()=='The lookup table stores the model predictions.'
            assert not manual_text.is_visible() and l('#paperOutline').is_visible()
            p.keyboard.press('Escape')
            click('paste')
            click('ocr')
            scan.wait_for(state='detached')
            expect(l('[data-tool=ocr]')).to_be_enabled()
            click('paste')
            click('ocr')
            scan.wait_for(timeout=25000)
            click('paste')
            assert not manual_text.input_value() and not l('[data-tool=returnSelection]').is_visible()
            manual_text.fill('example')
            popup.locator('.manualText [type=submit]').click()
            word_card.locator('[data-a=save]').wait_for()
            assert word_card.locator('h2').inner_text()=='example'
            word_action('close')
            assert not popup.is_visible()
            click('paste')
            assert not manual_text.input_value()
            manual_text.fill('A short example.')
            popup.locator('.manualText [type=submit]').click()
            assert selection_text()=='A short example.'
            card_action('close')
            click('back')
            l('.paperRow button[data-open]').filter(has_text='Example').first.click()
            wds.first.wait_for()
            assert l('.pages input').input_value()=='3'
            click('back')
            # Real attachments exercise only local services, even when --ai was
            # requested for the synthetic examples above.
            if '--zotero' in sys.argv or '--judge' in sys.argv:
                def block_post(*args, **kwargs):
                    errors.append('Unexpected remote POST on an actual attachment')
                    raise AssertionError(errors[-1])
                s.study.requests.post=block_post
            if '--zotero' in sys.argv:
                l('.bar [data-act=paperAdd]').click()
                l('#zoteroQuery').fill('Setwise Approach')
                l('#zoteroResults button').filter(has_text='Setwise').first.click()
                wds.first.wait_for()
                l('[data-part]').first.wait_for()
                wds.filter(has_text='propose').first.click()
                print('Zotero words',wds.count(),word_card.locator('h2').inner_text())
                word_card.locator('[data-a=sentence]').wait_for()
                shot('reader')
                p.keyboard.press('Escape')
                wds.filter(has_text='propose').first.dblclick()
                sentence_card.locator('[data-card-action=ask]').wait_for()
                shot('sentence')
                selected=selection_text()
                print(selected[:160])
                assert selected.startswith('We propose') and selected.endswith('prompting approach.')
                assert l('.pdfWords .marked').count()>12
                click('plus')
                assert l('.pdfWords .marked').count()>12
                p.keyboard.press('Escape')
                p.fill('.pages input','5')
                p.press('.pages input','Enter')
                inline=l('.pdfPage[data-page="5"] [data-formula=inline]').filter(has_text='𝑘=').first
                inline.click()
                popup.locator('.formulaPreview img').evaluate('img=>img.decode()')
                assert popup.locator('.formulaCard textarea').input_value().replace(' ','')=='k=10'
                shot('setwise-formula')
                p.keyboard.press('Escape')
                print('PASS Zotero Setwise Unicode math, k=10')
            if '--judge' in sys.argv:
                if l('#paperReader').count():click('back')
                l('.bar [data-act=paperAdd]').click()
                l('#zoteroQuery').fill('Interaction-as-a-Judge')
                l('#zoteroResults button').filter(has_text='Interaction-as-a-Judge').first.click()
                wds.first.wait_for()
                l('[data-part]').first.wait_for()
                links=l('#paperOutline [data-part]')
                assert links.count()==10
                for i in range(links.count()):
                    link=links.nth(i)
                    title=link.locator('span').inner_text()
                    link.click()
                    l('.pdfWords .paperHeading').first.wait_for()
                    assert link.evaluate("el=>el.classList.contains('atPart')")
                    actual=' '.join(l('.pdfWords .paperHeading').all_text_contents())
                    assert title.rstrip('.') in actual, (title,actual)
                    print('jump',p.input_value('.pages input'),actual)
                    assert l('.pdfWords .paperHeading').first.evaluate('el=>el.getBoundingClientRect().top>0 && el.getBoundingClientRect().bottom<innerHeight')
                    if title=='Interaction-as-a-Judge':
                        assert p.input_value('.pages input')=='5' and link.locator('b').inner_text()=='方法'
                        shot('judge-method')
                p.fill('.pages input','6')
                p.press('.pages input','Enter')
                eq=l('.pdfPage[data-page="6"] [data-formula=display]').first
                eq.click()
                popup.locator('.formulaPreview img').evaluate('img=>img.decode()')
                label='where x is the user prompt'
                expect(popup.locator('.formulaDefinition')).to_contain_text(label)
                response=json.dumps(dict(answer='本地测试',evidence=[dict(page=7,quote=label)]))
                with patch.object(s.study,'ask',return_value=dict(result=response)) as ask:
                    popup.locator('.quoteAsk > textarea').fill('这里的 x 是什么？')
                    popup.locator('.quoteAsk [type=submit]').click()
                    popup.locator('[data-cite]').first.wait_for()
                    ask.assert_called_once()
                    guide,payload,thinking=ask.call_args.args
                    assert not thinking and 'LaTeX' in guide
                    assert r'\mathcal{L}_{BT}' in payload['selection']
                    assert 'Bradley–Terry' in payload['excerpts'][0]['text']
                    assert payload['excerpts'][1]['page']==7 and label in payload['excerpts'][1]['text']
                popup.locator('[data-cite]').first.click()
                expect(l('.pdfPage[data-page="7"] .marked').first).to_have_text('where')
                print('PASS real PDF to AI input and verified citation on next page, mocked model')
                links.filter(has_text='Abstract').first.click()
                l('.pdfWords .paperHeading').first.wait_for()
                datasets=wds.filter(has_text='complementary').first
                expected=('To this end, we collect two complementary datasets: 6,858 pairs of applications '
                          'with human preferences and corresponding agent traces, and 222 applications '
                          'with human-verified requirement labels.')
                with p.expect_request('**/api/lookup') as lookup:
                    datasets.click()
                assert lookup.value.post_data_json['text']==expected
                p.keyboard.press('Escape')
                datasets.dblclick()
                assert selection_text()==expected
                card_action('close')
                start=int(datasets.get_attribute('data-w'))-3
                drag(wds.nth(start),wds.filter(has_text='labels.').first)
                selected=selection_text()
                print('number spacing',selected)
                assert selected==expected.removeprefix('To this end, ')
                # Simulate the provider splitting one passage into two strings.
                with s.lib.db() as c:
                    c.execute('DELETE FROM study_cache')
                parts=['我们收集了两个互补的数据集，','包含 6,858 对应用和 222 个应用。']
                response=Mock()
                response.json.return_value=dict(choices=[dict(finish_reason='stop',
                    message=dict(content=json.dumps(dict(zh=parts))))])
                with patch.object(s.study.requests,'post',return_value=response) as post:
                    for _ in range(2):
                        sentence_card.locator('[data-mode=bilingual]').click()
                        assert sentence_card.locator('.scTranslation').inner_text()==''.join(parts)
                        assert not sentence_card.locator('.scMessage').count()
                        sentence_card.locator('[data-mode=bilingual]').click()
                    post.assert_called_once()
                    assert json.loads(post.call_args.kwargs['json']['messages'][1]['content'])['cues']==[selected]
                card_action('close')
                word=wds.filter(has_text='sophisticated').first
                word.click()
                word_card.locator('[data-a=sentence]').wait_for()
                shot('judge-word')
                p.keyboard.press('Escape')
                assert not popup.is_visible()
                word.dblclick()
                assert 'websites, desktop applications, and games.' in selection_text()
                assert l('#paperOutline').is_visible()
                shot('judge-sentence')
                for width,height in ((1170,730),(1570,1040),(820,780)):
                    p.set_viewport_size(dict(width=width,height=height))
                    word.scroll_into_view_if_needed()
                    if not popup.is_visible():word.dblclick()
                    p.wait_for_timeout(120)
                    r=popup.bounding_box()
                    assert 0<=r['x'] and r['x']+r['width']<=width+1 and 0<=r['y'] and r['y']+r['height']<=height+1
                    for box in l('.marked').all():
                        rect=box.bounding_box()
                        assert rect['y']+rect['height']<=r['y'] or r['y']+r['height']<=rect['y']
                p.mouse.click(14,15)
                popup.wait_for(state='hidden')
            assert not errors,errors
            print('OK')
        except Exception:
            print(errors,p.inner_text('body')[-680:])
            shot('error')
            raise
        finally:
            b.close()
            ws.close()
            s.study.requests.post=remote_post

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        run(Path(d))
