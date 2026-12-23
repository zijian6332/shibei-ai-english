"""Headless browser regression. Supply the pre-upgrade backup folder, not a live profile.

    python test_review_ui.py ../../backups/pre-v0.3-20261222-191558
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import tempfile
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from waitress import create_server


def serve(backup, work, port, run_checks=None):
    # Never import the app before all database and synchronization paths are isolated.
    profile = work/'userdata'
    profile.mkdir()
    for filename in ['linguaclip.json','progress.json']:
        shutil.copyfile(backup/'userdata'/filename,profile/filename)
    shutil.copyfile(backup/'desk.sqlite',work/'desk.sqlite')
    shutil.copyfile(profile/'linguaclip.json',work/'personal-words.json')
    session = secrets.token_hex(24)
    os.environ.update(STUDY_DESK_PORT=str(port), SHIBEI_DESKTOP_SESSION=session, SHIBEI_NO_REFRESH='1',
                      SHIBEI_LIBRARY_DB=str(work/'desk.sqlite'), SHIBEI_LEARNING_DB=str(work/'learning.sqlite'),
                      SHIBEI_VOCAB_USERDATA=str(profile), SHIBEI_PERSONAL_BOOK=str(work/'personal-words.json'),
                      SHIBEI_WORD_ARCHIVE=str(work/'archive.json'))
    import memory
    import server
    for path in [memory.DB,memory.BOOK,memory.SOURCE,server.lib.DB,server.clip_sync.BOOK,server.clip_sync.ARCHIVE]:
        if not path.resolve().is_relative_to(work.resolve()):
            raise RuntimeError('Expected a private test profile')
    memory.init(profile)
    server.listening.setup()
    ws = create_server(server.app,host='127.0.0.1',port=port,threads=6)
    thread = threading.Thread(target=ws.run,daemon=True)
    thread.start()
    try:
        with patch('requests.sessions.Session.request',side_effect=AssertionError('No remote requests')),sync_playwright() as w:
            browser = w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
            ctx = browser.new_context(extra_http_headers={'X-Shibei-Session':session})
            ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(server.BASE+'/') else route.abort())
            failures = []
            ctx.on('page',lambda page:page.on('pageerror',lambda err:failures.append(str(err))))
            ctx.on('response',lambda r:failures.append(f'{r.status} {r.url}') if r.status>=400 else None)
            try:
                if run_checks:
                    run_checks(ctx,server.BASE,work)
                else:
                    with patch.multiple(memory,DB=work/'context.sqlite',SOURCE=work/'empty',BOOK=work/'context.json'):
                        exercise_context(ctx,server.BASE,memory)
                    exercise(ctx,server.BASE,work)
                assert not failures,failures
            finally:
                if failures:
                    print('Browser errors',failures[:6])
                browser.close()
    finally:
        ws.close()
        thread.join(3)


def click(page,action):
    page.locator('[data-r="'+action+'"]').first.click()


def counts(path):
    with closing(sqlite3.connect(path)) as c:
        p = json.loads(c.execute('SELECT progress FROM vocab_progress').fetchone()[0])
        effective = c.execute("SELECT count(*) FROM vocab_log WHERE json_extract(event,'$.effective')=1").fetchone()[0]
        return effective,p['states']


def exercise_context(ctx,base,memory):
    entry = dict(word='novel',meaning='adj.新颖的；n.小说',ipa='ˈnɒvəl',senses=[
        dict(meaning='新颖的',pos='adj.',contexts=[dict(text='We tested a novel architecture.',media_id='paper')]),
        dict(meaning='小说',pos='n.',contexts=[dict(text='The novel idea became a novel.',media_id='film',occurrence=2)])])
    memory.BOOK.write_text(json.dumps(dict(schema=1,words=[entry])),encoding='utf-8')
    memory.init()
    before = counts(memory.DB)
    page = ctx.new_page()
    page.set_viewport_size({'width':356,'height':196})
    page.set_default_timeout(8500)
    page.goto(base+'/#mini')
    expect(page.locator('.rvWord')).to_have_text('novel')
    expect(page.locator('.rvMiniStatus')).to_have_text('新词')
    expect(page.locator('.rvCue, .rvContext')).to_have_count(0)
    # The front is slightly higher than the center of the usable face.
    assert page.locator('.miniFace').evaluate("""face => {
        const bounds = face.getBoundingClientRect()
        const head = face.querySelector('.rvWord').getBoundingClientRect()
        const ipa = face.querySelector('.rvIPA').getBoundingClientRect()
        return (head.top+ipa.bottom)/2 < (bounds.top+bounds.bottom)/2
    }""")
    expect(page.locator('.rvQuestion')).not_to_contain_text('新颖的')
    expect(page.locator('.rvQuestion')).not_to_contain_text('小说')
    expect(page.locator('[data-r="answer:known"]')).to_be_in_viewport()
    word_position = page.locator('.rvWord').bounding_box()
    ipa_position = page.locator('.rvIPA').bounding_box()
    assert abs(word_position['y']-40)<.1 and abs(ipa_position['y']-70)<.1
    assert page.locator('.rvControls').bounding_box()['y']==150
    page.keyboard.press('Enter')
    expect(page.locator('.rvMeaning')).to_contain_text('新颖的')
    expect(page.locator('.rvMeaning')).to_contain_text('小说')
    expect(page.locator('.rvMiniStatus')).to_contain_text('新词 · ')
    expect(page.locator('.rvMiniStatus')).to_contain_text('后')
    expect(page.locator('.rvCue, .rvContext, .rvOther')).to_have_count(0)
    assert page.locator('.rvWord').bounding_box()==word_position
    assert page.locator('.rvIPA').bounding_box()==ipa_position
    expect(page.locator('.rvControls [data-r=next]')).to_have_text('下一个 [enter]')
    page.keyboard.press('Alt+j')
    expect(page.locator('.ptShelf')).to_be_visible()
    page.keyboard.press('Escape')
    expect(page.locator('.ptShelf')).not_to_be_visible()
    expect(page.locator('.rvMeaning')).to_contain_text('新颖的')
    page.keyboard.press('Control+z')
    expect(page.locator('.rvWord')).to_have_text('novel')
    expect(page.locator('.rvMeaning, .rvCue, .rvContext')).to_have_count(0)
    expect(page.locator('.rvMiniStatus')).to_have_text('新词')
    assert counts(memory.DB)==before
    print('PASS word-only front, all meanings on back, upward alignment, shelf, keyboard undo')
    page.close()

    page = ctx.new_page()
    page.set_default_timeout(8500)
    page.goto(base)
    expect(page.locator('#reviewEntry')).to_be_visible()
    page.evaluate("""async()=>{modal('阅读文章',sourcePracticeButton('film','本集'))
        await refreshSourcePractice()}""")
    page.get_by_role('button',name='只练本集 1 个词').click()
    box=page.locator('.rvPractice')
    expect(box.locator('.rvCue')).to_have_text('The novel idea became a novel.')
    expect(box.locator('.rvCue mark')).to_have_count(1)
    assert box.locator('mark').evaluate('e=>e.nextSibling.textContent')=='.'
    expect(box).not_to_contain_text('小说')
    click(page,'show')
    expect(box.locator('.rvMeaning')).to_contain_text('小说')
    expect(box).not_to_contain_text('新颖的')
    click(page,'miss')
    click(page,'repeat')
    click(page,'show')
    click(page,'known')
    expect(box).to_contain_text('本轮完成')
    page.keyboard.press('Escape')
    expect(box).not_to_be_visible()
    expect(page.locator('#dialog')).to_be_visible()
    assert counts(memory.DB)==before
    print('PASS nested source practice, second occurrence, retry, return to article, no rescheduling')
    page.close()


def exercise(ctx,base,work):
    db = work/'learning.sqlite'
    before = counts(db)
    main = ctx.new_page()
    main.set_default_timeout(9000)
    main.set_viewport_size({'width':356,'height':196})
    main.goto(base+'/#review')
    expect(main.locator('.rv-mini .rvWord')).to_be_visible()
    mini = ctx.new_page()
    mini.set_viewport_size({'width':356,'height':196})
    mini.set_default_timeout(9000)
    mini.goto(base+'/#mini')
    head = main.locator('.rvQuestion .rvWord')
    small = mini.locator('.rvQuestion .rvWord')
    expect(small).to_have_text(head.inner_text())
    print('PASS two windows share the same initial review')

    main.bring_to_front()
    for page in [main,mini]:
        expect(page.locator('.miniBar button')).to_have_count(1)
        expect(page.locator('.miniBar [data-r=close]')).to_be_visible()
        expect(page.locator('.rvMiniStatus')).to_be_visible()
        expect(page.locator('[data-r=menu],[data-r=books],[data-setting],[data-r=assessment]')).to_have_count(0)
    old_word = head.inner_text()
    with closing(sqlite3.connect(db)) as c:
        p,words=map(json.loads,c.execute('SELECT progress,words FROM vocab_progress').fetchone())
        other={k:v for k,v in p['study_records'].items() if k!='personal-linguaclip'}
        assert 'linguaclip:'+old_word.casefold() in words
    library = ctx.new_page()
    library.goto(base)
    library.locator('.nav[data-id=saved]').click()
    expect(library.locator('.savedWord')).to_have_count(len(words))
    library.locator('#search').fill(old_word)
    expect(library.locator('.savedWordHead').first).to_contain_text(old_word)
    expect(library.locator('.savedWord .rvContext').first).to_be_visible()
    expect(library.locator('.savedShelf [data-act=reviewSettings], .savedWord .isDue')).to_have_count(0)
    library.locator('#sidebar [data-act=settings]').click()
    library.locator('#dialog [data-act=reviewSettings]').click()
    expect(library.locator('.rvSettings input:checked')).to_have_count(3)
    expect(library.locator('.rvSettings')).not_to_contain_text('选择题')
    expect(library.locator('.rvSettings [value=fsrs]')).to_be_checked()
    expect(library.locator('.rvSettings [value=mixed]')).to_be_checked()
    library.locator('.rvSettings label').filter(has_text='简单等级').click()
    library.locator('.rvSettings label').filter(has_text='新词优先').click()
    library.locator('#dialog button[type=submit]').click()
    expect(library.locator('#dialog')).not_to_be_visible()
    library.reload()
    library.locator('#sidebar [data-act=settings]').click()
    expect(library.locator('#dialog')).not_to_contain_text('来源与专栏')
    expect(library.locator('#dialog [data-act=feeds]')).to_be_visible()
    library.locator('#dialog [data-act=reviewSettings]').click()
    expect(library.locator('.rvSettings [value=simple]')).to_be_checked()
    expect(library.locator('.rvSettings [value=new_first]')).to_be_checked()
    library.close()
    assert counts(db)==before
    print('PASS word-only card, main library, search and persistent personal preferences')

    mini.bring_to_front()
    expect(mini.locator('[data-r=flip]')).to_have_count(0)
    assert mini.evaluate('document.documentElement.scrollHeight<=innerHeight')
    click(mini,'answer:known')
    expect(mini.locator('.rvMeaning')).to_be_visible()
    expect(mini.locator('.rvContext, .rvCue')).to_have_count(0)
    expect(mini.locator('[data-r=correct]')).to_be_visible()
    expect(head).not_to_have_text(old_word)
    assert counts(db)[0]==before[0]+1
    click(mini,'correct')
    expect(small).not_to_have_text(old_word)
    expect(small).to_have_text(head.inner_text())
    assert counts(db)[0]==before[0]+1
    mini.keyboard.press('Control+z')
    expect(mini.locator('[data-r="answer:known"]')).to_be_visible()
    expect(head).to_have_text(old_word)
    expect(small).to_have_text(old_word)
    assert counts(db)==before
    mini.keyboard.press('Enter')
    expect(mini.locator('[data-r=correct]')).to_be_visible()
    mini.keyboard.press('Enter')
    expect(small).not_to_have_text(old_word)
    mini.keyboard.press('Control+z')
    expect(small).to_have_text(old_word)
    mini.keyboard.press('Space')
    expect(mini.locator('.rvMeaning')).to_be_visible()
    expect(mini.locator('.rvControls button')).to_have_count(1)
    expect(mini.locator('.rvControls button[data-r=next]')).to_have_text('下一个 [空格/enter]')
    mini.keyboard.press('Space')
    expect(small).not_to_have_text(old_word)
    mini.keyboard.press('Control+z')
    expect(mini.locator('[data-r="answer:known"]')).to_be_visible()
    expect(small).to_have_text(old_word)
    assert counts(db)==before
    print('PASS one-step rating, definitions, correction, keyboard, undo and synchronized restoration')

    with closing(sqlite3.connect(db)) as c:
        after=json.loads(c.execute('SELECT progress FROM vocab_progress').fetchone()[0])
        assert after['book']==p['book']
        for name,record in other.items():
            assert after['study_records'][name]==record
    print('PASS imported textbook preferences and queues preserved')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup',type=Path)
    parser.add_argument('--port',type=int,default=18972)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        serve(args.backup,Path(temp),args.port)
