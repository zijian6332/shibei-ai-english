"""Smoke test with a snapshot, offline video fixture, and disposable playback data."""
import os, sqlite3, tempfile, threading
from pathlib import Path
os.environ["STUDY_DESK_PORT"]="18764"
import server as s
import listening as l
from playwright.sync_api import sync_playwright
from waitress import create_server

def test(root):
    with l.lib.db() as src,sqlite3.connect(root/"test.sqlite") as dest:
        src.backup(dest)
    dest.close()
    l.lib.DB=root/"test.sqlite"
    l.LOCK=root/"test.lock"
    l.lib.FRONT=root/"front"
    l.setup()
    with l.lib.db() as c:
        app=l.status(c)
        assert app["pick"] and app["preview"]
        first=app["pick"]["item"]
        count=c.execute("SELECT count(*) FROM listen_picks").fetchone()[0]
        fixture=l.lib.get_item(c,first)
        target=app["profile"]["target"]
    # Repeat-day run is a no-op. No network requests permitted in this test.
    l.discover=lambda: (_ for _ in ()).throw(AssertionError('network'))
    l.classify_local=lambda:None
    l.select()
    with l.lib.db() as c:
        assert c.execute("SELECT count(*) FROM listen_picks").fetchone()[0]==count
    def fake(x):
        return dict(fixture,id=l.key_for(x),title=x["title"],column=x["column"],url=l.youtube(x["vid"]),cover=False)
    l.fetch=fake
    ws=create_server(s.app,host="127.0.0.1",port=s.PORT,threads=6)
    threading.Thread(target=ws.run,daemon=True).start()
    with sync_playwright() as w:
        browser=w.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",headless=True)
        p=browser.new_page(viewport=dict(width=1350,height=870))
        p.set_default_timeout(8000)
        errors=[]
        p.on("pageerror",lambda e:errors.append(str(e)))
        p.goto(s.BASE)
        def click(a):
            p.locator('[data-act="'+a+'"]').first.click()
        try:
            p.wait_for_selector(".hero")
            p.wait_for_timeout(350)
            p.screenshot(path=l.lib.ROOT/"logs/listen-home.png")
            click("profile")
            click("close")
            click("play")
            p.wait_for_selector(".cue")
            for _ in range(60):
                if p.evaluate("document.querySelector('video').currentTime")>0.1:break
                p.wait_for_timeout(100)
            assert p.evaluate("document.querySelector('video').currentTime")>0
            rate=p.evaluate("document.querySelector('video').playbackRate")
            assert abs(rate-l.pace(fixture,app["profile"]))<.01
            p.locator("video").evaluate("v=>v.pause()")
            click("replay")
            p.wait_for_timeout(350)
            p.locator("video").evaluate("v=>v.pause()")
            p.locator('[data-act=feedback][data-id=hard]').click()
            p.wait_for_selector('[data-act=feedback].soft')
            with l.lib.db() as c:assert l.profile(c)["target"]<target
            p.locator('[data-act=feedback][data-id=easy]').click()
            p.wait_for_selector('[data-id=easy].soft')
            with l.lib.db() as c:assert l.profile(c)["target"]>target
            p.locator('video').evaluate("v=>{v.currentTime=v.duration-.35;v.play()}")
            p.wait_for_selector("[data-act=next]")
            assert not p.locator('[data-act=done]').count()
            p.wait_for_function("id=>fetch('/api/state').then(r=>r.json()).then(d=>!!d.items.find(x=>x.id===id)?.done)",arg=first)
            p.screenshot(path=l.lib.ROOT/"logs/listen-done.png")
            preview=s.state()["listen"]["preview"]
            click("next")
            p.wait_for_selector("[data-act=switch]")
            click("switch")
            assert p.locator("#title").text_content()==preview["title"]
            with l.lib.db() as c:
                new=l.status(c)["pick"]
                assert new["item"]!=first and new["slot"]==app["pick"]["slot"]+1
                assert l.profile(c)["completed"]>=1
            print("Confirmed rate, replay, feedback, automatic completion, next, daily dedup:",rate,preview['title'])
            p.locator('button.nav[data-id=all]').click()
            p.locator('[data-act=filter][data-id=视频]').click()
            assert p.locator('article').count()>=5
            assert not errors,errors
        finally:
            print('errors',errors)
            browser.close()
            ws.close()

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:test(Path(tmp))
