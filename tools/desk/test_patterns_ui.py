"""Offline end-to-end test on a disposable copy of the Code.org, GPT-Live and PDF samples."""
import argparse
import runpy
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from playwright.sync_api import expect

import test_review_ui as harness

VIDEO = '9a7cf64d78ef2b9c49c0221a'
ARTICLE = '59a3bc9939b05d6be576fd5b'


def check(page, mini, db, shots=None):
    loc = page.locator
    pt = lambda action: loc('.ptShelf [data-pt="' + action + '"]')
    action = lambda name: loc('.scSentence [data-card-action="' + name + '"]')
    page.set_default_timeout(14000)
    expect(loc('.hero')).to_be_visible(timeout=25000)
    def count(name='writing_patterns'):
        with closing(sqlite3.connect(db)) as c:
            return c.execute('SELECT count(*) FROM '+name).fetchone()[0]
    def shot(name,node):
        if shots:
            shots.mkdir(exist_ok=True,parents=True)
            node.screenshot(path=shots/(name+'.png'))
    def save_pattern():
        action('pattern').click()
        expect(action('pattern')).to_contain_text('已收藏')
    def item(key,search):
        loc('.nav[data-id=all]').click()
        loc('#search').fill(search)
        loc('article[data-id="'+key+'"]').click()
    def add_word():
        save = loc('.wordCard [data-a=save]')
        save.wait_for()
        if save.is_enabled():
            save.click()
        expect(save).to_have_class(re.compile('saved'))
        expect(save).to_have_text('已加入生词本')
        expect(save).to_be_disabled()
        expect(save.locator('svg[data-lucide=check]')).to_be_visible()
        loc('.wordCard [data-a=close]').click()
    def practice(section):
        loc('.sourcePractice:visible').first.click()
        expect(loc('.rvPractice .rvCue mark')).to_be_visible()
        expect(loc('.rvPractice .rvMeaning')).to_have_count(0)
        shot(section+'加练',loc('.rvPractice'))
        loc('.rvPractice [data-r=show]').click()
        expect(loc('.rvPractice .rvMeaning')).to_be_visible()
        loc('.rvPractice [data-r=dismiss]').click()
    expect(loc('#sidebar [data-act=patterns]')).to_have_count(0)
    loc('#sidebar [data-id=saved]').click()
    tab = loc('.savedTabs [data-r=patterns]')
    expect(tab.locator('span')).to_have_text('0')
    tab.click()
    expect(tab).to_have_attribute('aria-pressed','true')
    expect(loc('dialog.ptShelf')).to_have_count(0)
    expect(loc('.ptEmpty')).to_contain_text('先收一句')
    assert count()==0
    loc('.savedTabs [data-r=words]').click()
    expect(loc('.savedWord').first).to_be_visible()
    before=harness.counts(db)
    item(VIDEO,'How Neural Networks Work')
    loc('#c3 .term').filter(has_text=re.compile('^tools$',re.I)).first.click()
    save=loc('.wordCard [data-a=save]')
    expect(save).to_have_text('加入生词本')
    expect(save.locator('svg[data-lucide=plus]')).to_be_visible()
    shot('视频查词',loc('.wordCard'))
    add_word()
    expect(loc('#c3 .term').filter(has_text=re.compile('^tools$',re.I)).first).to_have_class(re.compile('sbCollected'))
    practice('视频')
    loc('#c3 [data-act=grammar]').click()
    loc('.scUnit').filter(has_text='that people').click()
    expect(loc('.scSyntax .aim').first).to_have_text('tools')
    expect(action('collect')).to_have_text('加入句子本')
    expect(action('collect').locator('svg[data-lucide=plus]')).to_be_visible()
    shot('加入句子本前',loc('.scSentence'))
    action('collect').click()
    expect(action('collect')).to_have_text('已加入句子本')
    expect(action('collect')).to_be_disabled()
    expect(action('collect').locator('svg[data-lucide=check]')).to_be_visible()
    assert count()==0 and count('sentence_cards')==1
    save_pattern()
    assert count()==1
    shot('视频句子工具',loc('.scSentence'))
    action('pattern').click()
    expect(loc('.ptQuote')).to_contain_text('tools')
    expect(loc('.ptForm small')).to_contain_text('00:')
    pt('close').click()
    print('PASS video/word/unscheduled practice, grammar arrow intact, saved grammar alone produced zero suggestions')
    item(ARTICLE,'GPT-Live')
    frag=loc('#localStory .readLine[data-i="1"]').first
    frag.focus()
    page.keyboard.press('Enter')
    save_pattern()
    assert count()==2
    page.keyboard.press('Escape')
    expect(loc('#dialog')).to_be_visible()
    loc('#localStory .readWord').filter(has_text=re.compile('^natural$',re.I)).first.click()
    add_word()
    expect(loc('#localStory .readWord.sbCollected').filter(has_text=re.compile('^natural$',re.I)).first).to_be_visible()
    practice('文章')
    expect(loc('#dialog')).to_be_visible()
    page.keyboard.press('Escape')
    expect(loc('#dialog')).not_to_be_visible()
    loc('.nav[data-id=papers]').click()
    loc('.paperRow button[data-open]').filter(has_text='Interaction-as-a-Judge').first.click()
    expect(loc('.paperToolbar .sourcePractice,.paperToolbar [data-act=patterns],.paperToolbar [data-tool=ocr]')).to_have_count(0)
    expect(loc('.paperToolbar [data-tool=quiz]')).to_be_visible()
    page_no=loc('.pages input')
    expect(loc('.pdfPage')).to_have_count(33)
    expected=('On ArenaWebdevPreferences, adding interaction traces on top of code significantly improves '
              'overall in-context LLM judge accuracy by up to 3.5 percentage points (65.6% to 69.1%) '
              'and by 1.5 percentage points (67.6% to 69.1%) when compared to adding only static visual information.')
    def sheet(n):
        return loc(f'.pdfPage[data-page="{n}"]')
    def jump(n):
        page_no.fill(str(n))
        page_no.press('Enter')
        expect(sheet(n).locator('[data-w]').first).to_be_attached()
    def grammar_req(req):
        return req.url.endswith('/api/paper') and req.post_data_json.get('op')=='grammar'
    def whole_at(word):
        with page.expect_request(grammar_req) as req:
            word.dblclick()
        data=req.value.post_data_json
        assert data['cache_only']
        return data
    jump(2)
    tail=sheet(2).locator('[data-w]').filter(has_text=re.compile('^interaction$')).last
    head=sheet(3).locator('[data-w]').filter(has_text=re.compile('^traces$')).first
    data=whole_at(tail)
    assert data['selection']==expected,(data['selection'],expected)
    assert data['page']==2
    expect(sheet(2).locator('.marked').first).to_have_text('On')
    expect(sheet(3).locator('.marked').last).to_have_text('information.')
    expect(sheet(2).locator('.marked').first).to_be_in_viewport()
    expect(sheet(3).locator('.marked').last).to_be_in_viewport()
    sheet(3).locator('img').evaluate('img=>img.decode()')
    expect(loc('#pdfSelection .scSentence')).to_be_visible()
    shot('page-2-to-3',loc('#paperReader'))
    page.keyboard.press('Escape')
    jump(10)
    jump(3)
    data=whole_at(head)
    assert data['selection']==expected and data['page']==2,data
    page.keyboard.press('Escape')
    with page.expect_request('**/api/lookup') as lookup:
        head.click()
    assert lookup.value.post_data_json['text']==expected and lookup.value.post_data_json['page']==3
    # Exercise the real button without sending a paper to a remote model.
    def local_only(route):
        if grammar_req(route.request):
            route.fulfill(json={'result':None})
        else:
            route.fallback()
    page.route('**/api/paper',local_only)
    try:
        with page.expect_request(grammar_req) as req:
            loc('#pdfSelection [data-a=sentence]').click()
        assert req.value.post_data_json['selection']==expected
        action('back').click()
        expect(loc('#pdfSelection .wordCard h2')).to_have_text('traces')
    finally:
        page.unroute('**/api/paper',local_only)
    page.keyboard.press('Escape')
    with page.expect_request('**/api/lookup') as lookup:
        sheet(3).locator('[data-w]').filter(has_text=re.compile('^adding$')).first.click()
    assert lookup.value.post_data_json['occurrence']==2 and lookup.value.post_data_json['text']==expected
    page.keyboard.press('Escape')
    data=whole_at(sheet(3).locator('[data-w]').filter(has_text='Fine-tuning').first)
    assert data['selection'].startswith('Fine-tuning') and data['page']==3
    page.keyboard.press('Escape')
    print('PASS automatic 2/3 sentence from either page, word context, grammar input and following sentence')
    for n,token,first,expected_text in [
        (2,'assess',1,'Correctness and preference are often difficult to assess from code alone.'),
        (8,'training',7,'We find that training a reward model on the interaction traces alone '
            '(without code) provides comparable performance to a code reward model.'),
        (9,'(71.1%)',8,'This is primarily because Interaction-as-a-Judge is significantly better at '
            'verifying broken requirements (71.1%) compared to a code only Agent-as-a-Judge (63.0%).')]:
        jump(n)
        word=sheet(n).locator('[data-w]').filter(has_text=re.compile('^'+re.escape(token)+'$')).first
        with page.expect_request(lambda r:r.url.endswith('/api/patterns') and r.post_data_json['op']=='status') as status:
            data=whole_at(word)
        assert data['page']==first and data['selection']==expected_text,(n,data)
        src=status.value.post_data_json
        assert src['locator']['endPage']==n
        page.keyboard.press('Escape')
        page.evaluate('origin=>locateSource(origin)',src)
        expect(sheet(n).locator('.marked').first).to_have_text(token)
        assert not sheet(n).locator('.marked').filter(has_text='Figure').count()
    jump(12)
    tion=sheet(12).locator('[data-w]').first
    with page.expect_request('**/api/lookup') as lookup:
        tion.click()
    assert lookup.value.post_data_json['word']=='execution',lookup.value.post_data_json
    expect(loc('#pdfSelection .wordCard h2')).to_have_text('execution')
    page.keyboard.press('Escape')
    data=whole_at(tion)
    assert data['page']==11 and data['selection'].endswith('planning and execution.'),data
    page.keyboard.press('Escape')
    print('PASS footnote, charts and caption exclusion, exact return to source, word split at page break')
    jump(6)
    card=loc('#pdfSelection .formulaCard')
    tex=card.locator('textarea')
    equation=sheet(6).locator('[data-formula=display]')
    equation.first.evaluate("el=>el.scrollIntoView({block:'center'})")
    page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
       configurable:true, value:{writeText: async text => {window.mathCopied=text}}
    }) && true""")
    sent=[]
    def explain(route):
        data=route.request.post_data_json
        if data.get('op')=='ask':
            sent.append(data)
            route.fulfill(json=dict(answer='测试回复',question=data['question'],
                selection=data['selection'],evidence=[dict(page=7,quote='where x is the user prompt')]))
        else:
            route.fallback()
    page.route('**/api/paper',explain)
    try:
        equation.nth(5).click()
        card.locator('img').evaluate('img=>img.decode()')
        assert card.locator('img').evaluate('img=>img.naturalWidth')>1500
        expect(sheet(6).locator('.marked')).to_have_count(equation.count())
        expect(card.locator('.formulaDefinition')).to_contain_text('第 7 页')
        expect(card.locator('sub')).to_have_count(4)
        expect(card.locator('.formulaDefinition')).to_contain_text('are the traces.')
        sheet(7).locator('img').evaluate('img=>img.decode()')
        shot('formula',loc('#paperReader'))
        shot('formula-card',loc('#pdfSelection'))
        card.locator('summary').click()
        transcription=tex.input_value()
        assert transcription.startswith(r'\mathcal{L}_{BT}(\theta) = -\mathbb{E}_{(x,y_{w},y_{l},\tau_{w},\tau_{l})\sim\mathcal{D}}')
        assert transcription.count(r'r_{\theta}')==2
        loc('.copyMath').click()
        expect(loc('.copyMath')).to_have_text('已复制')
        assert page.evaluate('window.mathCopied')==transcription
        assert not sent
        shot('formula-tex',loc('#pdfSelection'))
        loc('.quoteAsk [type=submit]').click()
        expect(loc('.quoteAsk .reply')).to_contain_text('测试回复')
        assert sent[0]['formula'] and sent[0]['page']==6 and sent[0]['selection']==transcription
        assert 'r_θ' in sent[0]['context']
        loc('.quoteAsk [data-cite]').click()
        expect(sheet(7).locator('.marked').first).to_have_text('where')
        jump(6)
        inline=sheet(6).locator('[data-formula=inline]').filter(has_text='r_θ').last
        inline.click()
        card.locator('img').evaluate('img=>img.decode()')
        assert tex.input_value()==r'r_{\theta}'
        expect(card.locator('.formulaDefinition')).to_be_hidden()
        shot('formula-inline',loc('#pdfSelection'))
        page.keyboard.press('Escape')
        word=sheet(6).locator('[data-w]').filter(has_text=re.compile('^scalar$')).first
        with page.expect_request('**/api/lookup') as lookup:
            word.click()
        assert 'r_θ' in lookup.value.post_data_json['text']
        expect(loc('#pdfSelection .wordCard h2')).to_have_text('scalar')
        page.keyboard.press('Escape')
        assert 'r_θ' in whole_at(word)['selection']
        expect(loc('#pdfSelection .scBody sub').first).to_have_text('θ')
        page.keyboard.press('Escape')
        jump(7)
        data=whole_at(sheet(7).locator('[data-w]').filter(has_text=re.compile('^prompt,$')).first)
        assert data['page']==7 and data['selection'].startswith('where x is') and data['selection'].endswith('are the traces.')
        expect(loc('#pdfSelection .scBody sub')).to_have_count(4)
        shot('formula-sentence',loc('#pdfSelection'))
        page.keyboard.press('Escape')
    finally:
        page.unroute('**/api/paper',explain)
    print('PASS PDF formula crop, nested scripts, clipboard, adjacent definitions, question, source, inline and normal text')
    page_no.fill('5')
    page_no.press('Enter')
    viewport=loc('.pdfViewport')
    fifth=loc('.pdfPage[data-page="5"]')
    sixth=loc('.pdfPage[data-page="6"]')
    expect(fifth.locator('[data-w]').first).to_be_attached()
    viewport.hover()
    height=fifth.bounding_box()['height']
    view_h=viewport.bounding_box()['height']
    page.mouse.wheel(0,round(height-view_h*.5))
    expect(sixth.locator('[data-w]').first).to_be_attached()
    expect(fifth).to_be_in_viewport()
    expect(sixth).to_be_in_viewport()
    expect(page_no).to_have_value('5')
    sixth.locator('img').evaluate('img=>img.decode()')
    shot('continuous',loc('#paperReader'))
    assert loc('.pdfPage img').count()<=4
    # The last sentence on page 5 resumes after the printed page number.
    a=fifth.locator('[data-w]').filter(has_text=re.compile('^For$')).last
    b=sixth.locator('[data-w]').filter(has_text=re.compile(r'^verify\.$')).first
    expected=('For preferences this might be a broad instruction to investigate the application '
              'to determine quality while for correctness the goal could be a specific requirement it must verify.')
    assert whole_at(a)['selection']==expected
    page.keyboard.press('Escape')
    for start,end in [(a,b),(b,a)]:
        r,z=start.bounding_box(),end.bounding_box()
        page.mouse.move(r['x']+3,r['y']+5)
        page.mouse.down()
        page.mouse.move(z['x']+4,z['y']+5,steps=12)
        with page.expect_request(lambda req:req.url.endswith('/api/patterns') and req.post_data_json['op']=='status') as req:
            page.mouse.up()
        src=req.value.post_data_json
        assert src['page']==5 and src['locator']['endPage']==6 and src['text']==expected,src
        expect(loc('#pdfSelection [data-mode=grammar]')).to_be_visible()
        expect(fifth.locator('.marked').last).to_have_text('quality')
        expect(sixth.locator('.marked').first).to_have_text('while')
        shot('span',loc('#paperReader'))
        page.keyboard.press('Escape')
    print('PASS real 33-page PDF, scroll, forward and reverse two-page selection without footer')
    page.mouse.wheel(0,round(view_h*.48))
    expect(page_no).to_have_value('6')
    loc('.paperToolbar [data-tool=plus]').click()
    expect(page_no).to_have_value('6')
    loc('.paperToolbar [data-tool=fit]').click()
    loc('.paperToolbar [data-tool=back]').click()
    loc('.paperRow button[data-open]').filter(has_text='Interaction-as-a-Judge').first.click()
    expect(page_no).to_have_value('6')
    page.evaluate('origin=>locateSource(origin)',src)
    expect(fifth.locator('.marked').last).to_have_text('quality')
    expect(sixth.locator('.marked').first).to_have_text('while')
    loc('#paperOutline [data-part]').filter(has_text='Abstract').first.click()
    expect(page_no).to_have_value('1')
    keyword=loc('.pdfPage[data-page="1"] .pdfWords span').filter(has_text=re.compile(r'^demonstrate\b',re.I)).first
    keyword.click()
    add_word()
    expect(keyword).to_have_class(re.compile('sbCollected'))
    expect(loc('.paperToolbar .sourcePractice')).to_have_count(0)
    keyword.dblclick()
    save_pattern()
    assert count()==3 and count('sentence_cards')==1
    action('close').click()
    page.keyboard.press('Alt+j')
    q=loc('.ptSearch input')
    q.fill('我想表达我们的方法在两个方面都有提升')
    expect(loc('.ptEntry')).to_have_count(1)
    expect(loc('.ptEnglish')).to_contain_text('both')
    expect(loc('.ptEnglish mark')).to_have_count(3)
    # Exercise the copy button without overwriting the user's clipboard.
    page.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {
        configurable:true, value:{writeText: async text => {window.copiedPattern=text}}
    }) && true""")
    pt('copy').click()
    expect(loc('.ptMsg')).to_contain_text('已复制')
    assert page.evaluate('window.copiedPattern')==loc('.ptEnglish').text_content()
    pt('original').click()
    expect(loc('.ptSource')).to_contain_text('第 1 页')
    shot('从收藏找句型',loc('.ptShelf'))
    pt('locate').click()
    expect(loc('.pdfWords .marked').first).to_be_visible()
    assert 'demonstrate' in ' '.join(loc('.pdfWords .marked').all_text_contents())
    assert before==harness.counts(db)
    print('PASS article and PDF, optional practice, no scheduling changes, Chinese search and original page highlight')
    page.keyboard.press('Alt+j')
    expect(loc('.ptEntry')).to_have_count(3)
    pt('new').click()
    manual='To this end, we collect two complementary datasets: news and reviews.'
    loc('.ptForm [name=text]').fill(manual)
    pt('suggest').click()
    expect(loc('.ptForm [name=pattern]')).to_have_value(re.compile(r'.*\[数据集 A\]'))
    loc('.ptForm [type=submit]').click()
    expect(loc('.ptEntry')).to_have_count(4)
    q.fill('介绍数据集')
    expect(loc('.ptEntry')).to_have_count(1)
    pt('edit').click()
    loc('.ptForm [name=intent]').fill('介绍数据集 · 公开评论')
    loc('.ptForm [type=submit]').click()
    expect(loc('.ptEntry').first).to_contain_text('公开评论')
    q.fill('介绍数据集')
    expect(loc('.ptEntry')).to_have_count(1)
    m=mini.locator
    mini.set_default_timeout(14000)
    mini.keyboard.press('Alt+j')
    mq=m('.ptSearch input')
    mq.fill('介绍数据集')
    expect(m('.ptEntry')).to_have_count(1)
    assert m('.ptShelf').evaluate('b=>b.scrollWidth<=b.clientWidth+1')
    shot('小窗找句型',m('.ptShelf'))
    pt('remove').click()
    pt('remove').click()
    for p in (mini,page):
        expect(p.locator('.ptEmpty')).to_contain_text('没有匹配')
    assert count()==3
    pt('close').click()
    mini.locator('.ptShelf [data-pt=close]').click()
    page.reload()
    expect(loc('.hero')).to_be_visible()
    page.keyboard.press('Alt+j')
    expect(loc('.nav[data-id=saved]')).to_have_attribute('aria-current','page')
    expect(tab).to_have_attribute('aria-pressed','true')
    expect(tab.locator('span')).to_have_text('3')
    expect(loc('.savedTabs [data-r=sentences] span')).to_have_text('1')
    expect(loc('.ptInline .ptEntry')).to_have_count(3)
    q=loc('#search')
    expect(q).to_be_focused()
    shot('collection',loc('.savedShelf'))
    q.fill('介绍数据集')
    expect(loc('.ptEmpty')).to_contain_text('没有匹配')
    q.fill('nonexistentquasar')
    expect(loc('.ptEmpty')).to_contain_text('没有匹配')
    pt('clear').click()
    expect(loc('.ptEntry')).to_have_count(3)
    loc('[data-r=newPattern]').click()
    loc('.ptForm [name=text]').fill(manual)
    loc('.ptForm [type=submit]').click()
    expect(tab.locator('span')).to_have_text('4')
    q.fill('介绍数据集')
    expect(loc('.ptEntry')).to_have_count(1)
    pt('edit').click()
    loc('.ptForm [name=intent]').fill('介绍数据集 · 写作示例')
    loc('.ptForm [type=submit]').click()
    expect(loc('.ptEntry').first).to_contain_text('写作示例')
    pt('remove').click()
    pt('remove').click()
    expect(tab.locator('span')).to_have_text('3')
    expect(loc('.ptEmpty')).to_contain_text('没有匹配')
    loc('.savedTabs [data-r=sentences]').click()
    expect(q).to_have_value('')
    expect(loc('.savedSentence')).to_have_count(1)
    tab.click()
    expect(loc('.ptInline .ptEntry')).to_have_count(3)
    q.fill('demonstrate')
    expect(loc('.ptEntry')).to_have_count(1)
    pt('original').click()
    pt('locate').click()
    expect(loc('.pdfWords .marked').first).to_be_visible()
    assert before==harness.counts(db)
    print('PASS shared collection and search, Alt+J, cross-window updates, reload, edit, remove, return to PDF')


def run(ctx,base,work,shots):
    page=ctx.new_page()
    page.set_viewport_size(dict(width=1380,height=915))
    mini=ctx.new_page()
    mini.set_viewport_size(dict(width=356,height=196))
    mini.goto(base+'/#mini')
    page.goto(base)
    check(page,mini,work/'learning.sqlite',shots)


def desktop(ctx,shots,pid,db):
    errors=[]
    ctx.on('weberror',lambda e:errors.append(str(e.error)))
    page=ctx.pages[0] if ctx.pages else ctx.wait_for_event('page')
    page.locator('.hero').wait_for()
    with ctx.expect_page() as opened:
        page.locator('#reviewEntry').click()
    mini=opened.value
    mini.locator('.miniBar').wait_for()
    check(page,mini,db,shots)
    assert not errors,errors


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('backup',type=Path)
    parser.add_argument('--screenshots',type=Path)
    parser.add_argument('--port',default=18876,type=int)
    parser.add_argument('--desktop',action='store_true',help='Exercise the installed WebView2 binary on an isolated port')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        if args.desktop:
            host=runpy.run_path(str(Path(__file__).resolve().parents[1]/'desktop'/'verify-learning.py'))
            host['run'](Path(tmp),args.backup.resolve(),args.screenshots,desktop)
        else:
            harness.serve(args.backup,Path(tmp),args.port,lambda c,b,w:run(c,b,w,args.screenshots))
