"""No network, no user files. Run with tools/.venv/Scripts/python tools/desk/test_paper_extract.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf as pdf
import paper_extract as papers


class PaperTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.pdf"

    def test_formula_script_indices_and_original_crop(self):
        with pdf.open() as doc:
            pg=doc.new_page()
            pg.insert_text((72,55),'Prose with 65.6% and 6,858 examples.',fontsize=12)
            for x,y,t,size in [(75,90,"x",12),(81,92,"i",8),(88,90,"= y",12),(105,86,"2",8)]:
                pg.insert_text((x,y),t,fontsize=size)
            pg.insert_text((72,120),'We measure x = y in this example.',fontsize=12)
            doc.save(self.path)
        data = papers.page_data(self.path,1)
        display,inline = data['formulas']
        self.assertTrue(display['display'])
        self.assertEqual(display['tex'],'x_{i} = y^{2}')
        self.assertFalse(inline['display'])
        self.assertEqual(inline['tex'],'x = y')
        text = papers.full_text(self.path)[0]
        self.assertIn('x_i = y^2',text)
        self.assertIn('65.6% and 6,858',text)
        img = pdf.Pixmap(papers.render(self.path,1,display['from']))
        self.assertLess(img.width,400)
        self.assertGreater(img.width,img.height)
        self.assertLess(min(img.samples),40)
        with self.assertRaises(ValueError):
            papers.render(self.path,1,display['from']+1)

    def test_columns_ink_order_and_breaks(self):
        with pdf.open() as doc:
            page = doc.new_page(width=600, height=800)
            page.insert_text((232, 60), "A centered title", fontsize=20)
            # Interleaved PDF painting order is not the desired reading order.
            for i, (left, right) in enumerate(zip(
                    ["First learn a long em-", "bedding across lines.", "Next follows another."],
                    ["The next column", "remains separate.", "The final line."])):
                page.insert_text((312, 120 + 14*i), right)
                page.insert_text((50, 120 + 14*i), left)
            doc.set_metadata({"title":"Test paper"})
            doc.new_page(width=800, height=600)
            doc.save(self.path)
        original = self.path.read_bytes()
        self.assertEqual(papers.inspect_pdf(self.path), {"title":"Test paper", "pages":2})
        self.assertEqual(papers.page_sizes(self.path), [(600,800),(800,600)])
        first, second = papers.full_text(self.path)
        self.assertIn("A centered title", first)
        self.assertIn("First learn a long embedding across lines.", first)
        self.assertLess(first.index("another."), first.index("next column"))
        self.assertEqual(second, "")
        self.assertEqual(papers.page_data(self.path, 2)["blocks"], [])
        self.assertEqual(self.path.read_bytes(), original)
        for n in [0, -1, 3, 1.5]:
            with self.assertRaisesRegex(ValueError, "页码"):
                papers.page_data(self.path, n)

    def test_staggered_ocr(self):
        words = [dict(text=side+str(i), box=[x, y+i*20, x+230, y+i*20+12])
                 for i in range(4) for side,x,y in (("right",315,50), ("left",52,40))]
        blocks = papers.layout_words(600, 800, words[::-1])["blocks"]
        self.assertEqual(" ".join(b["text"] for b in blocks),
                         "left0 left1 left2 left3 right0 right1 right2 right3")

    def test_rotated_crop_and_pixels_match(self):
        with pdf.open() as doc:
            for rotation in (0, 90, 180, 270):
                page = doc.new_page(width=420, height=600)
                page.insert_text((125, 200), "Test", fontsize=20)
                page.set_cropbox(pdf.Rect(60, 40, 380, 540))
                page.set_rotation(rotation)
            doc.save(self.path)
        for n in range(1, 5):
            image = pdf.Pixmap(papers.render(self.path, n))
            data = papers.page_data(self.path, n)
            word = data['blocks'][0]['lines'][0]['words'][0]
            self.assertEqual(word['text'], 'Test')
            sx, sy = image.width/data['width'], image.height/data['height']
            x0,y0,x1,y1 = word['box']
            pixels = [image.pixel(x, y)[0] for x in range(int(x0*sx),int(x1*sx),4)
                      for y in range(int(y0*sy),int(y1*sy),4)]
            self.assertLess(min(pixels),50)
            self.assertLessEqual(image.height,2601)

    def test_bad_input_and_encryption(self):
        self.path.write_bytes(b"This is not a PDF")
        with self.assertRaises(ValueError):
            papers.inspect_pdf(self.path)
        with pdf.open() as doc:
            doc.new_page()
            doc.save(self.path, encryption=pdf.PDF_ENCRYPT_AES_256, owner_pw='owner', user_pw='test')
        with self.assertRaisesRegex(ValueError, '加密'):
            papers.inspect_pdf(self.path)


if __name__ == "__main__":
    unittest.main()
