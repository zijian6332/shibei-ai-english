"""Find the paper's own chapter titles using PDF bookmarks and on-page headings."""
from collections import Counter, defaultdict
import re

import pymupdf as pdf

import paper_extract as extract

_NUM = r"(?:[1-9]\d?|[IVX]{1,6})[.、)]?"
_LEADING = re.compile(r"^" + _NUM + r"\s+")
_SUB = re.compile(r"^\d+\.\d+")
_RULES = (
    ("abstract", r"abstract|摘\s*要"),
    ("intro", r"introduction(?:\s+and\s+.*)?|引言|绪论|导论"),
    ("related", r".*\brelated (?:work|works|research)|literature review|相关工作|相关研究"),
    ("conclusion", r".*\bconclusions?(?:\s+and\s+.*)?|结论.*|总结.*"),
    ("limitations", r"(?:.*\band )?limitations?(?:\s+and\s+.*)?|局限性.*|研究局限.*"),
    ("future", r"(?:.*\band )?future (?:work|directions|research)|未来工作|未来展望"),
    ("experiments", r".*\b(?:experiments?|evaluation|results|experimental setup|case stud(?:y|ies))(?:\s+.*)?|实验.*|评估.*"),
    ("method", r"(?:the |our |proposed |research |materials and )?(?:method(?:s|ology)?|approach|framework|model architecture)(?:\s+.*)?|方法.*|研究方法.*|模型架构.*"),
)


def _kind(title):
    name = _LEADING.sub("", title).strip(" ：:.").casefold()
    for kind, pattern in _RULES:
        if re.fullmatch(pattern, name):
            return kind
    return "other"


def _key(title):
    return re.sub(r"[\W_]+", "", _LEADING.sub("", title).casefold())


def _lines(page):
    """Keep font evidence without extracting images. Join separate section numbers."""
    flags = pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES & ~pdf.TEXT_PRESERVE_LIGATURES
    sizes = Counter()
    lines = []
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", ()):
            if line["dir"][0] < .95:
                continue
            spans = line["spans"]
            title = " ".join("".join(s["text"] for s in spans).split())
            if not title:
                continue
            first = next(s for s in spans if s["text"].strip())
            size = first["size"]
            sizes[round(size, 1)] += len(title)
            x0, top, x1, _ = line["bbox"]
            bold = bool(first["flags"] & 16)
            if lines:
                prev, _, _, rect = lines[-1]
                if (re.fullmatch(_NUM + r"|\d+\.\d+(?:\.\d+)*", prev)
                        and abs(rect.y0-top) < size * .35 and -1 <= x0-rect.x1 < 3 * size):
                    title = prev + " " + title
                    x0 = rect.x0
                    lines.pop()
            lines.append((title, size, bold, pdf.Rect(x0, top, x1, line["bbox"][3])))
    body_size = sizes.most_common(1)[0][0] if sizes else 0
    return lines, body_size


def _method_description(title, following):
    """Require explicit evidence about the proposed approach, not just its title."""
    name = _LEADING.sub("", title).casefold()
    text = " ".join(t for t, _, _, _ in following).casefold()[:420]
    if re.search(r"\b(?:we (?:then )?(?:describe|introduce|present|propose)|our proposed)"
                 r"\b.{0,65}\b(?:method|approach|architecture|framework|algorithm|paradigm)\b", text):
        return True
    if not name or not text.startswith(name + " "):
        return False
    return bool(re.match(r" (?:is (?:a|an|our) .{0,45}\b(?:method|approach|framework|algorithm|paradigm)\b"
                         r"|consists of )", text[len(name):]))


def _headings(page, n, bookmark_keys=()):
    lines, body = _lines(page)
    # Do not anchor jumps to a contents listing or its dotted leaders.
    if (any(re.fullmatch(r"(?:table of )?contents|目\s*录", t, re.I) for t, *_ in lines[:10])
            or sum(bool(re.search(r"\.(?:\s*\.){2,}\s*\d+$", t)) for t, *_ in lines) > 2):
        return
    line_counts = Counter(round(row[3].y0) for row in lines)
    for idx, (title, size, bold, rect) in enumerate(lines):
        if line_counts[round(rect.y0)] > 2:
            continue  # Table column labels, not chapters.
        if n <= 3 and re.match(r"^abstract\s*[:.‐—–-]", title, re.I):
            title = title[:8]
        elif len(title) > 130 or len(title.split()) > 18 or _SUB.match(title):
            continue
        key = _key(title)
        if not key or re.search(r"\.\s*\.\s*\.|^\d+$", title):
            continue
        if not (bold or size >= 1.08 * body or title.isupper()):
            continue
        if size < body * .96 or title.endswith(("-", "‐", ";", ",")):
            continue
        kind = _kind(title)
        numbered = bool(_LEADING.match(title))
        if (not numbered and kind == "other" and key not in bookmark_keys and
                not re.fullmatch(r"references|acknowledg(?:e)?ments?|discussion|background|appendix|参考文献|致谢", title, re.I)):
            continue
        # Avoid false labels in running prose, table captions, and reference entries.
        if re.search(r"^(?:table|figure|fig\.|algorithm|appendix)\s+\d|[;,]$", title, re.I):
            continue
        physical = rect * page.rotation_matrix
        x = physical.x0 / page.rect.width
        y = physical.y0 / page.rect.height
        if not 0 <= x <= 1 or not .035 <= y <= .97:
            continue
        if not numbered and n == 1 and kind == "other" and size > body * 1.85:
            continue  # oversized front-page title
        if kind == "other" and (numbered or key in bookmark_keys) and _method_description(title, lines[idx+1:idx+9]):
            kind = "method"
        yield dict(title=title, kind=kind, page=n, x=round(x, 5), y=round(y, 5))


def sections(path):
    """Bookmarks define the high-level order. Never fabricate a missing heading."""
    with extract._document(path) as doc:
        try:
            entries = doc.get_toc()
        except (RuntimeError, ValueError):
            entries = []
        marks = [(level, " ".join(title.split()), n) for level, title, n in entries
                 if 1 <= n <= doc.page_count and 0 < len(title.strip()) <= 180]
        top = min((level for level, _, _ in marks), default=1)
        if sum(level == top for level, _, _ in marks) == 1 and any(level == top+1 for level, _, _ in marks):
            top += 1  # Some generators wrap all chapters in a title bookmark.
        bookmarks = [(title, n) for level, title, n in marks if level == top and _key(title)]
        candidates = []
        indexed = len(bookmarks) >= 3
        bookmark_keys = {_key(title) for title, _ in bookmarks}
        # A page break can leave a PDF destination just before the real heading.
        # Read neighbouring pages even for late chapters in long documents.
        pages = {n + delta for _, n in bookmarks for delta in range(-2, 3)}
        for n in range(1, doc.page_count + 1):
            if indexed and n not in pages and n > 10:
                continue
            candidates.extend(_headings(extract._page(doc, n), n, bookmark_keys))

        # Named PDF destinations can use bottom-up coordinates. Only scroll to a
        # precise y when it is backed by a physical heading on the target page.
        by_title = defaultdict(list)
        for candidate in candidates:
            by_title[_key(candidate["title"])].append(candidate)
        result = []
        seen = set()
        for title, n in bookmarks:
            key = _key(title)
            matches = [c for c in by_title[key] if abs(c["page"] - n) <= 2]
            if matches:
                # Prefer actual chapter numbers over a repeated running title.
                best = min(matches, key=lambda c: (not _LEADING.match(c["title"]), abs(c["page"] - n)))
                row = dict(best, title=title)
            else:
                row = dict(title=title, page=n, kind=_kind(title), x=0, y=0)
            position = (row["page"], key)
            if position not in seen:
                seen.add(position)
                result.append(row)
        names = {_key(s["title"]) for s in result}
        for row in candidates:
            key = _key(row["title"])
            if key in names:
                continue
            if indexed and row["kind"] not in ("abstract", "intro", "method", "future", "limitations"):
                continue
            if (indexed and row["kind"] != "abstract" and not _LEADING.match(row["title"])
                    and len(row["title"].split()) > 5):
                continue
            if row["kind"] == "abstract" and row["page"] > 3:
                continue
            names.add(key)
            result.append(row)
        result.sort(key=lambda s: (s["page"], s["kind"] != "abstract"))
        return result[:120]
