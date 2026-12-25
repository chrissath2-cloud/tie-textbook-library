"""Pages of the original PDFs: pictures, printed numbers, copies, gaps."""
import collections
import csv
import difflib
import io
import os
import re
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .base import OCR_LANGUAGE, ROMAN, WIDTH, Stop, tool, write_json

OPEN = {}


def document(book, file):
    import pypdfium2
    p = str(book.job.dir / "originals" / file)
    if p not in OPEN:
        OPEN[p] = pypdfium2.PdfDocument(p)
    return OPEN[p]


def render(book, file, page, width=WIDTH):
    """One page of an original as a picture (Pillow, RGB)"""
    pg = document(book, file)[page - 1]
    return pg.render(scale=width / pg.get_width()).to_pil().convert("RGB")


def tesseract(im, langs, job_dir, psm=3, scale=2):
    """-> [(word, confidence, x, y, width, height, line)] in pixels of the picture"""
    from .intake import ocr_data
    from PIL import Image
    have = ocr_data(job_dir)
    dirs = {have.get(c) for c in langs.split("+")} - {None}
    if not langs or not dirs:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        d = next(iter(dirs))
        if len(dirs) > 1:                                   # data in two folders: put them side by side for this call
            for c in langs.split("+"):
                os.symlink(Path(have[c]).resolve() / f"{c}.traineddata", Path(tmp) / f"{c}.traineddata")
            os.symlink(next(p for p in (Path(x) / "configs" for x in dirs) if p.exists()).resolve(), Path(tmp) / "configs")
            d = tmp
        f = Path(tmp) / "page.png"
        im.convert("L").resize((round(im.width * scale), round(im.height * scale)), Image.BICUBIC).save(f)
        r = subprocess.run(["tesseract", str(f), "-", "--tessdata-dir", d, "-l", langs, "--psm", str(psm), "--oem", "1", "-c", "tessedit_create_tsv=1"], capture_output=True, text=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    out = []
    for x in csv.DictReader(io.StringIO(r.stdout), delimiter="\t", quoting=csv.QUOTE_NONE):
        if x.get("level") == "5" and x["text"].strip():
            out.append((x["text"], float(x["conf"]), int(x["left"]) / scale, int(x["top"]) / scale, int(x["width"]) / scale, int(x["height"]) / scale, f"{x['block_num']}.{x['par_num']}.{x['line_num']}"))
    return out


def edge_numbers(im, job_dir):
    """Page numbers that the full reading misses, because they stand in an ornament or are white on a colour.
    Small groups of digit-sized shapes near the top and bottom edge are cut out and read one by one."""
    import cv2
    import numpy as np
    from PIL import Image
    g, found, sure = np.asarray(im.convert("L")), [], []
    H, W = g.shape
    u = W / 1080                                            # sizes below are meant for a picture of 1080 pixels
    band = int(H * .085)
    for strip in (g[H - band:], g[:band]):
        for dark in (False, True):
            m = cv2.adaptiveThreshold(strip if dark else 255 - strip, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, int(20 * u) * 2 + 1, 12)
            n, _, st, _ = cv2.connectedComponentsWithStats(m)
            bits = sorted((x, y, w, h) for x, y, w, h, _ in st[1:n].tolist() if 9 * u <= h <= 42 * u and 2 * u <= w <= 3.2 * h and x > 3 and x + w < W - 3)
            dots = [(x, y + h) for x, y, w, h, _ in st[1:n].tolist() if w <= 9 * u and 2 <= h <= 9 * u]
            thin = {b for b in bits if b[2] <= .5 * b[3]}
            groups = []
            for x, y, w, h in bits:
                q = groups[-1] if groups else None
                if q and x - q[2] < .7 * h and abs(y - q[1]) < .35 * h:
                    q[2], q[1], q[3], q[4] = max(q[2], x + w), min(q[1], y), max(q[3], y + h), q[4] + 1
                else:
                    groups.append([x, y, x + w, y + h, 1])
            for x0, y0, x1, y1, k in sorted((q for q in groups if q[4] <= 5), key=lambda q: abs((q[0] + q[2]) / 2 - W / 2))[:3]:
                stems = [b for b in thin if x0 <= b[0] and b[0] + b[2] <= x1]
                if len(stems) == k <= 3 and sum(x0 - 3 * u <= x <= x1 + 3 * u and 0 < y0 - y < 10 * u for x, y in dots) == k:
                    sure.append(ROMAN[k])                   # strokes with dots: i, ii, iii
                    continue
                p, q = int(7 * u), int(3 * u)
                cut = strip[max(0, y0 - p):y1 + q, max(0, x0 - q):x1 + q].astype(int)        # the dot of an i stands above
                lo, hi = int(cut.min()), int(cut.max())
                cut = ((cut - lo) * 255 // max(1, hi - lo)).astype(np.uint8)
                cut = cv2.copyMakeBorder(cut if dark else 255 - cut, *[int(16 * u)] * 4, cv2.BORDER_CONSTANT, value=255)     # dark on white
                for t in tesseract(Image.fromarray(cut), "eng", job_dir, psm=7, scale=2 / u) + tesseract(Image.fromarray(cut), "eng", job_dir, psm=10 if k == 1 else 7, scale=4 / u):
                    s = t[0].strip(".-–—()[] ")
                    d = s.translate(str.maketrans("!lIi|OoSqQgBZ", "1111100599982"))        # letters that a program sees in single digits
                    r = s.translate(str.maketrans("!lI|1", "iiiii")).lower()
                    if r in ROMAN[1:]:
                        found.append(r)
                    if d.isdigit() and 0 < int(d) and len(d) <= 3:
                        found.append(str(int(d)))
    return list(dict.fromkeys(sure or found))


# ---------------------------------------------------------------- reading every page once


def one(a):
    work, key, file, page, langs = a
    import cv2
    import numpy as np
    from .base import Job
    book = Job(work).book(key)
    im = render(book, file, page)
    f = book.path("look", "pages", f"{file}-{page:03d}.jpg")
    f.parent.mkdir(parents=True, exist_ok=True)
    im.save(f, quality=90)
    w = tesseract(im, langs, book.job.dir)
    g = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    ink = float((abs(g.astype(int) - int(np.median(g))) > 60).mean())
    return f"{file}-{page:03d}", {"size": im.size, "ink": round(ink, 4), "words": w, "edge": edge_numbers(render(book, file, page, 2160), book.job.dir)}


def read_all(book, say=print):
    """Pictures and first reading of every page. What is there already is not done again."""
    from .intake import ocr_data
    langs = "+".join(c for c in dict.fromkeys([OCR_LANGUAGE.get(book.language, book.language), "eng"]) if c in ocr_data(book.job.dir))
    if not langs:
        raise Stop("Tesseract or its reading data is missing. Run: onboard.py setup --install")
    have = book.load("readings/tesseract.json", {})
    todo = [(str(book.job.dir), book.key, s["file"], n, langs) for s in book.sources for n in range(1, s["pages"] + 1) if f"{s['file']}-{n:03d}" not in have or not book.path("look", "pages", f"{s['file']}-{n:03d}.jpg").is_file()]
    with ProcessPoolExecutor(os.cpu_count() or 2) as pool:
        for i, (k, v) in enumerate(pool.map(one, todo), 1):
            have[k] = v
            if i % 20 == 0 or i == len(todo):
                book.save("readings/tesseract.json", have)
                say(f"  read {i} of {len(todo)} pages")
    return have


# ---------------------------------------------------------------- printed numbers


def number_candidates(page):
    """Numbers that stand alone at the top or bottom edge -> set of values; roman numbers separately"""
    w, h = page["size"]
    digits, roman = set(), set()
    lines = {}
    for t in page["words"]:
        lines.setdefault(t[6], []).append(t)
    for ws in lines.values():
        y = sum(t[3] + t[5] / 2 for t in ws) / len(ws)
        if .08 * h < y < .9 * h:
            continue
        for t in ws:
            alone = len(ws) == 1 or ((t is ws[0] or t is ws[-1]) and not t[0].endswith((".", ")")))      # “5. …” is a list, not a page number
            x = t[0].strip(".-–—|()[]")
            if alone and re.fullmatch(r"\d{1,3}", x):
                digits.add(int(x))
            elif alone and x.lower() in ROMAN[1:]:
                roman.add(ROMAN.index(x.lower()))
    for x in page.get("edge", []):
        if x.isdigit():
            digits.add(int(x))
        else:
            roman.add(ROMAN.index(x))
    return digits, roman


def number_pages(seen, roman=None):
    """The most likely printed number of every page. seen: list of sets of numbers found on page 0, 1, 2 …
    roman: the same with roman numbers, which only front pages have.
    The difference between printed number and position stays the same until a page is missing or doubled."""
    n = len(seen)
    diffs = {}
    for i, s in enumerate(seen):
        for v in s:
            diffs[v - i] = diffs.get(v - i, 0) + 1
    diffs = [d for d, c in diffs.items() if c >= 2] or list(diffs)
    if not diffs:
        return [None] * n
    states = ["before"] + sorted(diffs) + ["after"]         # pages before the first and after the last printed number

    def step(p, s):
        if p == s:
            return 0
        if s == "before" or p == "after":
            return 99                                       # once the numbers have begun, they go on until they end for good
        if "before" == p or s == "after":
            return 1 if p == "before" else 2
        return 2.5 if 0 < s - p < 12 else 4 if -3 < s - p < 0 else 15                 # a few pages missing or doubled, but not a new beginning
    cost = {s: (0 if s == "before" else 1 if s != "after" else 99) for s in states}
    back = []
    for i in range(n):
        new, how = {}, {}
        for s in states:
            if isinstance(s, str):
                hit = 0.75 if seen[i] else 0.35
                if s == "before" and roman and roman[i] - {1}:
                    hit = -1
            else:
                hit = 6 if i + s < 1 else -2 if i + s in seen[i] else 1 if seen[i] else 0.3
                if roman and roman[i] - {1}:                # “iv” belongs to the front pages, whatever digits were read too
                    hit += 1.5
            best = min(states, key=lambda p: cost[p] + step(p, s))
            new[s] = cost[best] + step(best, s) + hit
            how[s] = best
        cost = new
        back.append(how)
    s, path = min(cost, key=cost.get), []
    for how in reversed(back):
        path.append(s)
        s = how[s]
    path.reverse()
    return [None if isinstance(s, str) else i + s for i, s in enumerate(path)]


def alike(a, b, pictures=()):
    """How much two pages are alike: 0 to 1. Pages with many words are compared by their words, the others by their ink,
    because two pages with a few words each look nearly the same from far away."""
    x, y = [w[0].lower() for w in a["words"] if w[1] > 50], [w[0].lower() for w in b["words"] if w[1] > 50]
    if min(len(x), len(y)) >= 40:
        return difflib.SequenceMatcher(None, x, y, autojunk=False).ratio()
    if abs(a["ink"] - b["ink"]) > .25 * max(a["ink"], b["ink"]) or not pictures:
        return 0
    return same_ink(*pictures)


def same_ink(one, two):
    """Share of the dark places that two page pictures have in common. A second scan may be shifted by a few pixels."""
    import cv2
    import numpy as np
    m = []
    for f in (one, two):
        g = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE)
        m.append((abs(g.astype(int) - int(np.median(g))) > 60).astype(np.uint8))
    if m[0].shape != m[1].shape:
        m[1] = cv2.resize(m[1], m[0].shape[::-1], interpolation=cv2.INTER_NEAREST)
    wide = [cv2.dilate(q, np.ones((13, 13), np.uint8)) for q in m]
    n = [int(q.sum()) for q in m]
    if min(n) == 0:
        return 1.0 if max(n) < 300 else 0.0
    return min(int((m[0] & wide[1]).sum()) / n[0], int((m[1] & wide[0]).sum()) / n[1])


def page_table(book, read):
    """A first page list with everything that has to be looked at -> (pages, problems)"""
    order = [(s["file"], n) for s in book.sources if not s.get("origin") for n in range(1, s["pages"] + 1)]
    data = [read[f"{f}-{n:03d}"] for f, n in order]
    cand = [number_candidates(d) for d in data]
    printed = number_pages([c[0] for c in cand], [c[1] for c in cand])
    if len(printed) > 1 and printed[-1] is not None and not cand[-1][0]:
        doubt = f"The last page shows no number. It is listed as the back cover. If it is printed page {printed[-1]}, correct pages.json."
        printed[-1] = None
    else:
        doubt = ""
    first = next((i for i, v in enumerate(printed) if v is not None), len(order))
    shift = collections.Counter(v - i for i in range(1, first) for v in cand[i][1] if abs(v - i) < 9).most_common(1)       # where the roman numbers begin
    shift = shift[0][0] if shift else 0
    pages, problems = [], []
    for i, (f, n) in enumerate(order):
        label = str(printed[i]) if printed[i] is not None else "cover" if i == 0 else ROMAN[i + shift] if i < first and 0 < i + shift < len(ROMAN) else f"after cover {i}" if i < first else "back cover" if i == len(order) - 1 else f"after {i}"
        pages.append(dict(file=f, page=n, printed=label, use=True, seen=sorted(cand[i][0]) + [ROMAN[v] for v in sorted(cand[i][1])]))
        if data[i]["ink"] < .0004 and not data[i]["words"]:
            problems.append(f"PDF page {n}: looks empty. If the book has an empty page here, keep it.")
        if data[i]["size"][0] > data[i]["size"][1] * 1.15:
            problems.append(f"PDF page {n}: is wider than high. It may be turned, or two pages on one sheet.")
        good = [w[1] for w in data[i]["words"] if len(w[0]) > 1]
        if len(good) > 40 and sum(good) / len(good) < 60:
            problems.append(f"PDF page {n}: is hard to read (reading confidence {sum(good) / len(good):.0f}%). Look at its sharpness.")
    for i in range(len(pages)):
        for j in range(max(0, i - 6), i):
            same_number = pages[i]["printed"] == pages[j]["printed"]
            like = alike(data[i], data[j], (book.picture(pages[i]), book.picture(pages[j])))
            if pages[j]["use"] and (like > .93 or (same_number and like > .75)):
                pages[i].update(use=False, why=f"a copy of PDF page {pages[j]['page']}")
                problems.append(f"PDF page {pages[i]['page']}: is a copy of PDF page {pages[j]['page']} (printed page {pages[j]['printed']}). It is left out. Compare the two.")
                break
            if same_number and pages[j]["use"]:
                problems.append(f"PDF pages {pages[j]['page']} and {pages[i]['page']}: both seem to have the printed number {pages[i]['printed']}, but they are different pages. Look at them.")
                break
    problems += missing_numbers(pages) + ([doubt] if doubt else [])
    for i, p in enumerate(pages):
        if p["use"] and p["printed"].isdigit() and cand[i][0] and int(p["printed"]) not in cand[i][0]:
            problems.append(f"PDF page {p['page']}: the number was read as {', '.join(map(str, sorted(cand[i][0])))}, but {p['printed']} fits the order. Look at it.")
    return pages, problems


def missing_numbers(pages, unused=()):
    out, last = [], None
    for p in (p for p in pages if p["use"] and p["printed"].isdigit()):
        v = int(p["printed"])
        gap = [x for x in range(last + 1, v) if x not in unused] if last is not None else [x for x in range(1, v) if x not in unused]
        if gap:
            out.append(f"Printed page{'s' if len(gap) > 1 else ''} {', '.join(map(str, gap[:20]))} missing before printed page {v} (PDF page {p['page']}).")
        if last is not None and v <= last:
            out.append(f"Printed page {v} (PDF page {p['page']}) comes after {last}. The pages are out of order or doubled.")
        last = v
    front = [ROMAN.index(p["printed"]) for p in pages if p["use"] and p["printed"] in ROMAN[1:]]
    for a, b in zip(front, front[1:]):
        if b != a + 1:
            out.append(f"Front page {', '.join(ROMAN[a + 1:b])} missing before page {ROMAN[b]}." if b > a else f"Front page {ROMAN[b]} comes after {ROMAN[a]}. The pages are out of order or doubled.")
    return out


def find_chapters(book, pages, read):
    """Pages whose upper part starts a chapter -> proposals for identity.json"""
    one_ = {"en": r"^chapter\s+(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d+)", "sw": r"^sura\s+ya\s+(kwanza|pili|tatu|nne|tano|sita|saba|nane|tisa|kumi|\d+)"}
    out = []
    for p in (p for p in pages if p["use"] and p["printed"].isdigit()):
        d = read[f"{p['file']}-{p['page']:03d}"]
        lines = {}
        for w in d["words"]:
            if w[3] < .45 * d["size"][1]:
                lines.setdefault(w[6], []).append(w[0])
        t = [" ".join(v) for v in lines.values()]
        for n, x in enumerate(t[:6]):
            m = re.match(one_["sw" if book.language == "sw" else "en"] + r"\s*[:.–-]?\s*(.*)$", x.strip(), re.I)
            if m and len(x.split()) < 14:
                out.append({"kind": "chapter", "title": m[2] or " ".join(t[n + 1:n + 2]) or x, "from": p["printed"], "to": ""})
                break
            if n < 2 and re.fullmatch(r"(glossary|references|bibliography|index|answers|appendix|faharasa|marejeo|bibliografia|majibu|kiambatisho|istilahi)\W*", x.strip(), re.I):
                out.append({"kind": "section", "title": x.strip(), "from": p["printed"], "to": ""})
                break
    numbered = [p["printed"] for p in pages if p["use"] and p["printed"].isdigit()]
    for a, b in zip(out, out[1:]):
        a["to"] = str(int(b["from"]) - 1)
    if out:
        out[-1]["to"] = numbered[-1]
    return out


# ---------------------------------------------------------------- sheets to look at


def font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def number_sheets(book, pages, per=30):
    """Top and bottom edge of every page with the number that was worked out, to compare by eye"""
    from PIL import Image, ImageDraw
    out, w = [], 400
    for k in range(0, len(pages), per):
        S = Image.new("RGB", (3 * (w + 10), 10 * 122), "white")
        d = ImageDraw.Draw(S)
        for n, p in enumerate(pages[k:k + per]):
            im = Image.open(book.picture(p))
            x, y = (n // 10) * (w + 10), (n % 10) * 122
            h = int(im.height * .075)
            for m, box in enumerate(((0, 0, im.width, h), (0, im.height - h, im.width, im.height))):
                S.paste(im.crop(box).resize((w, 48)), (x, y + 22 + m * 49))
            d.text((x + 4, y + 2), f"PDF {p['page']} = {p['printed']}{'' if p['use'] else '  LEFT OUT'}", fill=(200, 0, 0) if not p["use"] else (0, 0, 160), font=font(16))
        f = book.path("look", "numbers", f"{k // per + 1:02d}.jpg")
        f.parent.mkdir(parents=True, exist_ok=True)
        S.save(f, quality=85)
        out.append(str(f))
    return out


def pages_step(book, say=print):
    read = read_all(book, say)
    kept = book.load("pages.json")
    if kept and not kept.get("untouched", False):
        pages, problems = kept["pages"], missing_numbers(kept["pages"], numbers_not_used(book))
    else:
        pages, problems = page_table(book, read)
        book.save("pages.json", {"untouched": True, "note": "Correct “printed” and “use” where the sheets in look/numbers show something else. Then set “untouched” to false.", "pages": pages, "problems": problems})
    if not book.identity["parts"]:
        write_json(book.path("chapters-proposed.json"), find_chapters(book, pages, read))
    return pages, problems, number_sheets(book, pages)


def numbers_not_used(book):
    return {int(x["printed"]) for x in book.identity.get("numbers_not_used", [])}


def accept_pages(book, checked=()):
    """The page list is right and complete -> remember it. Otherwise say what is open.
    checked: PDF pages whose number somebody has looked at, because the program read another one"""
    from .intake import check_identity, relation
    d = book.load("pages.json")
    if d is None:
        raise Stop(f"Run first: onboard.py pages --book {book.key}")
    open_ = check_identity(book)
    if not open_:
        kind, text, _ = relation(book)
        if kind == "stop":
            open_.append(text)
    if d.get("untouched"):
        open_.append("pages.json was not confirmed. Compare every number on the sheets in look/numbers, correct the list, and set “untouched” to false.")
    for p in d["pages"]:
        if str(p["page"]) in checked:
            p["checked"] = True
    differ = [p for p in d["pages"] if p["use"] and p["printed"].isdigit() and not p.get("checked") and any(isinstance(s, int) for s in p.get("seen", [])) and int(p["printed"]) not in p["seen"]]
    if differ:
        ns = ",".join(str(p["page"]) for p in differ)
        open_.append(f"another number was read on PDF page{'s' if len(differ) > 1 else ''} {ns.replace(',', ', ')}. A wrong number can hide a missing page. Look at each of them, correct pages.json where needed, and then add: --checked {ns}")
    open_ += missing_numbers(d["pages"], numbers_not_used(book))
    names = [p["printed"] for p in d["pages"] if p["use"]]
    open_ += [f"the printed page “{x}” is listed twice" for x in sorted({x for x in names if names.count(x) > 1})]
    if not book.identity["parts"]:
        open_.append("identity.json has no “parts”. Take the chapters from the contents page (a first idea is in chapters-proposed.json).")
    if not open_:
        book.parts()
    if checked:
        book.save("pages.json", d)
    if open_:
        book.undo("pages")
        raise Stop("The page list is not finished:\n- " + "\n- ".join(open_))
    book.save("pages.json", d)
    book.did("pages")
    return book.parts()


def add_source(book, pdf, origin, url=None):
    """Another PDF that belongs to the book: a second volume file, or an authentic source for missing pages."""
    import pikepdf
    from .base import sha256
    raw = Path(pdf).read_bytes()
    s = book.sources
    if sha256(raw) in {x["sha256"] for x in s}:
        raise Stop("This file is already part of the book.")
    n = len(list((book.job.dir / "originals").glob("*.pdf"))) + 1
    f = f"{n:02d}.pdf"
    (book.job.dir / "originals" / f).write_bytes(raw)
    with pikepdf.open(book.job.dir / "originals" / f) as p:
        pages = len(p.pages)
    s.append({"file": f, "name": Path(pdf).name, "sha256": sha256(raw), "bytes": len(raw), "pages": pages, **({"origin": origin} if origin else {}), **({"url": url} if url else {})})
    book.save("sources.json", s)
    book.undo("pages")
    return f, pages


def qpdf_ok(path):
    return not tool("qpdf") or subprocess.run(["qpdf", "--check", str(path)], capture_output=True).returncode == 0
