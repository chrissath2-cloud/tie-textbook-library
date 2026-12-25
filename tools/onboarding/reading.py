"""Second reading of every page, comparison of the readings, and a first draft in the page text format.

Three independent sources are compared letter by letter: two reading programs and, where the PDF has one, its own hidden text.
The result is a draft. The text of the book is right only after somebody has compared every page with its picture."""
import collections
import difflib
import re
import unicodedata

from .base import OCR_LANGUAGE, ROOT, Stop, discover

QUOTES = {"‘": "'", "’": "'", "“": '"', "”": '"', "´": "'", "`": "'", "–": "-", "—": "-", "−": "-", "，": ",", "：": ":", "（": "(", "）": ")", "；": ";", "。": ".", "？": "?", "！": "!", "…": "..."}
ITEM = re.compile(r"^(\d{1,2}\.|\([a-z]{1,4}\)|\([ivx]+\))(\s|$)")
CHAPTER = re.compile(r"^(chapter\s+\w+|sura\s+ya\s+\w+)\s*:?$", re.I)
CAPTION = re.compile(r"^(Figure|Fig\.?|Kielelezo|Picha|Mchoro|Table|Jedwali|Diagram|Map|Ramani)\s*(namba|na\.?|ya|la)?\s*\d+(\.\d+)*\s*(\([a-z]\))?\s*([:.]|$)", re.I)
IS_TABLE = re.compile(r"^(Table|Jedwali)", re.I)


def plain(s):
    return "".join(QUOTES.get(c, c) for c in unicodedata.normalize("NFKC", s))


# ---------------------------------------------------------------- the readings


def second_reading(book, say=print):
    """RapidOCR on the page pictures. Slow, so every page is kept as soon as it is done."""
    if book.language not in ("en", "sw", "fr", "zh"):
        return {}                                           # this program reads only Latin and Chinese letters
    from rapidocr_onnxruntime import RapidOCR
    have, engine = book.load("readings/rapid.json", {}), None
    todo = [p for p in book.pages if f"{p['file']}-{p['page']:03d}" not in have]
    for i, p in enumerate(todo, 1):
        engine = engine or RapidOCR()
        r, _ = engine(str(book.picture(p)))
        have[f"{p['file']}-{p['page']:03d}"] = [([[round(float(a), 1) for a in q] for q in b], t, round(float(c), 3)) for b, t, c in (r or [])]
        if i % 10 == 0 or i == len(todo):
            book.save("readings/rapid.json", have)
            say(f"  second reading: {i} of {len(todo)} pages")
    return have


def own_text(book, say=print):
    """The text that the PDF itself carries, word by word with its place"""
    import pdfplumber
    from .base import WIDTH
    have = book.load("readings/own.json", {})
    for s in book.sources:
        todo = [p for p in book.pages if p["file"] == s["file"] and f"{p['file']}-{p['page']:03d}" not in have]
        if not todo:
            continue
        with pdfplumber.open(book.job.original(s)) as pdf:
            for p in todo:
                pg = pdf.pages[p["page"] - 1]
                k, words = WIDTH / float(pg.width), []
                for w in pg.extract_words(use_text_flow=True, keep_blank_chars=False):
                    words.append((w["text"], round(w["x0"] * k, 1), round(w["top"] * k, 1), round(w["x1"] * k, 1), round(w["bottom"] * k, 1)))
                have[f"{p['file']}-{p['page']:03d}"] = words
                pg.close()
        book.save("readings/own.json", have)
    return have


class Readings:
    def __init__(self, book):
        self.t, self.r, self.o = book.load("readings/tesseract.json", {}), book.load("readings/rapid.json", {}), book.load("readings/own.json", {})

    def page(self, p):
        k = f"{p['file']}-{p['page']:03d}"
        t = [(w[0], w[2], w[3], w[2] + w[4], w[3] + w[5], n, w[1]) for n, w in enumerate(self.t.get(k, {}).get("words", []))]
        o = [(*w, n, 100) for n, w in enumerate(self.o.get(k, []))]
        return self.r.get(k, []), t, o

    def texts(self, p):
        """The whole page as each source read it"""
        r, t, o = self.page(p)
        out = {}
        if r:
            out["rapid"] = " ".join(x[1] for x in r)
        if t:
            out["tesseract"] = " ".join(w[0] for w in t)
        if o:
            out["own"] = " ".join(w[0] for w in o)
        return out


# ---------------------------------------------------------------- comparing them


def on_line(ws, b):
    """The words of one source that lie on this line"""
    x0, y0, x1, y1 = b
    h = y1 - y0
    c = [w for w in ws if y0 - h * .1 <= (w[2] + w[4]) / 2 <= y1 + h * .1 and (w[4] - w[2]) < h * 1.9 and x0 - 8 <= (w[1] + w[3]) / 2 <= x1 + 8]
    return " ".join(w[0] for w in sorted(c, key=lambda w: w[1]))


def vote(cands):
    """cands: [(text, weight, how far its spaces can be trusted)] -> (text without spaces, doubts, evidence for spaces)"""
    C = [(re.sub(r"\s+", " ", t).strip(), w, s) for t, w, s in cands if t.strip()]
    if not C:
        return "", [], {}
    N = [(t.replace(" ", ""), w) for t, w, _ in C]
    fit = lambda a: sum(w * difflib.SequenceMatcher(None, plain(a), plain(b), False).ratio() for b, w in N)
    P = N[max(range(len(N)), key=lambda i: fit(N[i][0]) + .01 * N[i][1])][0]
    n = len(P)
    at, gap, space, total = [collections.Counter() for _ in range(n)], [collections.Counter() for _ in range(n + 1)], [[0, 0] for _ in range(n + 1)], 0
    for t, w, trust in C:
        c, where, j = t.replace(" ", ""), set(), 0
        for ch in t:
            if ch == " ":
                where.add(j)
            else:
                j += 1
        sm = difflib.SequenceMatcher(None, plain(P) if len(plain(P)) == n else P, plain(c) if len(plain(c)) == len(c) else c, False)
        if sm.ratio() < .55:
            continue
        total += w
        for op, a0, a1, b0, b1 in sm.get_opcodes():
            if op == "equal" or (op == "replace" and a1 - a0 == b1 - b0):
                for q in range(a1 - a0):
                    at[a0 + q][c[b0 + q]] += w
                    if q > 0 and op == "equal":
                        space[a0 + q][0 if b0 + q in where else 1] += w * (trust or .5) if b0 + q in where else w * trust
            elif op == "replace":
                at[a0][c[b0:b1]] += w
                for q in range(a0 + 1, a1):
                    at[q][""] += w
            elif op == "delete":
                for q in range(a0, a1):
                    at[q][""] += w
            else:
                gap[a0][c[b0:b1]] += w
            if 0 < a0 < n and b0 > 0 and op != "insert":
                space[a0][0 if b0 in where else 1] += w * (trust or .5) if b0 in where else w * trust
    if total <= 0:
        return P, [P], {}
    out, doubts, ev = "", [], {}
    for i in range(n + 1):
        if gap[i]:
            g, (top, tw) = sum(gap[i].values()), gap[i].most_common(1)[0]
            if g > total * .5 or (top in ".,;:?!" and tw >= total * .55):
                out += top
                if g < total * .75:
                    doubts.append("+" + top)
            elif g > total * .3:
                doubts.append("?+" + top)
        if i < n:
            if i:
                ev[len(out)] = tuple(space[i])
            groups = collections.Counter()
            for ch, w in at[i].items():
                groups[plain(ch)] += w
            best, bw = groups.most_common(1)[0]
            real = max((c for c in at[i] if plain(c) == best), key=lambda c: (c in "‘’“”–—" and bool(c), at[i][c]))
            out += real
            if bw < sum(groups.values()) * .62:
                doubts.append(" or ".join(repr(a) if a else "nothing" for a, _ in groups.most_common(3)))
    return out, doubts, ev


class Vocabulary:
    """How often a word stands in this book and in the checked books of the same language"""

    def __init__(self, book):
        self.c = collections.Counter()
        for d in book.load("readings/tesseract.json", {}).values():
            for w in d["words"]:
                if w[1] > 80:
                    self.add(w[0])
        for b in discover(ROOT):
            if b.identity["language"] == book.language:
                for p in b.parts:
                    for w in (b.folder / p["files"]["markdown"]["name"]).read_text(encoding="utf-8").split():
                        self.add(w)

    def add(self, w):
        m = re.fullmatch(r"[^\w]*([^\W\d_]+(?:[-'’][^\W\d_]+)*)[^\w]*", w)
        if m:
            self.c[m[1].lower()] += 1

    def score(self, tok):
        core = tok.strip("()[]{}.,;:?!'\"‘’“”-–—/…*")
        if not core:
            return -.6 if len(tok) > 1 else -.9
        if re.fullmatch(r"[^\W\d_]+(?:[-'’/][^\W\d_]+)*", core):
            f, n = min(self.c.get(q, 0) for q in core.lower().split("/")), len(core)
            s = 1.2 + .05 * n if f >= 6 else .7 + .05 * n if f >= 2 else .1 + .03 * n if f == 1 else -2.2 - .05 * n
            if n == 1 and core.lower() not in ("a", "i"):
                s = min(s, -1.6)
            return min(s, -.8) if n == 2 and f < 15 else s
        return .5 if re.fullmatch(r"[\d.,°]+[CF%]?|\d+[(][a-z][)]?|[a-z]|[ivx]+", core) else -1.2 - .08 * len(core)

    def split(self, t, ev):
        """Put the spaces back: where the readings had them, and where words begin"""
        n = len(t)
        p = [0.0] * (n + 1)
        for i, (yes, no) in ev.items():
            if i <= n:
                p[i] = yes / (yes + no) if yes + no > 0 else .3 if n > 8 else .1
        best = [(0.0, -1)] + [None] * n
        for i in range(1, n + 1):
            for j in range(max(0, i - 30), i):
                inner = sum(2.2 * (2 * p[q] - 1) for q in range(j + 1, i) if p[q] > .5)
                s = best[j][0] + (0 if j == 0 else 2.6 * (2 * p[j] - 1)) - inner + self.score(t[j:i])
                if best[i] is None or s > best[i][0]:
                    best[i] = (s, j)
        out, i = [], n
        while i > 0:
            j = best[i][1]
            out.append(t[j:i])
            i = j
        return " ".join(reversed(out))


def tidy(t):
    t = re.sub(r"\s+", " ", t).strip().replace("℃", "°C").replace("℉", "°F")
    t = re.sub(r"\s+([,.;:?!)])", r"\1", t)
    t = re.sub(r"\(\s+", "(", t)
    t = re.sub(r"([‘“])\s+", r"\1", t)
    t = re.sub(r"\s+([’”])(?=[\s,.;:)]|$)", r"\1", t)
    t = re.sub(r"\b(Figure|Table|Activity|Exercise|Experiment|Kielelezo|Jedwali|Zoezi la|namba)\s*[Il|](?=\s*([:.]|$))", r"\1 1", t)
    return re.sub(r"^(\d{1,2}\.|\([a-z]{1,4}\))(?=[^\s\d])", r"\1 ", t)


def lines_of(book, R, voc, p):
    """Every line of the page: box, text, doubts"""
    rapid, tess, own = R.page(p)
    out = []
    boxes = []
    for b, t, c in rapid:
        xs, ys = [q[0] for q in b], [q[1] for q in b]
        slope = abs(b[1][1] - b[0][1]) / max(1, abs(b[1][0] - b[0][0]))
        if slope < .2:                                      # slanted lines are watermarks
            boxes.append(((min(xs), min(ys), max(xs), max(ys)), t))
    if not rapid:                                           # only one program for this script: take its own lines
        by = collections.OrderedDict()
        for w, q in zip(tess, R.t.get(f"{p['file']}-{p['page']:03d}", {}).get("words", [])):
            by.setdefault(q[6], []).append(w)
        boxes = [((min(w[1] for w in v), min(w[2] for w in v), max(w[3] for w in v), max(w[4] for w in v)), " ".join(w[0] for w in v)) for v in by.values()]
    for b, t in boxes:
        c = [(t, 1.0, 0 if rapid else 2)] + ([(on_line(tess, b), 1.0, 2)] if rapid else []) + [(on_line(own, b), .8, .6)]
        text, doubts, ev = vote(c)
        if text:
            joined = text if book.language in ("ar", "zh") else voc.split(text, ev)
            out.append(dict(b=b, t=tidy(joined) if rapid else tidy(t), doubts=doubts))
    if rapid:                                               # lines that only Tesseract saw
        free = [w for w in tess if w[6] > 60 and not any(l["b"][0] - 6 <= (w[1] + w[3]) / 2 <= l["b"][2] + 6 and l["b"][1] - 4 <= (w[2] + w[4]) / 2 <= l["b"][3] + 4 for l in out)]
        rows = []
        for w in sorted(free, key=lambda w: (w[2] + w[4]) / 2):
            y = (w[2] + w[4]) / 2
            r = next((r for r in rows if abs(r[0] - y) < 12), None)
            if r:
                r[1].append(w)
            else:
                rows.append((y, [w]))
        for _, ws in rows:
            t = " ".join(w[0] for w in sorted(ws, key=lambda w: w[1]))
            if len(re.findall(r"\w", t)) >= 2:
                out.append(dict(b=(min(w[1] for w in ws), min(w[2] for w in ws), max(w[3] for w in ws), max(w[4] for w in ws)), t=t, doubts=["only one program saw this line"]))
    return out


# ---------------------------------------------------------------- from lines to a draft


def ink(im, b):
    """Colour of the letters and of their background, and how thick the strokes are"""
    import cv2
    import numpy as np
    x0, y0, x1, y1 = [max(0, int(round(v))) for v in b]
    c = im[y0:y1, x0:x1]
    if c.size == 0:
        return "K", "W", 0
    px = c.reshape(-1, 3).astype(np.int32)
    q = px // 16
    key = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    v, n = np.unique(key, return_counts=True)
    bg = px[key == v[n.argmax()]].mean(0)
    d = np.sqrt(((px - bg) ** 2).sum(1))
    if d.max() < 40:
        return "K", colour(bg[::-1]), 0
    top = np.percentile(d, 97)
    fg = np.median(px[d >= top * .75], 0)
    m = (d.reshape(c.shape[:2]) > top * .5).astype(np.uint8)
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 3)
    sk = dt[(dt > 0) & (dt == cv2.dilate(dt, np.ones((3, 3), np.uint8)))]
    return colour(fg[::-1]), colour(bg[::-1]), float(sk.mean() * 2) if sk.size else 0


def colour(rgb):
    r, g, b = [int(v) for v in rgb]
    hi, lo = max(r, g, b), min(r, g, b)
    return "K" if hi < 95 or (hi - lo < 28 and hi < 140) else "W" if lo > 200 else "y" if hi - lo < 28 else "C"


def ruled_tables(im):
    """Places with ruled lines in both directions -> [(left, top, right, bottom, lines downwards, lines across)]"""
    import cv2
    import numpy as np
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    e = cv2.adaptiveThreshold(255 - g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 25, -3)
    hz = cv2.morphologyEx(e, cv2.MORPH_OPEN, np.ones((1, 160), np.uint8))
    vt = cv2.morphologyEx(e, cv2.MORPH_OPEN, np.ones((45, 1), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(hz | vt, np.ones((7, 7), np.uint8)))

    def runs(a):
        """Middle of every stretch of True values"""
        d = np.diff(np.concatenate([[0], a.astype(int), [0]]))
        return [int(p + q) // 2 for p, q in zip(np.where(d == 1)[0], np.where(d == -1)[0])]

    def near(v):
        """Two edges of one thick line count as one"""
        return [q for k, q in enumerate(v) if k == 0 or q - v[k - 1] > 9]
    out = []
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        if w > 350 and h > 70:
            sub = lab == i
            down, across = near(runs(((vt > 0) & sub).sum(0) > h * .5)), near(runs(((hz > 0) & sub).sum(1) > w * .4))
            if len(down) >= 3 and len(across) >= 2:
                out.append((down[0], across[0], down[-1], across[-1], down, across))
    return out


def look_again(book, pic, times=2):
    """Read one small piece of a page by itself, in three ways. Only an answer that comes several times counts."""
    from .scan import tesseract
    got = [" ".join(w[0] for w in tesseract(pic, OCR_LANGUAGE.get(book.language, "eng"), book.job.dir, psm=m, scale=s)) for m, s in ((7, 2), (7, 3), (10, 3))]
    best, n = collections.Counter(g for g in got if g).most_common(1)[0] if any(got) else ("", 0)
    return best if n >= times and re.search(r"\w", best) else ""


def unread(im, lines):
    """Small signs that stand on a line of text but in no line that was read: a page number in a list of contents,
    a figure in a sum, an answer in a table. Without this they would be lost in silence. -> list of boxes"""
    import cv2
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    m = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 41, 22)
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    parts = st[1:n].tolist()
    pictures = [(x, y, x + w, y + h) for x, y, w, h, a in parts if w > 70 and h > 70 and a > .12 * w * h]
    free = []
    for x, y, w, h, a in parts:
        cx, cy = x + w / 2, y + h / 2
        if not (9 <= h <= 44 and 3 <= w <= 48 and a >= 18) or x < .07 * im.shape[1] or x + w > .95 * im.shape[1]:
            continue
        if any(l["b"][0] - 5 <= cx <= l["b"][2] + 5 and l["b"][1] - 5 <= cy <= l["b"][3] + 5 for l in lines) or any(p[0] <= cx <= p[2] and p[1] <= cy <= p[3] for p in pictures):
            continue
        row = next((l for l in lines if len(l["t"]) > 3 and l["b"][1] < cy < l["b"][3] and h < 1.25 * (l["b"][3] - l["b"][1])), None)
        if row:
            free.append([x, y, x + w, y + h])
    groups = []
    for b in sorted(free):
        q = next((q for q in groups if b[0] - q[2] < 14 and abs((b[1] + b[3]) - (q[1] + q[3])) < 24), None)
        if q:
            q[1], q[2], q[3] = min(q[1], b[1]), max(q[2], b[2]), max(q[3], b[3])
        else:
            groups.append(b)
    return [q for q in groups if q[2] - q[0] < 160]


def cells_of(book, im, table, lines):
    """A ruled table cell by cell -> (rows of the page text format, doubts). A cell with ink that no program read becomes [?],
    never [blank]: somebody has to look at it."""
    import cv2
    import numpy as np
    from PIL import Image
    left, top, right, bottom, down, across = table
    inside = [l for l in lines if left - 4 <= (l["b"][0] + l["b"][2]) / 2 <= right + 4 and top - 4 <= (l["b"][1] + l["b"][3]) / 2 <= bottom + 4]
    fits = [any(a - 14 <= l["b"][0] and l["b"][2] <= b + 14 for a, b in zip(down, down[1:])) for l in inside]
    if len(across) < 3 or not fits or sum(fits) < .8 * len(fits) or any(CHAPTER.match(l["t"]) for l in inside):
        return [], []                                       # frames and boxes whose text does not keep to the lines
    blank = "[wazi]" if book.language == "sw" else "[blank]"
    out, doubts, placed = [], [], set()
    for y0, y1 in zip(across, across[1:]):
        row = []
        for x0, x1 in zip(down, down[1:]):
            here = sorted((l for l in inside if x0 - 4 <= (l["b"][0] + l["b"][2]) / 2 <= x1 + 4 and y0 - 4 <= (l["b"][1] + l["b"][3]) / 2 <= y1 + 4), key=lambda l: (round((l["b"][1] + l["b"][3]) / 40), l["b"][0]))
            here = [l for l in here if id(l) not in placed]
            placed |= {id(l) for l in here}
            t = " ".join(l["t"] for l in here)
            c = cv2.cvtColor(im[y0 + 5:y1 - 4, x0 + 5:x1 - 4], cv2.COLOR_BGR2GRAY)
            dark = (abs(c.astype(int) - int(np.median(c))) > 60).astype(np.uint8) if c.size else c
            if not t and c.size and float(dark.mean()) > .0008:
                tall = cv2.connectedComponentsWithStats(dark)[2][1:, 3].max()
                pic = Image.fromarray(cv2.copyMakeBorder(c, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=int(np.median(c))))
                t = (look_again(book, pic) if tall < 48 and dark.mean() < .3 else "") or "[?]"
                doubts.append(f"table cell {len(out) + 1}/{len(row) + 1}: {t}   <- only this cell alone was read. Compare it with the picture")
            row.append(tidy(t).replace("|", "l") or blank)
        out.append(row)
    out = [r for r in out if any(c != blank for c in r)]
    keep = [k for k in range(len(down) - 1) if down[k + 1] - down[k] > 40 or any(r[k] != blank for r in out)]
    if len(out) < 2 or len(keep) < 2:
        return [], []
    lost = [l["t"] for l in sorted(inside, key=lambda l: l["b"][1]) if id(l) not in placed]        # nothing that was read may disappear
    return ["| " + " | ".join(r[k] for k in keep) + " |" for r in out] + [""] + lost, doubts + [f"{t}   <- stands near the table, outside its cells" for t in lost]


def rows_of(lines):
    rows = []
    for l in sorted(lines, key=lambda l: (l["b"][1] + l["b"][3]) / 2):
        y, h = (l["b"][1] + l["b"][3]) / 2, l["b"][3] - l["b"][1]
        r = rows[-1] if rows else None
        if r and abs(y - r["y"]) < .45 * min(h, r["h"]) and all(l["b"][0] >= f["b"][2] - 12 or l["b"][2] <= f["b"][0] + 12 for f in r["f"]):
            r["f"].append(l)
            r["f"].sort(key=lambda f: f["b"][0])
        else:
            rows.append(dict(y=y, h=h, f=[l]))
    return rows


def furniture(book, all_lines):
    """Lines that stand on many pages at the same height: running titles, web addresses, watermarks. A word such as
    “Activity” is on many pages too, but at another height on each of them."""
    c, n = collections.defaultdict(list), len(all_lines)
    for lines in all_lines.values():
        for l in {re.sub(r"\W|\d", "", l["t"].lower()): l for l in lines}.values():
            c[re.sub(r"\W|\d", "", l["t"].lower())].append(l["b"][1])
    most = lambda ys: max(sum(abs(a - b) < 12 for b in ys) for a in ys)
    return {t for t, ys in c.items() if len(t) > 5 and len(ys) >= max(4, n * .2) and most(ys) >= .5 * len(ys)}


def missing_item(row, words):
    """The number or letter of a list item that the line detector did not see: “(b)” left of “Feeling cold”"""
    x, h = row["f"][0]["b"][0], row["h"]
    for ws in words:
        for w in ws:
            if abs((w[2] + w[4]) / 2 - row["y"]) < h * .55 and w[3] <= x + 6 and x - w[3] < 95 and re.fullmatch(r"\(?(\d{1,2}|[a-z]{1,4}|[Il|])\)?[.)]", w[0]):
                t = re.sub(r"^[Il|]\.", "1.", w[0])
                return dict(row["f"][0], b=(w[1], w[2], w[3], w[4]), t="(" + t if t.endswith(")") and t[0] != "(" else t, doubts=[])
    return None


def draft_page(book, p, lines, skip, bold, words=()):
    """-> (lines of the page text format, doubts). Marks headings, lists, captions and tables as far as their looks show them."""
    import cv2
    from PIL import Image
    im = cv2.imread(str(book.picture(p)))
    H, W = im.shape[:2]
    keep = []
    for l in lines:
        flat = re.sub(r"\W|\d", "", l["t"].lower())
        edge = l["b"][1] > H * .92 or l["b"][3] < H * .07
        if flat in skip or (edge and re.fullmatch(r"\W*(\d{1,3}|[ivxl]+)\W*", l["t"], re.I)):
            continue
        l["ink"] = ink(im, l["b"])
        keep.append(l)
    tables, extra = ruled_tables(im), []
    written = {q[:4]: cells_of(book, im, q, keep) for q in tables}
    for x0, y0, x1, y1 in unread(im, keep):
        if any(a <= (x0 + x1) / 2 <= c and b <= (y0 + y1) / 2 <= d for (a, b, c, d), cells in written.items() if cells[0]):
            continue                                        # the cells of a table are looked at one by one anyway
        piece = cv2.copyMakeBorder(im[max(0, y0 - 6):y1 + 6, max(0, x0 - 6):x1 + 6], 12, 12, 12, 12, cv2.BORDER_REPLICATE)
        t = look_again(book, Image.fromarray(cv2.cvtColor(piece, cv2.COLOR_BGR2RGB)), 3)
        if re.fullmatch(r"\(?\d{1,4}\)?[.,)]?|\([a-z]{1,4}\)", t):
            extra.append(f"{t}   <- may be missing in the text: it stands {100 * x0 / W:.0f}% from the left and {100 * y0 / H:.0f}% from the top, and neither program read it")
    rows = rows_of(keep)
    wide = [r for r in rows if r["f"][-1]["b"][2] - r["f"][0]["b"][0] > .42 * W]
    right = sorted(r["f"][-1]["b"][2] for r in wide)[int(len(wide) * .8)] if wide else .88 * W
    out, doubts, prev, indent, begun = [], extra, None, None, set()
    size = sorted(r["h"] for r in rows)[len(rows) // 2] if rows else 20
    for r in rows:
        if not ITEM.match(r["f"][0]["t"]) and r["f"][0]["b"][0] > .1 * W:
            extra = missing_item(r, words)
            r["f"][:0] = [extra] if extra else []
        f = r["f"]
        t = " ".join(q["t"] for q in f)
        x0, x1, y = f[0]["b"][0], f[-1]["b"][2], r["y"]
        fg, bg, st = f[0]["ink"]
        table = next((q for q in tables if q[0] - 10 <= x0 and q[1] - 5 <= y <= q[3] + 5), None)
        heavy = st >= bold and len(f[0]["t"]) > 2
        if table:
            cells, unsure = written[table[:4]]
            if cells and table[:4] not in begun:
                begun.add(table[:4])
                out += cells
                doubts += unsure
            table = table if cells else None
        if table:
            doubts += [f"{q['t']}   <- {'; '.join(q['doubts'][:4])}" for q in f if q["doubts"]]
            prev = dict(kind="table", y=y, h=r["h"], x0=x0, x1=x1)
            continue
        if CAPTION.match(t):
            kind, s = "caption", ("@tab " if IS_TABLE.match(t) else "@fig ") + t
        elif fg == "W" and bg != "W":
            kind, s = "box", f"[[{t}]]"
        elif heavy and len(f) == 1 and len(t) < 70 and not ITEM.match(t) and not t.endswith((".", ",")):
            kind, s = "head", ("## " if r["h"] > size * 1.25 or fg == "C" else "### ") + t
        else:
            kind, s = "text", t
        for q in f:
            doubts += [f"{q['t']}   <- {'; '.join(q['doubts'][:4])}"] if q["doubts"] else []
        number = ITEM.match(t) and not (out and re.search(r"\b(Figure|Table|Activity|Exercise|Experiment|Standard|Chapter|namba|la|Kielelezo|Jedwali|Zoezi|Jaribio)$", out[-1]))
        starts = number or (prev and indent and abs(x0 - indent) < 14 and t[:1].isupper() and re.search(r"[;.:]( (and|na))?$", out[-1]))
        if ITEM.match(t):
            indent = f[1]["b"][0] if len(f) > 1 else None
        near = prev and y - prev["y"] < 1.85 * max(prev["h"], r["h"])
        beside = prev and abs(x0 - prev["x0"]) < 14 and t[:1].islower()          # a narrow column next to a picture
        if prev and kind == prev["kind"] == "text" and near and not starts and (prev["x1"] > right - .08 * W or beside):
            out[-1] += ("" if re.search(r"\w-$", out[-1]) else " ") + s
        elif prev and kind == "text" and prev["kind"] in ("caption", "box") and near and prev["x1"] > right - .2 * W and y - prev["y"] < 1.5 * r["h"]:
            out[-1] = out[-1][:-2] + " " + s + "]]" if prev["kind"] == "box" else out[-1] + " " + s
            kind = prev["kind"]
        else:
            out.append(s)
        prev = dict(kind=kind, y=y, h=r["h"], x0=x0, x1=x1)
    return shape(out), doubts


def shape(lines):
    """Chapter titles on one line. A box with one cell is no table."""
    out, i = [], 0
    words = lambda l: re.sub(r"^(#+ |@\w+ |\[\[|\| )|(\]\]| \|)$", "", l).replace(" | ", " ")
    while i < len(lines):
        l = lines[i]
        if CHAPTER.match(words(l)) and i + 1 < len(lines) and len(words(lines[i + 1])) < 80 and i < 4:
            out.append(f"# {words(l).rstrip(':')}: {words(lines[i + 1])}")
            i += 2
            continue
        j = i
        while j < len(lines) and lines[j].startswith("| "):
            j += 1
        if j == i + 1:
            out.append(words(l))
        elif j > i:
            out += lines[i:j]
        else:
            out.append(l)
        i = max(j, i + 1)
    return out


def read_step(book, say=print):
    """Second reading, comparison and draft of the whole book"""
    import cv2
    book.need("pages", "accept-pages")
    if not book.load("readings/tesseract.json"):
        raise Stop(f"Run first: onboard.py pages --book {book.key}")
    second_reading(book, say)
    own_text(book, say)
    R, voc = Readings(book), Vocabulary(book)
    every = {p["printed"]: lines_of(book, R, voc, p) for p in book.pages}
    skip = furniture(book, every)
    strokes = []
    for p in book.pages[:: max(1, len(book.pages) // 25)]:
        im = cv2.imread(str(book.picture(p)))
        strokes += [ink(im, l["b"])[2] for l in every[p["printed"]] if l["b"][2] - l["b"][0] > .5 * im.shape[1]]
    strokes.sort()
    bold = strokes[len(strokes) // 2] * 1.22 if strokes else 99
    text, doubts, places = [], [], {}
    for p in book.pages:
        a, d = draft_page(book, p, every[p["printed"]], skip, bold, R.page(p)[1:])
        text += [f"=== {p['printed']}"] + (a or ["<blank>"]) + [""]
        doubts += [f"=== {p['printed']}"] + d + [""] if d else []
        places[p["printed"]] = [[*map(round, l["b"]), l["t"]] for l in every[p["printed"]]]
    book.path("draft.txt").write_text("\n".join(text), encoding="utf-8")
    book.path("doubts.txt").write_text("\n".join(doubts), encoding="utf-8")
    book.save("readings/places.json", places)
    if not book.path("text.txt").exists():
        book.path("text.txt").write_text("\n".join(text), encoding="utf-8")
    book.did("read")
    return len(book.pages), sum(1 for x in doubts if x and not x.startswith("===")), sorted(skip)
