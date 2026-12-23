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
BOOK = Path(os.getenv("SHIBEI_PERSONAL_BOOK", ROOT / "config/personal-words.json"))
ARCHIVE = Path(os.getenv("SHIBEI_WORD_ARCHIVE", ROOT / "03_生词与句子/LinguaClip生词.json"))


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


def senses_for(item):
    if item.get("senses"):
        return item["senses"]
    if not item.get("meaning"):
        return []
    context = {k: item[k] for k in ("text", "example", "video", "media_id", "start", "page", "locator", "raw")
               if k in item and item[k] is not None}
    if type(item.get("occurrence")) is int and item["occurrence"] > 1:
        context["occurrence"] = item["occurrence"]
    return [{"meaning": item["meaning"], "contexts": [context] if context else []}]


def context_key(row):
    """A renamed title or a changed display locator is still the same encounter."""
    return (row.get("media_id") or row.get("video"), row.get("page") or 0, row.get("start") or 0,
            " ".join((row.get("text") or row.get("example") or "").split()), row.get("occurrence") or 1)


def same_context(a, b):
    # Legacy rows had no raw token. Preserve their identity on first enrichment.
    return (context_key(a) == context_key(b)
            and (not a.get("raw") or not b.get("raw") or a["raw"].casefold() == b["raw"].casefold()))


_POS = re.compile(r"^(?:[a-z]{1,9}\.)+", re.I)


def _display_sense(sense):
    value = sense["meaning"]
    return value if _POS.match(value.lstrip()) else sense.get("pos", "") + value


def combine_word(prior, item):
    """Keep one review identity, with all explicitly collected meanings and contexts."""
    by_meaning = {}
    newer = (item.get("saved_at") or 0) >= (prior.get("saved_at") or 0)
    for source in (prior, item):
        rows = senses_for(source)
        for sense in rows:
            # Older single-sense rows only have pronunciation at the top level.
            defaults = source if len(rows) == 1 else {}
            ipa = (sense.get("ipa") or defaults.get("ipa") or "").strip()
            raw = sense["meaning"].strip()
            prefix = _POS.match(raw)
            pos = prefix[0] if prefix else (sense.get("pos") or defaults.get("pos") or "").strip()
            key = " ".join(_POS.sub("", raw).split()).casefold()
            # An unlabelled meaning can be enriched. Keep n.学习 and v.学习 separate.
            variants = by_meaning.setdefault(key, [])
            merged = next((s for s in variants if s.get("pos", "") == pos), None)
            if merged is None and len(variants) == 1 and (not pos or not variants[0].get("pos")):
                merged = variants[0]
            if merged is None:
                merged = {"meaning": sense["meaning"], "contexts": []}
                variants.append(merged)
            if pos:
                merged["pos"] = pos
            if ipa and (newer or not merged.get("ipa")):
                merged["ipa"] = ipa
            for context in sense.get("contexts", []):
                match = next((c for c in merged["contexts"] if same_context(c, context)), None)
                if match is None:
                    merged["contexts"].append(dict(context))
                elif context.get("raw") and not match.get("raw"):
                    match["raw"] = context["raw"]
    senses = [s for variants in by_meaning.values() for s in variants]
    result = {**prior, **item} if newer else {**item, **prior}
    if not (result.get("ipa") or "").strip():
        result["ipa"] = next((s["ipa"].strip() for s in [prior, item, *senses]
                              if (s.get("ipa") or "").strip()), "")
    result["senses"] = senses
    result["meaning"] = "；".join(map(_display_sense, senses))
    if len(senses) > 1 or (senses and senses[0].get("pos") and
                           result["meaning"] not in (result.get("definition") or "")):
        result["definition"] = result["meaning"]
    # The existing vocab-app reader displays meaning and text. Keep those fields useful,
    # while retaining the original individual occurrences in senses for future use.
    contexts = [(_display_sense(s), c) for s in senses for c in s["contexts"]]
    if len(contexts) > 1:
        excerpts = []
        for meaning, context in contexts:
            original = context.get("text") or context.get("example")
            if original:
                excerpts.append("\n".join(filter(None, (meaning, original, context.get("video")))))
        result["text"] = "\n\n".join(dict.fromkeys(excerpts))
    return result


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
        words[key] = combine_word(prior, item)
    payload = json.dumps({"schema": 1, "words": list(words.values())},
                         ensure_ascii=False, indent=2).encode("utf-8")
    save(BOOK, payload)
    save(ARCHIVE, payload)
    return len(words)


if __name__ == "__main__":
    print("Synced words:", sync())
