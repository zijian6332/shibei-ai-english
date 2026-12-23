"""Exercise the collection with a disposable copy of an existing Shibei library."""
import argparse
import json
import os
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from waitress import create_server


VIDEO = "9a7cf64d78ef2b9c49c0221a"


def snapshot(database):
    with sqlite3.connect(database) as connection:
        row = connection.execute("SELECT progress FROM vocab_progress").fetchone()
        log = connection.execute("SELECT event FROM vocab_log ORDER BY seq").fetchall()
        return json.loads(row[0])["states"], log


def exercise(page, base, database, shots):
    loc = page.locator
    page.set_default_timeout(15000)
    page.goto(base)
    loc(".hero").wait_for()
    schedule = snapshot(database)
    loc('.nav[data-id=saved]').click()
    words = loc(".savedWord")
    words.first.wait_for()
    expected = int(loc('.savedTabs [data-r=words] span').inner_text())
    assert words.count() == min(30, expected)
    assert not loc(".savedShelf [data-act=reviewSettings], .savedWord .isDue").count()
    assert not loc(".savedTabs small").count()
    expect(loc(".savedExamples .savedTarget").first).to_be_visible()
    page.screenshot(path=shots / "词句收录-真实单词.png")
    print(f"PASS actual personal collection: {expected} words, contexts shown, no review controls")

    page.locator("#search").fill("paradigm")
    expect(words).to_have_count(1)
    expect(words.first.locator(".savedTarget")).to_have_text("paradigm")
    expect(words.first.locator(".rvSource")).to_contain_text("第 1 页")
    words.first.locator(".savedTarget").click()
    expect(loc(".wordCard")).to_be_visible()
    loc(".wordCard [data-a=close]").click()
    words.first.locator(".rvSource").click()
    expect(loc("#paperReader .pages input")).to_have_value("1")
    expect(loc(".pdfWords .marked").first).to_be_visible()
    print("PASS search, click-to-look-up in the saved context, legacy PDF page recovery and return to source")

    # Collect a real line from the local Code.org lesson. Its grammar result is
    # already in the user's cache; this test deliberately makes no model calls.
    loc('[data-tool=back]').click()
    loc('.nav[data-id=all]').click()
    loc("#search").fill("How Neural Networks Work")
    loc(f'article[data-id="{VIDEO}"]').click()
    loc('#c3 [data-act=grammar]').click()
    expect(loc(".scSentence .scSyntax")).to_be_visible()
    collect = loc('.scSentence [data-card-action=collect]')
    collect.click()
    expect(collect).to_be_disabled()
    pattern = loc('.scSentence [data-card-action=pattern]')
    pattern.click()
    expect(pattern).to_contain_text("已收藏")
    page.keyboard.press("Escape")
    if loc(".scPopup").count():
        loc(".scSentence [data-card-action=close]").click()
    loc('.nav[data-id=saved]').click()
    loc('.savedTabs [data-r=sentences]').click()
    saved = loc(".savedSentence").filter(has_text="tools").first
    expect(saved).to_be_visible()
    expect(saved.locator(".rvSource")).to_contain_text("How Neural Networks Work")
    page.screenshot(path=shots / "词句收录-真实视频另行收录句子.png")
    saved.locator('[data-r^=analyze]').click()
    expect(loc(".scPopup .scSyntax")).to_be_visible()
    page.screenshot(path=shots / "句子-语法分析.png")
    loc(".scSentence [data-card-action=close]").click()
    loc('.savedTabs [data-r=patterns]').click()
    entry = loc(".ptInline .ptEntry").filter(has_text="tools").first
    expect(entry).to_be_visible()
    expect(entry.locator(".ptSource")).to_have_count(0)
    expect(entry.locator("[data-pt=locate]")).to_contain_text("How Neural Networks Work")
    page.screenshot(path=shots / "词句收录-真实视频另行收录句型.png")
    entry.locator("[data-pt=locate]").click()
    expect(loc("#c3")).to_be_visible()
    assert snapshot(database) == schedule
    print("PASS sentence and pattern collection, cached grammar, context and source jumps, schedule unchanged")


def run(backup, shots, port):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        work = Path(directory)
        shots.mkdir(parents=True, exist_ok=True)
        for name in ("desk.sqlite", "learning.sqlite", "personal-words.json"):
            shutil.copyfile(backup / name, work / name)
        session = secrets.token_hex(24)
        os.environ.update(STUDY_DESK_PORT=str(port), SHIBEI_DESKTOP_SESSION=session,
                          SHIBEI_NO_REFRESH="1", SHIBEI_LIBRARY_DB=str(work / "desk.sqlite"),
                          SHIBEI_LEARNING_DB=str(work / "learning.sqlite"),
                          SHIBEI_VOCAB_USERDATA=str(work / "legacy"),
                          SHIBEI_PERSONAL_BOOK=str(work / "personal-words.json"),
                          SHIBEI_WORD_ARCHIVE=str(work / "archive.json"))
        import server
        import memory

        assert memory.DB == work / "learning.sqlite" and server.lib.DB == work / "desk.sqlite"
        memory.init()
        server.listening.setup()
        service = create_server(server.app, host="127.0.0.1", port=port, threads=6)
        thread = threading.Thread(target=service.run, daemon=True)
        thread.start()
        try:
            with patch("requests.sessions.Session.request", side_effect=AssertionError("No remote calls")), sync_playwright() as browser_api:
                browser = browser_api.chromium.launch(executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
                context = browser.new_context(viewport={"width": 1350, "height": 850}, device_scale_factor=2,
                                              extra_http_headers={"X-Shibei-Session": session})
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(server.BASE + "/") else route.abort())
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                exercise(page, server.BASE, memory.DB, shots)
                assert not errors, errors
                browser.close()
        finally:
            service.close()
            thread.join(3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("--screenshots", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18977)
    args = parser.parse_args()
    run(args.backup.resolve(), args.screenshots.resolve(), args.port)
