"""Offline checks for the shared book. Only a disposable directory is writable."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import clip_sync as clip


class MetadataTests(unittest.TestCase):
    def test_new_sense_and_existing_prefix(self):
        for raw in ("复杂的", "adj.复杂的"):
            with self.subTest(raw=raw):
                word = clip.combine_word({}, dict(word="sophisticated", meaning=raw,
                                                  definition=raw, pos="adj.", ipa="səˈfɪstɪkeɪtɪd"))
                self.assertEqual(word["meaning"], "adj.复杂的")
                self.assertEqual(word["definition"], word["meaning"])
                self.assertEqual(word["senses"], [dict(meaning=raw, pos="adj.",
                                                       ipa=word["ipa"], contexts=[])])

    def test_enrich_without_duplicating_or_losing_metadata(self):
        first = dict(word="model", meaning="模型", text="A model and another model.", saved_at=1)
        old = clip.combine_word({}, first)
        self.assertNotIn("pos", old["senses"][0])
        self.assertNotIn("ipa", old["senses"][0])
        full = clip.combine_word(old, dict(first, pos="n.", ipa="ˈmɑːdəl", saved_at=3))
        repeat = clip.combine_word(full, dict(first, occurrence=2, pos="", ipa="", saved_at=4))
        repeat = clip.combine_word(repeat, dict(first, meaning="n.模型", ipa="outdated"))
        self.assertEqual(repeat["ipa"], "ˈmɑːdəl")
        self.assertEqual(repeat["meaning"], "n.模型")
        self.assertEqual(len(repeat["senses"]), 1)
        sense = repeat["senses"][0]
        self.assertEqual((sense["meaning"], sense["pos"], sense["ipa"]), ("模型", "n.", "ˈmɑːdəl"))
        self.assertEqual([c.get("occurrence", 1) for c in sense["contexts"]], [1, 2])

    def test_legacy_and_separate_parts_of_speech(self):
        original = dict(word="learning", meaning="n.学习", ipa="ˈlɜːrnɪŋ", text="Learning is fun.")
        word = clip.combine_word(original, dict(word="learning", meaning="学习", pos="v.",
                                               ipa="", text="I am learning."))
        self.assertEqual(word["meaning"], "n.学习；v.学习")
        self.assertEqual(word["definition"], word["meaning"])
        self.assertEqual(word["ipa"], original["ipa"])
        self.assertNotIn("ipa", word["senses"][1])
        legacy = dict(word="run", ipa="rʌn", meaning="跑；运行",
                      senses=[dict(meaning="跑", contexts=[]), dict(meaning="运行", contexts=[])])
        update = clip.combine_word(legacy, dict(word="run", ipa="", pos="v.", meaning="运行"))
        self.assertEqual(update["ipa"], "rʌn")
        self.assertEqual(update["meaning"], "跑；v.运行")
        self.assertNotIn("pos", update["senses"][0])

    def test_clipbook_lookup_and_existing_review(self):
        vocab = clip.APP.parents[2] / "vocab-app"
        python = vocab / ".venv/Scripts/python.exe"
        if not python.is_file() or not (vocab / "app/linguaclip_book.py").is_file():
            self.skipTest("Optional local vocab-app test environment unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            book, archive = root / "linguaclip.json", root / "copy.json"
            with patch.multiple(clip, ROOT=root, BOOK=book, ARCHIVE=archive):
                first = dict(word="MockOOV", meaning="示例", pos="n.", ipa="mock",
                             text="A mock example.", saved_at=1)
                self.assertEqual(clip.merge_words([first, first]), 1)
                initial = root / "initial"
                initial.mkdir()
                (initial / book.name).write_bytes(book.read_bytes())
                self.assertEqual(clip.merge_words([dict(first, word="mockoov", meaning="抽样",
                                                        pos="v.", ipa="", saved_at=2)]), 1)
                self.assertEqual(book.read_bytes(), archive.read_bytes())
                self.assertEqual(json.loads(book.read_bytes())["schema"], 1)
            # Use actual vocab-app code, without starting its UI or accessing its progress file.
            subprocess.run([str(python), "-B", "-X", "utf8", "-c", CHECK_REVIEW,
                            str(vocab / "app"), tmp], cwd=tmp, check=True, timeout=30)


CHECK_REVIEW = """
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
from catalog import WordTableModel
from linguaclip_book import ClipBook
from study_queue import StudyQueue
root = Path(sys.argv[2])
before = ClipBook(root / 'initial').entries
after = ClipBook(root).entries
key = 'linguaclip:mockoov'
assert len(before) == len(after) == 1
assert before[0]['w'] == after[0]['w'] == key
assert after[0]['s'] == 'n.示例；v.抽样' and after[0]['ipa'] == 'mock'
table = WordTableModel()
table.set_entries(after, {})
for term in ('MockOOV', '抽样'):
    table.refilter(query=term)
    assert table.rows == after
for mode in ('fsrs', 'simple'):
    states, record = {}, {}
    queue = StudyQueue(before, states, record, memory_mode=mode)
    now = 1800000000
    queue.answer(queue.next(now), 'known', now)
    due = states[key]['due']
    refreshed = StudyQueue(after, states, record, memory_mode=mode)
    assert refreshed.next(due - 1) is None and states[key]['due'] == due
    review = refreshed.next(due)
    assert review['kind'] == 'review' and review['w'] == after[0]
"""


if __name__ == "__main__":
    unittest.main()
