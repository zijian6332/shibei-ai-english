"""Heading extraction regression tests using disposable PDFs."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf as pdf
from paper_outline import sections


class OutlineTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "paper.pdf"

    def test_bookmarks_and_omitted_abstract(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((70, 180), "ABSTRACT", fontname="hebo", fontsize=13)
            page.insert_text((70, 210), "The first lines of the paper.", fontsize=10)
            page.insert_text((70, 460), "1 Introduction", fontname="hebo", fontsize=13)
            page.insert_text((330, 180), "2 Method", fontname="hebo", fontsize=13)
            page = doc.new_page()
            page.insert_text((70, 90), "3 Results", fontname="hebo", fontsize=13)
            for x, name in ((70, "Methods"), (165, "Time"), (265, "Score")):
                page.insert_text((x, 130), name, fontname="hebo", fontsize=10)
            page.insert_text((70, 150), "Future work will focus on more results.", fontsize=10)
            doc.set_toc([[1, "Introduction", 1], [1, "Method", 1], [2, "Method details", 1],
                         [1, "Results", 2]])
            doc.save(self.path)
        result = sections(self.path)
        self.assertEqual([(s['kind'], s['page']) for s in result],
                         [('abstract', 1), ('intro', 1), ('method', 1), ('experiments', 2)])
        self.assertEqual(result[0]['title'], "ABSTRACT")
        self.assertTrue(.50 < result[1]['y'] < .55)
        self.assertTrue(.18 < result[2]['y'] < .22)

    def test_heading_fallback(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((60, 90), "1. An Unconventional Chapter", fontname="hebo")
            page.insert_text((60, 130), "1.1 Ignore this subsection", fontname="hebo")
            page.insert_text((60, 180), "2.", fontname="hebo")
            page.insert_text((85, 180), "Related Work", fontname="hebo")
            page.insert_text((60, 240), "3 Limitations", fontname="hebo")
            page.insert_text((60, 320), "4 Conclusion", fontname="hebo")
            doc.save(self.path)
        self.assertEqual([s["kind"] for s in sections(self.path)],
                         ["other", "related", "limitations", "conclusion"])

    def test_correct_stale_destination_and_recognize_named_method(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((60, 120), "Trace-Reader", fontsize=27)
            page.insert_text((60, 260), "1. Introduction", fontname="hebo", fontsize=15)
            page.insert_text((60, 290), "We study the problem of reading documents.", fontsize=10)
            page = doc.new_page()
            page.insert_text((60, 120), "Table of Contents", fontname="hebo", fontsize=15)
            page.insert_text((60, 200), "2. Trace-Reader", fontname="hebo", fontsize=15)
            page = doc.new_page()
            page.insert_text((60, 19), "Trace-Reader", fontname="hebo", fontsize=12)
            page.insert_text((60, 200), "End of the previous section.", fontsize=10)
            page = doc.new_page()
            page.insert_text((70, 400), "2. Trace-Reader", fontsize=15)
            page.insert_text((70, 430), "Trace-Reader is an evaluation paradigm for comparing results.", fontsize=10)
            page = doc.new_page()
            page.insert_text((60, 95), "3. Trace-Reader for Evaluation", fontname="hebo", fontsize=15)
            page.insert_text((60, 170), "Limitations and Future Work.", fontname="hebo", fontsize=10)
            page.insert_text((60, 210), "The experiments have several limitations.", fontsize=10)
            doc.set_toc([[1, "Introduction", 1], [1, "Trace-Reader", 3],
                         [1, "Trace-Reader for Evaluation", 5]])
            doc.save(self.path)
        result = sections(self.path)
        self.assertEqual([(s["kind"], s["page"]) for s in result],
                         [("intro", 1), ("method", 4), ("experiments", 5), ("limitations", 5)])
        self.assertEqual(result[1]["title"], "Trace-Reader")
        self.assertTrue(.45 < result[1]["y"] < .47)
        self.assertTrue(.11 < result[1]["x"] < .12)

    def test_late_bookmark_neighbour_and_failure_fallback(self):
        with pdf.open() as doc:
            for n in range(1, 17):
                page = doc.new_page()
                if n == 13:
                    page.insert_text((60, 230), "4. Custom Title", fontname="hebo", fontsize=14)
                    page.insert_text((60, 270), "Descriptive chapter without methodological claims.", fontsize=10)
            doc.set_toc([[1, "Introduction", 1], [1, "Custom Title", 12], [1, "Conclusion", 16]])
            doc.save(self.path)
        first, custom, last = sections(self.path)
        self.assertEqual(custom["page"], 13)
        self.assertEqual(custom["kind"], "other")
        self.assertGreater(custom["y"], 0)
        self.assertEqual((last["page"], last["y"]), (16, 0))

    def test_no_headings(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((60, 90), "We do not need to invent an introduction or a method.")
            doc.new_page()
            doc.save(self.path)
        self.assertEqual(sections(self.path), [])


if __name__ == "__main__":
    unittest.main()
