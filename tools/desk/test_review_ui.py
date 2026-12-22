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


def serve(backup, work, port):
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
    click(main,'menu')
    click(main,'books')
    expect(main.locator('#rvList button')).to_have_count(234)
    main.locator('#rvFilter').fill('六级大纲英语词汇')
    expect(main.locator('#rvList button')).to_have_count(1)
    expect(main.locator('#rvList button')).to_contain_text('六级大纲英语词汇')
    main.locator('#rvFilter').fill('拾贝生词本')
    expect(main.locator('#rvList button')).to_have_count(1)
    main.locator('#rvList button').click()
    expect(main.locator('#dialog')).not_to_be_visible()
    for p in [main,mini]:
        expect(p.locator('.rvInfo')).to_contain_text('拾贝生词本')
    expect(small).to_have_text(head.inner_text())
    old_word = head.inner_text()
    click(main,'menu')
    click(main,'browse')
    expect(main.locator('#rvList details').first).to_be_visible()
    main.locator('#rvFilter').fill(old_word)
    expect(main.locator('#rvList summary').first).to_contain_text(old_word)
    main.locator('#rvList summary').first.click()
    expect(main.locator('#rvList details[open]').first).to_be_visible()
    main.keyboard.press('Escape')
    expect(main.locator('#dialog')).not_to_be_visible()
    click(main,'menu')
    print('PASS book selection, synchronized switch and search')

    mini.bring_to_front()
    expect(mini.locator('[data-r=flip]')).to_have_count(0)
    assert mini.evaluate('document.documentElement.scrollHeight<=innerHeight')
    click(mini,'answer:known')
    expect(mini.locator('.rvMeaning')).to_be_visible()
    expect(mini.locator('.rvContext').first).to_be_visible()
    expect(mini.locator('.rvResult')).to_contain_text('认识')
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
    expect(mini.locator('.rvResult')).to_contain_text('认识')
    mini.keyboard.press('Enter')
    expect(small).not_to_have_text(old_word)
    mini.keyboard.press('Control+z')
    expect(small).to_have_text(old_word)
    mini.keyboard.press('Space')
    expect(mini.locator('.rvResult')).to_contain_text('再练一次')
    click(mini,'undo')
    expect(mini.locator('[data-r="answer:known"]')).to_be_visible()
    expect(small).to_have_text(old_word)
    assert counts(db)==before
    print('PASS one-step rating, original context, correction, keyboard, undo and synchronized restoration')

    main.bring_to_front()
    click(main,'menu')
    swap = main.locator('[data-setting=memory_mode]').element_handle()
    main.locator('[data-setting=memory_mode]').select_option('simple')
    swap.wait_for_element_state('hidden')
    expect(main.locator('[data-setting=memory_mode]')).to_have_value('simple')
    swap = main.locator('[data-setting=mode]').element_handle()
    main.locator('[data-setting=mode]').select_option('choice')
    swap.wait_for_element_state('hidden')
    click(main,'menu')
    for p in [main,mini]:
        expect(p.locator('.rvChoices .outline')).to_have_count(4)
        expect(p.locator('.rvMeaning')).to_have_count(0)
    assert counts(db)==before
    mini.bring_to_front()
    mini.keyboard.press('1')
    expect(mini.locator('.rvMeaning')).to_be_visible()
    expect(head).not_to_have_text(old_word)
    assert counts(db)[0]==before[0]+1
    mini.keyboard.press('Control+z')
    expect(head).to_have_text(old_word)
    expect(mini.locator('.rvChoices .outline')).to_have_count(4)
    assert counts(db)==before
    main.bring_to_front()
    click(main,'answer:1')
    expect(main.locator('.rvResult')).to_be_visible()
    expect(main.locator('.rvMeaning')).to_be_visible()
    expect(small).not_to_have_text(old_word)
    click(main,'undo')
    expect(main.locator('.rvChoices .outline')).to_have_count(4)
    expect(small).to_have_text(old_word)
    assert counts(db)==before
    print('PASS switching both modes, multiple choice, no answer leak and undo')

    click(main,'menu')
    click(main,'assessment')
    click(main,'start')
    qword = main.locator('#rvExam .rvWord')
    expect(qword).to_be_visible(timeout=30000)
    click(main,'exam:skip')
    expect(main.locator('#rvExam small')).to_contain_text('已答 1 题')
    saved_question = qword.inner_text()
    main.keyboard.press('Escape')
    expect(main.locator('#dialog')).not_to_be_visible()
    click(main,'assessment')
    expect(main.locator('#rvExam [data-r=start]')).to_have_text('继续测评')
    click(main,'start')
    expect(qword).to_have_text(saved_question)
    for i in range(1,80):
        with main.expect_response(lambda r:r.url==base+'/api/memory' and r.request.post_data_json.get('op')=='quiz') as pending:
            click(main,'exam:'+str(i%4))
        result = pending.value.json()
        if result['done']:
            assert 40<=result['answered']<=80
            break
        expect(main.locator('#rvExam small')).to_contain_text('已答 '+str(i+1)+' 题')
        if (i+1)%20==0:
            print('Assessment questions completed:',i+1)
    expect(main.locator('#rvExam h2')).to_contain_text('词')
    main.keyboard.press('Escape')
    expect(main.locator('#dialog')).not_to_be_visible()
    click(main,'assessment')
    expect(main.locator('#rvExam [data-r=start]')).to_have_text('开始测评')
    expect(main.locator('#rvExam')).to_contain_text('约 '+str(result['estimate'])+' 词')
    assert counts(db)==before
    print('PASS resume and finish assessment, history, no scheduling changes. Questions:',result['answered'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backup',type=Path)
    parser.add_argument('--port',type=int,default=18972)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        serve(args.backup,Path(temp),args.port)
