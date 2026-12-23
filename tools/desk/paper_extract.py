"""Read-only PDF rendering and reading order. Coordinates are in displayed page space."""
from contextlib import contextmanager
from pathlib import Path
import math
import re
import threading

import pymupdf as pdf
import paper_math


class _PdfError(ValueError):
    """Messages safe to return to the reader."""


MAX_BYTES = 128 * 1024**2
MAX_PAGES = 500
MAX_WORDS = 12_000
MAX_TEXT = 4_000_000
# MuPDF objects must never be used concurrently by the desktop server's workers.
_lock = threading.RLock()


@contextmanager
def _document(path):
    try:
        with _lock:
            path = Path(path)
            if not path.is_file():
                raise _PdfError("PDF 文件不存在，请检查本地附件。")
            if path.stat().st_size > MAX_BYTES:
                raise _PdfError("PDF 超过 128 MB，请拆分后导入。")
            with pdf.open(path, filetype="pdf") as doc:
                if not doc.is_pdf or not doc.page_count:
                    raise _PdfError("文件不是有效的 PDF。")
                if doc.needs_pass:
                    raise _PdfError("PDF 已加密，请先解锁后导入。")
                if doc.page_count > MAX_PAGES:
                    raise _PdfError("PDF 超过 500 页，请拆分后导入。")
                yield doc
    except _PdfError:
        raise
    except (OSError, RuntimeError, ValueError, OverflowError, IndexError, TypeError) as exc:
        raise _PdfError("无法读取 PDF，请检查文件是否完整或可访问。") from exc


def inspect_pdf(path):
    with _document(path) as doc:
        title = " ".join((doc.metadata.get("title") or "").split())
        if not title or title.casefold() in ("untitled", "unknown") or title.startswith("Microsoft Word -"):
            title = Path(path).stem
        return dict(title=title[:500], pages=doc.page_count)


def _page(doc, number):
    if type(number) is not int or not 1 <= number <= doc.page_count:
        raise _PdfError("页码超出论文范围。")
    page = doc[number - 1]
    width, height = page.rect.width, page.rect.height
    if not (1 <= width <= 20_000 and 1 <= height <= 20_000):
        raise _PdfError("该页尺寸异常，无法显示。")
    return page


def page_sizes(path):
    """Reserve space for each displayed page without rasterizing the document."""
    with _document(path) as doc:
        return [(r.width, r.height) for r in (p.rect for p in doc)]


def render(path, number, formula=None):
    """A bounded PNG, including annotations but never interactive actions."""
    with _document(path) as doc:
        page = _page(doc, number)
        w, h = page.rect.width, page.rect.height
        scale = min(1800 / w, 2600 / h)
        clip = None
        if formula is not None:
            # Render just the original equation at high DPI, never a whole
            # enlarged page. Only accept an index into our own detected boxes.
            found = next((f for f in _read(page).get('formulas', ()) if f['from'] == formula), None)
            if not found:
                raise _PdfError("未找到该公式。")
            clip = (pdf.Rect(found['box']) + (-1, -1, 1, 1)) & page.rect
            scale = min(7, 2400 / clip.width, 720 / clip.height)
        pixmap = page.get_pixmap(matrix=pdf.Matrix(scale, scale), clip=clip, colorspace=pdf.csRGB, alpha=False)
        return pixmap.tobytes("png")


def _cy(word):
    return (word["box"][1] + word["box"][3]) / 2


def _height(word):
    return word["box"][3] - word["box"][1]


def _rows(words):
    # PDF painting order often interleaves the columns or even individual glyphs.
    rows = []
    for word in sorted(words, key=_cy):
        if not rows or _cy(word) - _cy(rows[-1][0]) > .42 * max(_height(word), _height(rows[-1][0])):
            rows.append([])
        rows[-1].append(word)
    for row in rows:
        row.sort(key=lambda word: word["box"][0])
    return rows


def _gutter(rows, width):
    """Vote for gaps repeated near the middle; ignore isolated gaps in ordinary prose."""
    # Scan ~1/5 of the page. A typical double column page has a gutter near 3% wide.
    candidates = [width * i / 200 for i in range(80, 121)]
    votes = [0] * len(candidates)
    for row in rows:
        for left, right in zip(row, row[1:]):
            x, y = left["box"][2], right["box"][0]
            minimum = max(width * .009, .65 * min(_height(left), _height(right)))
            if y - x < minimum or y < width * .4 or x > width * .6:
                continue
            for i, cut in enumerate(candidates):
                if x + minimum / 3 <= cut <= y - minimum / 3:
                    votes[i] += 1
    best = max(range(len(votes)), key=lambda i: (votes[i], -abs(i - 20)))
    if votes[best] >= max(2, len(rows) * .08):
        return candidates[best]
    # Baselines may be staggered across columns: look for recurring left and
    # right extents with a shared band of empty space between them.
    for cut in sorted(candidates, key=lambda x: abs(x - width / 2)):
        left = right = 0
        for row in rows:
            x0, x1 = row[0]["box"][0], row[-1]["box"][2]
            if x1 - x0 < .12 * width:
                continue
            if .007 * width < cut - x1 < .12 * width:
                left += 1
            if .007 * width < x0 - cut < .12 * width:
                right += 1
        if min(left, right) >= max(2, len(rows) * .12):
            return cut
    return None


def _columns(rows, cut):
    if cut is None:
        yield rows
        return
    # A full-width title or caption separates independent column regions.
    left, right, wide = [], [], []
    for row in rows:
        i = next((i for i, w in enumerate(row) if w["box"][0] >= cut), len(row))
        crosses = i and row[i - 1]["box"][2] > cut
        if crosses or (0 < i < len(row) and row[i]["box"][0] - row[i-1]["box"][2] <
                       .5 * min(_height(row[i]), _height(row[i-1]))):
            if left or right:
                yield left
                yield right
                left, right = [], []
            wide.append(row)
        else:
            if wide:
                yield wide
                wide = []
            if i:
                left.append(row[:i])
            if i < len(row):
                right.append(row[i:])
    yield left
    yield right
    yield wide


_LABEL = re.compile(r"(?:(?:\d+(?:\.\d+)*|[IVX]+)\.?\s+)?(?:abstract|introduction|background|motivation|related works?|methods?|methodology|experiments?|results|limitations?|future work|conclusions?|references)[:.]?",re.I)


def _paragraphs(rows):
    block = []
    for row in rows:
        if block:
            last = block[-1][0]
            height = max(_height(row[0]), _height(last))
            heading = (len(block[-1]) <= 8 and all(w["text"].isupper() or w["text"][0].isdigit()
                                                   for w in block[-1]))
            if (_LABEL.fullmatch(" ".join(w["text"] for w in block[-1]))
                    or _LABEL.fullmatch(" ".join(w["text"] for w in row))
                    or (heading and not all(w["text"].isupper() for w in row))
                    or _cy(row[0]) - _cy(last) > 1.52 * height
                    or min(_height(row[0]), _height(last)) < .74 * height
                    or (row[0]["box"][0] > last["box"][0] + .7 * height
                        and block[-1][-1]["text"].endswith((".", "!", "?")))):
                yield block
                block = []
        block.append(row)
    if block:
        yield block


def _mark_spacing(line):
    """Keep every hit box; mark only gaps that should disappear in running text."""
    def gap(i):
        a, b = line[i - 1], line[i]
        return (b["box"][0] - a["box"][2]) / min(_height(a), _height(b))

    # A punctuation mark can have a box of its own. Group it with its neighbour
    # before checking numbers, so both "6, 858" and "6 , 858" work.
    groups = []
    for i, word in enumerate(line):
        text = word["text"]
        if i and gap(i) <= .32 and (text in {",", ".", ";", ":", "!", "?", "%", ")", "]", "}"}
                                    or line[i - 1]["text"] in {"(", "[", "{"}):
            word["tight"] = True
            groups[-1][1] += text
        else:
            groups.append([i, text])

    # TeX adds a thin space after a comma in math mode. Inspect the entire
    # numeric run: a list like (42, 77, 100, 200) can have the same thin gaps.
    start = 0
    while start < len(groups):
        end = start
        while (end + 1 < len(groups) and re.search(r"\d,$", groups[end][1])
               and groups[end + 1][1][0].isdigit()):
            end += 1
        if end > start and re.search(r"(?<![\w.,])\d{1,3},$", groups[start][1]):
            tail = groups[start + 1:end + 1]
            if all(gap(i) <= .22 and re.match(r"\d{3}(?!\d)", text) for i, text in tail):
                for i, _ in tail:
                    line[i]["tight"] = True
        start = end + 1


def _text(lines):
    raw = "\n".join("".join(("" if i == 0 or w.get("tight") else " ") + w["text"]
                            for i, w in enumerate(line)) for line in lines)
    # Keep the original word boxes intact even if a token straddles two lines.
    return re.sub(r"(?<=[A-Za-z])[-\u00ad]\n(?=[a-z])", "", raw).replace("\n", " ")


def layout_words(width, height, words):
    """OCR may supply pixel coordinates provided width/height use the same space."""
    clean = []
    seen = set()
    for word in words:
        x0, y0, x1, y1 = word["box"]
        text = word["text"].strip()
        if not text or not all(math.isfinite(v) for v in word["box"]):
            continue
        box = [round(v, 2) for v in (max(0, x0), max(0, y0), min(width, x1), min(height, y1))]
        if box[0] >= box[2] or box[1] >= box[3]:
            continue
        token = (text, *map(round, box))
        if token not in seen:
            clean.append(dict(text=text, box=box))
            seen.add(token)
        if len(clean) > MAX_WORDS:
            raise _PdfError("单页文字过多，请尝试拆分页面。")
    rows = _rows(clean)
    blocks = []
    for column in _columns(rows, _gutter(rows, width)):
        for part in _paragraphs(column):
            for line in part:
                _mark_spacing(line)
            blocks.append(dict(lines=[dict(words=line) for line in part], text=_text(part)))
    return dict(width=width, height=height, blocks=blocks)


def _read(page):
    width, height = page.rect.width, page.rect.height
    flags = pdf.TEXTFLAGS_WORDS & ~pdf.TEXT_PRESERVE_LIGATURES
    items = page.get_text("words", flags=flags)
    if len(items) > MAX_WORDS:
        raise _PdfError("单页文字过多，请尝试拆分页面。")
    matrix = page.rotation_matrix
    words = []
    # Do not insert fragments of the vertical arXiv stamp into body paragraphs.
    stamps = {b for *_, text, b, line, word in items if text.lower().startswith("arxiv:")}
    for x0, y0, x1, y1, text, b, *_ in items:
        rect = pdf.Rect(x0, y0, x1, y1) * matrix
        if b in stamps and (rect.x1 < .08 * width or rect.x0 > .92 * width):
            continue
        words.append(dict(text=text, box=list(rect)))
    data = layout_words(width, height, words)
    paper_math.annotate(page, data)
    if data.get("formulas"):
        for block in data["blocks"]:
            block["text"] = _text([line["words"] for line in block["lines"]])
    return data


def page_data(path, number):
    with _document(path) as doc:
        return _read(_page(doc, number))


def full_text(path):
    texts, total = [], 0
    with _document(path) as doc:
        for n in range(1, doc.page_count + 1):
            page = _read(_page(doc, n))
            text = "\n\n".join(b["text"] for b in page["blocks"])
            total += len(text)
            if total > MAX_TEXT:
                raise _PdfError("全文太长，请拆分论文后再提问。")
            texts.append(text)
    return texts
