"""Edge integration with real cached articles, local model fixtures and a disposable catalogue."""
import os,sqlite3,tempfile,threading,json,shutil,datetime as dt
from pathlib import Path
from unittest.mock import patch,Mock
from playwright.sync_api import sync_playwright
from waitress import create_server
os.environ['STUDY_DESK_PORT']='18771'
import server as s
import news_editor
f=s.featured
lib=s.lib

def answer(url,json,**kwargs):
    """Simulate only the external provider, exercising real validation and SQLite caching."""
    import json as codec
    assert json['thinking']=={'type':'disabled'}
    data=codec.loads(json['messages'][1]['content'])
    if 'selected' in data:
        assert data['selected']=='safeguards' and data['occurrence']==1
        assert data['before'].endswith('their ') and data['after'].startswith(' on AI research')
        result=codec.dumps(dict(meaning='防护措施',pos='n.',ipa='ˈseɪfɡɑːrd',why='这里指研究中的保护措施。'))
    elif data.get('sentence')=='study new models':
        result=codec.dumps(dict(units=[
            dict(t='study',role='谓语',tip='说明科学家在做什么。'),
            dict(t='new',role='定语',tip='修饰 models。',to='models'),
            dict(t='models',role='宾语',tip='说明研究对象。')],meaning='研究新模型'))
    elif data.get('sentence','').startswith('Yesterday,'):
        result=codec.dumps(dict(units=[
            dict(t='Yesterday,',role='时间状语',tip='说明何时发布。',to='posted'),
            dict(t='Anthropic Co-Founder and Responsible Scaling Officer Sam McCandlish',role='主语',tip='说明谁发文。'),
            dict(t='posted',role='谓语',tip='说明主语做了什么。'),
            dict(t='an update,',role='宾语',tip='说明发布了什么。'),
            dict(t='expanding on their safeguards on AI research.',role='伴随状语',
                 tip='补充说明发文时做了什么。',to='posted')],
            meaning='昨天，联合创始人发文介绍研究保护措施。'))
    elif 'sentence' in data:
        # The headline varies with the local article metadata.
        result=codec.dumps(dict(units=[dict(t=data['sentence'],role='主语',tip='说明标题讨论的内容。')],
                                 meaning='测试标题。'))
    elif 'cues' in data:
        result=codec.dumps(dict(zh=['这是译文。']))
    else:result='这是讲解。'
    response=Mock()
    response.json.return_value={'choices':[{'finish_reason':'stop','message':{'content':result}}]}
    return response

def run(out):
    # Never run the fixture writes against the user's catalogue, even when imported.
    if lib.DB.resolve()!=(out/'news.sqlite').resolve():raise RuntimeError('Expected a disposable catalogue')
    paths=(s.clip_sync.ROOT,s.clip_sync.BOOK,s.clip_sync.ARCHIVE,s.sentences.CACHE)
    if not all(x.resolve().is_relative_to(out.resolve()) for x in paths):
        raise RuntimeError('Expected disposable vocabulary and sentence caches')
    today=dt.date.today()
    yesterday=(today-dt.timedelta(days=1)).isoformat()
    articles=lib.FRONT/'网页原文'
    lib.FRONT=out/'front'
    copies=lib.FRONT/'网页原文'
    copies.mkdir(parents=True)
    with lib.db() as c:
        s.newspaper.setup(c)
        c.execute('DELETE FROM newspaper')
        c.execute('DELETE FROM news_opens')
        c.execute('DROP TABLE IF EXISTS study_cache')
        c.execute('UPDATE items SET done=0')
        c.execute('DELETE FROM settings WHERE k IN (?,?,?)',(f.KEY,s.newspaper.LESS,s.newspaper.DAILY_SIZE))
        sample=lib.get_item(c,'6cca9118be0c4ecd99ed94d3')
        picks=[sample]
        for r in c.execute("SELECT id FROM items WHERE json_extract(data,'$.feed') IN (SELECT id FROM feeds) AND json_extract(data,'$.kind') IN ('资讯','博客')"):
            if r[0]!=sample['id'] and all((articles/(r[0]+ext)).exists() for ext in ('.txt','.html.gz')):
                picks.append(lib.get_item(c,r[0]))
                if len(picks)==13:break
        assert len(picks)>=8
        older=picks.pop()
        for x in picks:
            c.execute("UPDATE items SET data=json_set(data,'$.date',?) WHERE id=?",(today.isoformat(),x['id']))
            for ext in ('.txt','.html.gz'):
                shutil.copyfile(articles/(x['id']+ext),copies/(x['id']+ext))
        story=f.reading(sample)
        print(len(story['blocks']),len(story['rows']),{b['kind'] for b in story['blocks']})
        c.execute("UPDATE items SET data=json_set(data,'$.summary',?) WHERE id=?",
                  ('This summary is available even when the publisher cannot be reached.',older['id']))
        c.execute('INSERT INTO newspaper VALUES(?,?,?)',(yesterday,1,lib.dump([
            dict(item=older['id'],source=older['source'],url=older['url'],original=older['title'],
                 title=older['title'],date=yesterday,topic='Research',ai=False)])))
    edits=[]
    def edit(day,candidates,history,less,size=6):
        edits.append(less)
        pool={r['id'] for r in candidates}
        return [dict(item=x['id'],title=x['title'],topic=news_editor.TOPICS[i%6],ai=True,
                     deck='Scientists study new models.' if i==0 else x.get('summary','')[:125],reason='本地导读验证')
                for i,x in enumerate(picks) if x['id'] in pool][:size]
    news_editor.edit=edit
    ws=create_server(s.app,host='127.0.0.1',port=s.PORT,threads=6)
    threading.Thread(target=ws.run,daemon=True).start()
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
        p=b.new_page(viewport={'width':1420,'height':965})
        errors=[];calls=[];press=[];images=[];lookups=[]
        p.on('pageerror',lambda e:errors.append(str(e)))
        def guard(route):
            r=route.request
            op=r.url.split('/')[-1]
            if r.url.startswith(s.BASE+'/api/') and op in ('memory','patterns') and r.post_data_json['op'] in ('status','sourceWords'):
                return route.continue_()
            if r.url.startswith(s.BASE+'/') and (r.method=='GET' or op in ['press','progress','lookup','lesson','word','signal','context','contextChoice']):
                if op=='press':press.append(r.post_data_json['op'])
                elif r.method=='POST' and not (op=='lesson' and r.post_data_json.get('cache_only')):
                    calls.append(op)
                    if op=='lookup':lookups.append(r.post_data_json)
                return route.continue_()
            if r.resource_type=='image' and r.url.startswith('https://') and 'open' in press and 'referer' not in r.headers:
                images.append(r.url)
                return route.abort()  # Offline reader still offers an explicit retry.
            errors.append(r.url)
            return route.abort()
        p.route('**/*',guard)
        p.set_default_timeout(7000)
        l=p.locator
        click=lambda a:l(a).first.click()
        def word_card():
            p.wait_for_selector('.scPopup .wordCard [data-a=save]')
            assert l('.scPopup').count()==1
        def syntax():
            p.wait_for_selector('.scPopup .scSyntax .scUnit')
            return ' '.join(l('.scPopup .scUnit .uText').all_text_contents())
        def close_card():
            p.keyboard.press('Escape')
            p.wait_for_selector('.scPopup',state='detached')
        def shot(name):
            p.wait_for_timeout(160)
            p.screenshot(path=out/(name+'.png'))
        def nav(k):click('.nav[data-id='+k+']')
        def open_front():
            nav('daily')
            p.wait_for_selector('.pressStory[data-index="5"]')
            assert l('.pressStory').count()==6
            assert l('.newsHeadline').first.inner_text()==sample['title']
        def news(action):click('[data-news='+action+']:visible')
        def verify(n):
            p.wait_for_selector(f'.newsReader[data-place="{n-1}"] .readLine')
            assert p.inner_text('.newsReader h1')==picks[n-1]['title']
            assert p.inner_text('#storyReader h2')=='英文正文'
            print(n,p.inner_text('.newsReader h1'))
        def completed(n):
            with lib.db() as c:return c.execute('select done from items where id=?',(picks[n]['id'],)).fetchone()[0]
        try:
            p.goto(s.BASE)
            p.wait_for_selector('.hero')
            assert l('.nav span').all_text_contents()[:5]==['今日学习','AI 前沿','论文精读','资料库','我的收藏']
            nav('all')
            assert l('select').count()==0
            assert l('header [data-act=add],header [data-act=refresh]').count()==0
            assert l('#content [data-act=add],#content [data-act=collections]').count()==0
            assert l('#sidebar .groupTag,#sidebar [data-act=collections],#sidebar [data-act=group]').count()==0
            click('[data-act=filter][data-id=最新收录]')
            shot('资料库')
            click('[data-act=settings]')
            click('[data-act=feeds]')
            assert l('#dialog [data-act=refresh]').count()==1
            print('feeds',l('.feed').count())
            p.keyboard.press('Escape')
            click('[data-act=settings]')
            click('#dialog [data-act=resourcesSettings]')
            click('#dialog [data-act=collections]')
            click('#dialog .groupTag')
            p.wait_for_selector('.resource')
            assert l('.nav[data-id=all].active').is_visible()
            assert not l('.libPills button').count()
            click('[data-act=settings]')
            print(p.inner_text('.settingsLinks'))
            p.keyboard.press('Escape')
            open_front()
            assert press==['front'] and not l('.pressMenu:visible,.pressChinese').count()
            assert not l('.newsFoot,.pressTip').count()
            assert not l('[data-news=next],[data-news=quiz]').count()
            titles=l('.newsHeadline').all_text_contents()
            shot('头版')
            # The printed headline and deck are selectable, independent of the full article.
            click('.newsHeadline .readWord')
            word_card()
            assert lookups[-1]['text']==titles[0]
            assert p.inner_text('.wordCard h2')==l('.newsHeadline .readWord').first.inner_text()
            click('.wordCard [data-a=sentence]')
            assert syntax()==titles[0]
            assert not l('.scDetail').count() and calls==['lookup','lesson']
            close_card()
            calls.clear()
            words=l('.newsDeck').first.locator('.readWord')
            def select_words(start,end):
                a,z=words.nth(start).bounding_box(),words.nth(end).bounding_box()
                p.mouse.move(a['x']+1,a['y']+9);p.mouse.down()
                p.mouse.move(z['x']+z['width']-1,z['y']+9,steps=14);p.mouse.up()
            select_words(1,1)
            word_card()
            assert lookups[-1]['text']=='Scientists study new models.'
            assert p.inner_text('.wordCard h2')=='study'
            close_card()
            select_words(1,3)
            assert p.inner_text('.scPopup .scQuote')=='study new models'
            assert l('.chosenLine').count()==1 and calls==['lookup']
            click('.scPopup [data-mode=grammar]')
            assert syntax()=='study new models'
            assert not l('.scDetail,.scTranslation').count()
            click('.scPopup [data-mode=bilingual]')
            assert p.inner_text('.scTranslation')=='研究新模型'
            close_card()
            select_words(1,3)
            assert syntax()=='study new models'
            click('.scPopup [data-card-action=close]')
            assert not l('.chosenLine,.scPopup').count()
            assert calls==['lookup','lesson'] and press==['front']
            assert not l('.newsRead,.newsReader').count()
            calls.clear()
            news('menu')
            p.keyboard.press('Escape')
            assert not l('.pressMenu:visible').count()
            news('menu');news('chinese')
            assert l('.pressChinese').count()==1 and '本地导读' in p.inner_text('.pressChinese')
            news('chinese')
            assert not l('.pressChinese').count()
            news('menu');news('less')
            p.get_by_text('恢复推荐 · 模型发布',exact=True).wait_for(state='attached')
            assert l('.newsHeadline').all_text_contents()==titles and 'open' not in press
            click('[data-act=settings]')
            assert not l('#dialog .importDrafts').count()
            click('#dialog [data-act=pressSettings]')
            p.wait_for_selector('#dialog .pressAmountChoices')
            choices=l('#dialog .pressAmountChoices input')
            assert choices.count()==3 and choices.nth(1).is_checked()
            assert not l('#dialog select,#dialog [type=submit],#dialog .actions').count()
            widths=l('#dialog .pressAmountTile').evaluate_all('(tiles)=>tiles.map(t=>t.getBoundingClientRect().width)')
            assert max(widths)-min(widths)<1
            choices.nth(1).press('ArrowLeft')
            assert choices.first.is_checked()
            l('#dialog .pressAmountChoices').evaluate("group=>{group.querySelector('input[value=\"6\"]').click();group.querySelector('input[value=\"9\"]').click()}")
            p.get_by_text('已保存',exact=True).wait_for()
            assert choices.nth(2).is_checked()
            with lib.db() as c:assert s.newspaper.daily_size(c)==9
            p.keyboard.press('Escape')
            click('[data-act=settings]')
            click('#dialog [data-act=pressSettings]')
            p.wait_for_selector('#dialog .pressAmountChoices')
            assert choices.nth(2).is_checked()
            p.keyboard.press('Escape')
            assert edits==[[]]
            assert l('.newsHeadline').all_text_contents()==titles
            news('archive')
            p.wait_for_selector('#newsArchive')
            assert l('.paperIndex').count()==2
            news('undo')
            p.wait_for_selector('[data-news=undo]',state='detached')
            click('.paperIndex[data-day="'+yesterday+'"]')
            p.wait_for_selector('.pressStory[data-item="'+older['id']+'"]')
            assert not l('[data-news=next]').count()
            l('.newsHeadline').first.press('Enter')
            assert p.inner_text('.scPopup .scQuote')==older['title']
            click('.scPopup [data-mode=bilingual]')
            p.get_by_text('这是译文。',exact=True).wait_for()
            p.keyboard.press('Escape')
            assert calls==['lesson'] and 'open' not in press
            calls.clear()
            with patch.object(s.offline,'article',side_effect=ValueError('暂时离线')):
                news('read')
                p.wait_for_selector('.newsWarning [data-news=retry]')
                assert p.inner_text('#storyReader h2')=='英文摘要'
                click('.newsReader .detailMore summary')
                assert l('.newsReader [data-act=open]').is_visible()
                p.keyboard.press('Escape')
            for ext in ('.txt','.html.gz'):
                shutil.copyfile(articles/(older['id']+ext),copies/(older['id']+ext))
            news('retry')
            p.get_by_text('英文正文',exact=True).wait_for()
            if l('.proseBody img,.proseBody .readerImage').count():
                l('.proseBody img,.proseBody .readerImage').first.scroll_into_view_if_needed()
                p.wait_for_selector('.proseBody .readerImage')
                assert images
            news('back')
            news('today')
            p.wait_for_selector('.pressStory[data-index="5"]')
            assert len(edits)==1
            news('read')
            verify(1)
            p.wait_for_timeout(550)
            shot('原文')
            assert l('.proseBody p').count()>5
            assert not calls
            # Real drag selection across the first words.
            ww=l('.readWord')
            a=ww.first.bounding_box();z=ww.nth(4).bounding_box()
            p.mouse.move(a['x']+1,a['y']+9);p.mouse.down()
            p.mouse.move(z['x']+z['width']-1,z['y']+9,steps=14);p.mouse.up()
            p.wait_for_selector('.scPopup .scQuote')
            assert not calls
            close_card()
            click('.newsReader h1')
            l('.readLine').first.press('Enter')
            assert not calls
            click('.scPopup [data-mode=grammar]')
            original=syntax()
            assert original==story['rows'][0] and calls==['lesson']
            assert not l('.scDetail,.scTranslation,.scPopup .shaft').count()
            click('.scPopup [data-unit="0"]')
            assert p.inner_text('.scDetail .roleLabel')=='时间状语'
            assert p.inner_text('.scPopup .aim')=='posted'
            assert l('.scPopup .shaft').count()==l('.scPopup .origin').count()==1
            shot('语法')
            click('.scPopup [data-unit="4"]')
            assert p.inner_text('.scDetail .roleLabel')=='伴随状语'
            assert l('.scPopup .origin').count()==l('.scPopup .aim').count()==1
            click('.scPopup [data-unit="2"]')
            assert p.inner_text('.scDetail .roleLabel')=='谓语'
            assert not l('.scPopup .aim,.scPopup .shaft').count()
            click('.scPopup [data-unit="2"]')
            assert not l('.scDetail,.scPopup .selectedUnit').count()
            close_card()
            l('.readLine').first.press('Enter')
            assert syntax()==original and calls==['lesson']
            for mode,result in [('bilingual','昨天，联合创始人发文介绍研究保护措施。'),('explain','这是讲解。')]:
                click('.scPopup [data-mode='+mode+']')
                p.get_by_text(result,exact=True).wait_for()
                print(mode,p.inner_text('.scTranslation')[:80])
            assert calls==['lesson','lesson']
            click('.newsReader h1')
            assert not l('.scPopup').count()
            ww.filter(has_text='safeguards').first.click()
            word_card()
            assert calls[-1]=='lookup' and 'context' not in calls
            with p.expect_response('**/api/contextChoice') as chosen:
                click('.wordCard [data-a=ai]')
            assert chosen.value.ok and not s.clip_sync.BOOK.exists()
            meaning=p.inner_text('.wordCard .wcSense strong')
            assert meaning=='防护措施' and p.inner_text('.wordCard .note')=='这里指研究中的保护措施。'
            shot('语境释义')
            close_card()
            p.reload()
            open_front()
            assert l('.newsRead').first.inner_text()=='已打开'
            news('read')
            verify(1)
            ww.filter(has_text='safeguards').first.click()
            word_card()
            assert p.inner_text('.wordCard .wcSense strong')==meaning and calls.count('context')==1
            assert p.inner_text('.wordCard .note')=='这里指研究中的保护措施。'
            assert not s.clip_sync.BOOK.exists()
            click('.wordCard [data-a=save]')
            p.wait_for_selector('.wordCard [data-a=save].saved:disabled')
            close_card()
            word=json.loads(s.clip_sync.BOOK.read_text(encoding='utf8'))['words'][0]
            print('test word:',word['word'],word['meaning'])
            assert word['word']=='safeguard'
            assert word['meaning']=='n.'+meaning and word['senses'][0]['pos']=='n.' and word['media_id']==sample['id'] and 'safeguards' in word['text']
            ww.filter(has_text='safeguards').first.click()
            word_card()
            assert l('.wordCard [data-a=save]').is_disabled() and calls.count('word')==1
            close_card()
            saved=json.loads(s.clip_sync.BOOK.read_text(encoding='utf8'))['words']
            assert len(saved)==1 and len(saved[0]['senses'])==1 and len(saved[0]['senses'][0]['contexts'])==1
            s.clip_sync.merge_words([dict(word=word['word'],meaning='另一义项',text='A separate context.',video='test',saved_at=word['saved_at']+100000)])
            saved=json.loads(s.clip_sync.BOOK.read_text(encoding='utf8'))['words']
            assert len(saved)==1 and len(saved[0]['senses'])==2 and meaning in saved[0]['meaning']
            news('finish')
            verify(2)
            assert completed(0) and not completed(1)
            assert not l('[data-act=storyDone]').count()
            news('finish')
            verify(3)
            assert completed(1)
            p.keyboard.press('Escape')
            p.wait_for_selector('.pressStory[data-index="5"]')
            assert l('.newsRead').all_text_contents()==['已读','已读','已打开']
            p.reload();open_front()
            assert l('.newsRead').all_text_contents()==['已读','已读','已打开']
            assert len(edits)==1 and l('.newsHeadline').all_text_contents()==titles
            p.set_viewport_size(dict(width=405,height=820))
            assert p.evaluate('document.body.scrollWidth<=innerWidth')
            news('menu')
            rect=l('.pressMenu:visible').bounding_box()
            assert rect['x']>=0 and rect['x']+rect['width']<=405,rect
            p.keyboard.press('Escape')
            navMobile=lambda k:(click('#toggle'),nav(k))
            navMobile('all')
            assert p.evaluate('document.body.scrollWidth<=innerWidth')
            p.set_viewport_size(dict(width=1420,height=965))
            p.fill('#search',sample['title'][:24])
            click('article')
            click('#localStory .readWord')
            word_card()
            close_card()
            assert l('#localStory').is_visible()
            p.keyboard.press('Escape')
            nav('today')
            click('[data-act=play]')
            p.wait_for_selector('.cue',timeout=60000)  # First alignment in this disposable cache.
            click('.cue .term')
            word_card()
            assert calls.count('context')==1
            p.keyboard.press('Escape')
            open_front()
            p.wait_for_selector('#toggle[aria-expanded=true]')
            expanded=l('#sidebar').bounding_box()['width']
            expanded_icon=l('.nav[data-id=all] > svg').bounding_box()
            def menu_state():
                return p.url,len(press),l('#sidebar').bounding_box(),l('.nav.active[data-id=daily]').bounding_box()
            before=menu_state()
            l('#pearlLogo').hover()
            assert menu_state()==before and l('.newsPaper').is_visible()
            l('#search').hover()
            assert menu_state()==before and l('#pearlLogo svg').is_visible()
            def check_rail():
                p.wait_for_selector('#toggle[aria-expanded=false]')
                p.wait_for_function("()=>document.querySelector('#sidebar').offsetWidth===72")
                assert l('#pearlLogo svg').is_visible() and l('.nav[data-id=all] > svg:first-child').is_visible()
                assert not l('#sidebar .nav span:visible').count()
            click('#toggle');check_rail()
            compact_icon=l('.nav[data-id=all] > svg').bounding_box()
            assert (expanded_icon['width'],expanded_icon['height'])==(compact_icon['width'],compact_icon['height'])
            assert l('#sidebar .nav:visible').count()==l('#sidebar .nav svg:visible').count()==7
            p.set_viewport_size(dict(width=1024,height=820))
            assert l('#sidebar').bounding_box()['width']==72
            p.set_viewport_size(dict(width=405,height=820))
            p.wait_for_selector('#sidebar',state='hidden')
            click('#toggle')
            p.wait_for_selector('.nav[data-id=all] span')
            p.keyboard.press('Escape')
            p.wait_for_selector('#sidebar',state='hidden')
            p.set_viewport_size(dict(width=1420,height=965))
            check_rail()
            nav('all');click('[data-act=settings]');click('#dialog [data-act=resourcesSettings]');click('#dialog [data-act=collections]');click('#dialog .groupTag')
            assert l('.nav[data-id=all].active').is_visible() and not l('#dialog').is_visible()
            nav('all');check_rail()
            open_front();check_rail()
            p.reload();open_front();check_rail()
            click('#toggle')
            p.wait_for_selector('#toggle[aria-expanded=true]')
            p.wait_for_selector('.nav[data-id=all] span')
            p.wait_for_function("width=>document.querySelector('#sidebar').offsetWidth===width",arg=round(expanded))
            assert not errors,errors
            print('PASS editions, archive, preferences, navigation, feeds, tags, paragraph selection, model fixtures, dismiss, dictionary, isolated sync, video, next, reload, mobile.',calls,press)
        except Exception:
            print(errors,calls,p.inner_text('body')[:500])
            shot('failure')
            raise
        finally:
            b.close();ws.close()

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        db=Path(temp)/'news.sqlite'
        with sqlite3.connect(lib.DB.as_uri()+'?mode=ro',uri=True) as src:
            dest=sqlite3.connect(db)
            src.backup(dest)
            dest.close()
        src.close()
        lib.DB=db
        s.clip_sync.ROOT=Path(temp)
        (Path(temp)/'logs').mkdir()
        s.sentences.CACHE=Path(temp)/'sentences'
        s.clip_sync.BOOK=Path(temp)/'test-book.json'
        s.clip_sync.ARCHIVE=Path(temp)/'test-backup.json'
        key=json.loads((lib.ROOT/'config/daily.json').read_text(encoding='utf-8-sig'))['ai']['key_env']
        with patch.dict(os.environ,{key:'offline-fixture'}),patch.object(s.requests,'post',side_effect=answer),\
             patch.object(s.requests.sessions.Session,'request',side_effect=AssertionError('unexpected network request')):
            run(Path(temp))
