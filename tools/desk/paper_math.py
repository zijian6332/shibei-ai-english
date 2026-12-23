"""Recover simple inline and displayed maths from PDF glyphs, without raster OCR.

Each range keeps both word indices and a rectangle so
the reader can show the typeset source when linear transcription is ambiguous.
"""

import re
import unicodedata
from collections import Counter, defaultdict, namedtuple

import pymupdf as pdf

_GREEK = dict(
    zip(
        "αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩ",
        [
            "alpha",
            "beta",
            "gamma",
            "delta",
            "epsilon",
            "zeta",
            "eta",
            "theta",
            "iota",
            "kappa",
            "lambda",
            "mu",
            "nu",
            "xi",
            "omicron",
            "pi",
            "rho",
            "sigma",
            "tau",
            "upsilon",
            "phi",
            "chi",
            "psi",
            "omega",
            "Gamma",
            "Delta",
            "Theta",
            "Lambda",
            "Xi",
            "Pi",
            "Sigma",
            "Upsilon",
            "Phi",
            "Psi",
            "Omega",
        ],
    )
)
_GREEK.pop("ο")
_SYMBOLS = {
    **_GREEK,
    "Ω": "Omega",
    "∅": "varnothing",
    "∈": "in",
    "∼": "sim",
    "≈": "approx",
    "∑": "sum",
    "∫": "int",
    "∏": "prod",
    "≥": "geq",
    "≤": "leq",
    "≠": "neq",
    "×": "times",
    "±": "pm",
    "∞": "infty",
    "·": "cdot",
    "∇": "nabla",
    "∂": "partial",
    "∝": "propto",
    "→": "to",
    "∣": "mid",
    "∉": "notin",
    "ϵ": "varepsilon",
    "ϕ": "varphi",
    "∧": "land",
    "∨": "lor",
    "⊂": "subset",
    "⊆": "subseteq",
}
_REL = re.compile("[=<>∈∼≈≥≤≠∑∫∏→∝∇∂⊆]")
_MATH = re.compile("[α-ωΓΔΘΛΞΠΣΥΦΨΩΩ∅ℒℝℎ𝔼𝒟∈∼≈≥≤≠∑∫∏→∝∇∂∞⊆\U0001d400-\U0001d7ff]")
_FONT = re.compile(
    r"CMMI|CMSY|CMEX|MSBM|MathItalic|CambriaMath|STIX.*Math|NewTXMI|Libertin(?:us|e)Math", re.IGNORECASE
)
_OP = re.compile(r"(?<![A-Za-z])(log|exp|sin|cos|tan|max|min|lim|ln)(?![A-Za-z])")
_Glyph = namedtuple("_Glyph", "cx cy char baseline size font left right")


def _glyph_index(page):
    # Spatial bins avoid comparing every glyph with every word on dense pages.
    cells = defaultdict(list)
    flags = pdf.TEXTFLAGS_WORDS & ~pdf.TEXT_PRESERVE_LIGATURES
    for block in page.get_text("rawdict", flags=flags)["blocks"]:
        for line in block.get("lines", ()):
            if line["dir"][0] < 0.99:
                continue
            for span in line["spans"]:
                font, size = span["font"], span["size"]
                for ch in span["chars"]:
                    if ch["c"].isspace():
                        continue
                    x, y, r, b = ch["bbox"]
                    cx, cy = (x + r) / 2, (y + b) / 2
                    cells[int(cx // 24), int(cy // 12)].append(
                        _Glyph(cx, cy, ch["c"], ch["origin"][1], size, font, x, r)
                    )
    return cells


def _glyphs(cells, word):
    x, y, r, b = word["box"]
    if r - x > 4096 or b - y > 1024:
        return []
    result = sorted(
        (
            g
            for i in range(int(x // 24), int(r // 24) + 1)
            for j in range(int(y // 12), int(b // 12) + 1)
            for g in cells.get((i, j), ())
            if x <= g.cx <= r and y <= g.cy <= b
        ),
        key=lambda g: g.cx,
    )
    # Prefer the PDF's own order for overlapping superscript/subscript pairs.
    if "".join(g.char for g in result) != word["text"]:
        by_char = defaultdict(list)
        for g in result:
            by_char[g.char].append(g)
        if any(len(by_char[ch]) < count for ch, count in Counter(word["text"]).items()):
            return []
        result = [by_char[ch].pop(0) for ch in word["text"]]
    return result


def _letter(ch, font):
    if "\U0001d400" <= ch <= "\U0001d7ff" or ch == "ℎ":
        name = unicodedata.name(ch, "")
        ch = unicodedata.normalize("NFKC", ch)
        if "DOUBLE-STRUCK" in name:
            return r"\mathbb{" + ch + "}"
        if "SCRIPT" in name:
            return r"\mathcal{" + ch + "}"
    if ch.isascii() and ch.isupper():
        if "CMSY" in font:
            return "\\mathcal{" + ch + "}"
        if "MSBM" in font:
            return "\\mathbb{" + ch + "}"
    if ch in _SYMBOLS:
        return "\\" + _SYMBOLS[ch] + " "
    if ch in "ℒ𝒟ℝ𝔼":
        return {"ℒ": r"\mathcal{L}", "𝒟": r"\mathcal{D}", "ℝ": r"\mathbb{R}", "𝔼": r"\mathbb{E}"}[ch]
    if ch in "{}%&#_$":
        return "\\" + ch
    return {"−": "-", "∗": "*"}.get(ch, ch)


def _restore_spacing(words, cells):
    # TeX can switch fonts without recording a space, e.g. "∈Ωis".
    groups = []
    out = []
    for word in words:
        group = _glyphs(cells, word)
        for i in range(1, len(group)):
            left, right = group[i - 1], group[i]
            if (
                _MATH.match(left.char)
                and re.match("[A-Za-z]{2}", word["text"][i:])
                and right.left - left.right > 0.16 * right.size
                and left.font != right.font
            ):
                x, y, r, b = word["box"]
                out.append({"text": word["text"][:i], "box": [x, y, round(left.right, 2), b]})
                groups.append(group[:i])
                word = {"text": word["text"][i:], "box": [round(right.left, 2), y, r, b]}
                group = group[i:]
                break
        groups.append(group)
        out.append(word)
    words[:] = out
    return groups


def _script(glyphs, base):
    # A smaller run below the baseline belongs to the last atom, possibly
    # inside another script, e.g. a sample index under an expectation.
    stack = [base]
    tex, plain = "", ""
    for g in glyphs:
        ch, y, size, font = g.char, g.baseline, g.size, g.font
        while len(stack) > 1:
            parent_y, parent_size = stack[-2]
            prev_y = stack[-1][0]
            if (
                size < 0.9 * parent_size
                and (prev_y - parent_y) * (y - parent_y) > 0
                and abs(y - parent_y) > 0.06 * parent_size
            ):
                break
            stack.pop()
            tex += "}"
            plain += "}"
        py, ps = stack[-1]
        if size < 0.9 * ps and abs(y - py) > 0.07 * ps:
            op = "_{" if y > py else "^{"
            stack.append((y, size))
            tex += op
            plain += op
        tex += _letter(ch, font)
        plain += ch
    tex += "}" * (len(stack) - 1)
    plain += "}" * (len(stack) - 1)
    tex = re.sub(r" (?=[^a-zA-Z]|$)", "", tex)
    tex = _OP.sub(lambda m: "\\" + m.group() + " ", tex)
    return re.sub(r"([_^])\{([^{}])\}", r"\1\2", plain), tex.rstrip()


def _ranges(words, glyphs):
    def math(i):
        text = words[i]["text"]
        group = glyphs[i]
        if re.match(r"\.?\d+[\U0001d400-\U0001d7ff]+$", text):
            return False  # significance markers on table scores
        if _MATH.search(text) or any(g.char.isalpha() and _FONT.search(g.font) for g in group):
            return True
        if group and re.fullmatch(r"[a-zA-Z]\w*[.,]?", text):
            if len(text.strip("., ")) == 1 and "Italic" in group[0].font:
                return True
            if (
                2 <= len(group) <= 5
                and group[1].size < 0.9 * group[0].size
                and (abs(group[1].baseline - group[0].baseline) > 0.07 * group[0].size)
            ):
                return True
        return bool(re.fullmatch(r"[a-zA-Z]\d*[=<>][a-zA-Z0-9.]+", text))

    flags = [math(i) for i in range(len(words))]
    # Include operands adjacent to an operator even in ordinary Roman fonts.
    for i, w in enumerate(words):
        if not _REL.search(w["text"]):
            continue
        if i and _REL.match(w["text"]) and re.fullmatch(r"[A-Za-z]\d*", words[i - 1]["text"]):
            flags[i - 1] = True
        if (
            i + 1 < len(words)
            and _REL.match(w["text"][-1])
            and re.fullmatch(r"(?:[A-Za-z]|[-−+]?\d+(?:\.\d+)?%?)[.,;]?", words[i + 1]["text"])
        ):
            flags[i + 1] = True
    line = " ".join(w["text"] for w in words)
    if (
        _REL.search(line)
        and not any(
            re.search("[a-zA-Z]{3,}", w["text"]) and not flags[i] and not _OP.search(w["text"])
            for i, w in enumerate(words)
        )
        and (any(flags) or re.search(r"[A-Za-z].*=.*[A-Za-z0-9]", line))
    ):
        yield 0, len(words) - 1, True
        return
    i = 0
    while i < len(words):
        if not flags[i]:
            i += 1
            continue
        start = i
        while i + 1 < len(words):
            if flags[i + 1]:
                i += 1
            elif (
                i + 2 < len(words)
                and flags[i + 2]
                and re.fullmatch("[=+−*/<>×,:-]", words[i + 1]["text"])
            ):
                i += 2
            else:
                break
        if any(ch.isalpha() or ch == "∅" for w in words[start : i + 1] for ch in w["text"]):
            yield start, i, False
        i += 1


def annotate(page, data):
    if page.rotation or not data["blocks"]:
        return
    cells = _glyph_index(page)
    formulas = []
    index = 0
    for block in data["blocks"]:
        for line in block["lines"]:
            words = line["words"]
            glyphs = _restore_spacing(words, cells)
            bases = Counter((round(g.baseline, 1), round(g.size, 1)) for group in glyphs for g in group)
            if not bases:
                index += len(words)
                continue
            base = max(bases, key=lambda b: bases[b] * b[1] ** 2)
            for a, b, display in _ranges(words, glyphs):
                tex = []
                boxes = []
                for i in range(a, b + 1):
                    w = words[i]
                    boxes.append(w["box"])
                    if glyphs[i]:
                        w["text"], token = _script(glyphs[i], base)
                    else:
                        token = "".join(_letter(ch, "") for ch in w["text"]).strip()
                    tex.append(token)
                rect = [
                    min(x[0] for x in boxes),
                    min(x[1] for x in boxes),
                    max(x[2] for x in boxes),
                    max(x[3] for x in boxes),
                ]
                latex = re.sub(r" (?=[_^,;])", "", " ".join(tex)).rstrip(".,;: ")
                if not latex or len(latex) > 2400:
                    continue
                formulas.append(
                    {
                        "from": index + a,
                        "to": index + b,
                        "box": rect,
                        "display": display,
                        "tex": latex,
                        "uncertain": not all(glyphs[a : b + 1])
                        or bool(re.search("[�√∑∫∏]", "".join(w["text"] for w in words[a : b + 1]))),
                    }
                )
            index += len(words)
    if formulas:
        data["formulas"] = formulas
