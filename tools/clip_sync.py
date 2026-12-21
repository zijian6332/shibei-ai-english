"""One-way English word sync. Only the LinguaClip review store is queried."""
import html
import json
import msvcrt
import os
from pathlib import Path
import re
import tempfile
import unicodedata

from ccl_chromium_reader.ccl_chromium_indexeddb import WrappedIndexDB

ROOT = Path(__file__).resolve().parents[1]
CLIP = Path(os.environ["LOCALAPPDATA"]) / "LinguaClip/linguaclip.exe"
PROFILE = Path(os.environ["LOCALAPPDATA"]) / "com.linguaclip.app/EBWebView/Default/IndexedDB"
DATABASE = PROFILE / "http_tauri.localhost_0.indexeddb.leveldb"
APP = Path(r"D:\personal_project\doing\vocab-app\本机数据\Windows-1.5.0\VocabApp.exe")
BOOK = APP.parent / "userdata/linguaclip.json"
ARCHIVE = ROOT / "03_生词与句子/LinguaClip生词.json"


def live_words():
    # A LevelDB scan can return older versions as well as deletions.
    latest = {}
    with WrappedIndexDB(DATABASE) as database:
        for record in database["linguaclip_review"]["cards"].iterate_records():
            key = record.key.raw_key
            if key not in latest or record.ldb_seq_no > latest[key].ldb_seq_no:
                latest[key] = record
    cards = [r.value for r in latest.values() if r.is_live and isinstance(r.value, dict)
             and r.value.get("deck") == "word"]
    return sorted(cards, key=lambda c: c.get("createdAt", 0))


def plain(value):
    text = re.sub(r"<br\s*/?>", "\n", str(value or ""), flags=re.I)
    return html.unescape(re.sub(r"<[^>]*>", "", text)).strip()


def extract(card):
    word = unicodedata.normalize("NFC", plain(card.get("word")))
    raw = plain(card.get("definition"))
    if not word or not raw or not re.search(r"[a-zA-Z]", word):
        return None
    ipa = re.search(r"/([^/\n]{1,80})/", raw.splitlines()[0])
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    chinese = [line for line in lines if re.search(r"[\u3400-\u9fff]", line)]
    meaning = "；".join(dict.fromkeys(chinese)) if chinese else lines[-1]
    return {"word": word, "ipa": ipa.group(1) if ipa else "", "meaning": meaning,
            "definition": raw, "example": plain(card.get("example")),
            "text": plain(card.get("text")), "video": plain(card.get("videoName")),
            "start": card.get("start"), "saved_at": card.get("createdAt")}


def save(path, payload):
    if path.exists() and path.read_bytes() == payload:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        pending = Path(temp.name)
        temp.write(payload)
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def sync():
    cards = [extract(card) for card in live_words()]
    return merge_words([item for item in cards if item])


def merge_words(items):
    with (ROOT / "logs/word-write.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        try:
            return _merge_locked(items)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def _merge_locked(items):
    previous = BOOK if BOOK.exists() else ARCHIVE
    words = {}
    if previous.exists():
        data = json.loads(previous.read_text(encoding="utf-8-sig"))
        if data["schema"] != 1:
            raise ValueError("Unsupported book format")
        words = {row["word"].casefold(): row for row in data["words"]}
    for item in items:
        key = item["word"].casefold()
        prior = words.get(key, {})
        if (item.get("saved_at") or 0) >= (prior.get("saved_at") or 0):
            words[key] = item
    payload = json.dumps({"schema": 1, "words": list(words.values())},
                         ensure_ascii=False, indent=2).encode("utf-8")
    save(BOOK, payload)
    save(ARCHIVE, payload)
    return len(words)


if __name__ == "__main__":
    print("Synced words:", sync())
