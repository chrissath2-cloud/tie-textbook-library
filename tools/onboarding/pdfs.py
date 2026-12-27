"""One PDF for each chapter: the original page pictures, unchanged, with the checked text hidden behind them.

The hidden text of every page begins with its printed page mark, and the first page of every PDF also names the ISBN."""
import base64
import collections
import difflib
import io
import re
import zlib

from . import scan, text
from .base import Stop

# “GlyphLessFont” of the Tesseract project (Apache License 2.0): a font without shapes, for text that can be searched and copied
FONT = ("AAEAAAAKAIAAAwAgT1MvMlbeyJQAAAEoAAAAYGNtYXAACgA0AAABkAAAAB5nbHlmFSJBJAAAAbgAAAAYaGVhZAt48WUAAACsAAAANmhoZWEMAgQCAAAA5AAAACRobXR4BAAAAAAAAYgAAAAIbG9jYQ"
        "AMAAAAAAGwAAAABm1heHAABAAFAAABCAAAACBuYW1l8usW2gAAAdAAAABLcG9zdAABAAEAAAIcAAAAIAABAAAAAQAAsJRxEF8PPPUEBwgAAAAAAM+a/G4AAAAA1MOn8gAAAAAEAAgAAAAAEAACAAAA"
        "AAAAAAEAAAgA//8AAAQAAAAAAAQAAAEAAAAAAAAAAAAAAAAAAAACAAEAAAACAAQAAQAAAAAAAQAAAAAAAAAAAAAAAAAAAAAAAwAAAZAABQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAUAAQABAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAR09PRwBAAAAAAAAB//8AAAABAAGAAAAAAAAAAAAAAAAAAAABAAAAAAAABAAAAAAAAAIAAQAAAAAAFAADAAAAAAAUAAYACgAAAAAAAAAAAAAAAAAMAAAAAQAAAAAEAAgA"
        "AAMAADEhESEEAPwACAAAAAADACoAAAADAAAABQAWAAAAAQAAAAAABQALABYAAwABBAkABQAWAAAAVgBlAHIAcwBpAG8AbgAgADEALgAwVmVyc2lvbiAxLjAAAAEAAAAAAAAAAAAAAAAAAQAAAAAAAA"
        "AAAAAAAAAAAAA=")
BUDGET = 22 * 1048576               # for all PDFs of one book; larger originals become reading copies
nz = lambda t: re.sub(r"[\W_]", "", " ".join(text.norm(t)))


# ---------------------------------------------------------------- what is on an original page


def mul(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def fill_alpha(resources, o, now):
    """The fill opacity after a “gs” operator. Text with opacity 0 cannot be seen (some scanner apps hide their text so)."""
    g = resources.get("/ExtGState", {}).get(str(o.operands[0]))
    return now if g is None or g.get("/ca") is None else float(g.ca)


def content(obj, resources, ctm=(1, 0, 0, 1, 0, 0), depth=0, alpha=1.0):
    """-> dict(images [(image, place)], shown: visible text, hidden: invisible text, drawn: lines or areas)"""
    import pikepdf
    out = dict(images=[], shown=False, hidden=False, drawn=False)
    stack, c, mode = [], ctm, 0
    for o in pikepdf.parse_content_stream(obj):
        op = str(o.operator)
        if op == "q":
            stack.append((c, mode, alpha))
        elif op == "Q" and stack:
            c, mode, alpha = stack.pop()
        elif op == "gs":
            alpha = fill_alpha(resources, o, alpha)
        elif op == "cm":
            c = mul(tuple(float(x) for x in o.operands), c)
        elif op == "Tr":
            mode = int(o.operands[0])
        elif op in ("Tj", "TJ", "'", '"'):
            out["hidden" if mode == 3 or (mode == 0 and alpha == 0) else "shown"] = True
        elif op in ("f", "F", "f*", "S", "s", "B", "B*", "b", "b*", "sh", "INLINE IMAGE"):
            out["drawn"] = True
        elif op == "Do":
            x = resources.XObject[str(o.operands[0])]
            if x.Subtype == "/Image":
                out["images"].append((x, c))
            elif x.Subtype == "/Form" and depth < 5:
                m = tuple(float(v) for v in x.get("/Matrix", [1, 0, 0, 1, 0, 0]))
                y = content(x, x.get("/Resources", resources), mul(m, c), depth + 1, alpha)
                out["images"] += y["images"]
                for k in ("shown", "hidden", "drawn"):
                    out[k] |= y[k]
    return out


def jpeg_bytes(x):
    """The original JPEG inside a PDF picture, or None when it is stored in another way"""
    import pikepdf
    f = x.get("/Filter")
    f = [str(i) for i in f] if isinstance(f, pikepdf.Array) else [str(f)]
    if f[-1:] != ["/DCTDecode"] or any(i != "/FlateDecode" for i in f[:-1]) or x.get("/Decode") or x.get("/ImageMask"):
        return None
    raw = x.read_raw_bytes()
    for _ in f[:-1]:
        raw = zlib.decompress(raw)
    return raw if raw[:2] == b"\xff\xd8" else None


def without_addresses(s):
    """A source website's address on a page is not the book's own text, also when its letters stand apart"""
    s = re.sub(r"(?<!\S)(?:\S ){3,}\S(?!\S)", lambda m: m[0].replace(" ", ""), s)
    return re.sub(r"\S*(?:www\.|https?://)\S*", " ", s)


def fill_opacity(o):
    import ctypes
    import pypdfium2.raw as c
    v = [ctypes.c_uint() for _ in range(4)]
    return v[3].value if c.FPDFPageObj_GetFillColor(o.raw, *[ctypes.byref(q) for q in v]) else 255


def visible_text(book, x):
    """The text that a reader sees as real letters on this page, not as part of a picture"""
    import ctypes
    import pypdfium2
    import pypdfium2.raw as c
    pg = scan.document(book, x["file"])[x["page"] - 1]
    tp, out = pg.get_textpage(), []
    for o in pg.get_objects(max_depth=5):
        if o.type == c.FPDF_PAGEOBJ_TEXT and c.FPDFTextObj_GetTextRenderMode(o.raw) not in (3, 7) and fill_opacity(o) != 0:
            n = c.FPDFTextObj_GetText(o.raw, tp.raw, None, 0)
            buf = ctypes.create_string_buffer(n)
            c.FPDFTextObj_GetText(o.raw, tp.raw, ctypes.cast(buf, ctypes.POINTER(c.FPDF_WCHAR)), n)
            out.append(buf.raw.decode("utf-16-le", "replace").strip("\0"))
    assert pypdfium2
    return " ".join(" ".join(out).split())


def same_ink(book, x, raw):
    """Does the picture alone show the page? -> (ink that only the page has, ink that only the picture has), in percent.
    Programs put recognised letters, masks and web addresses over a scan. Where the scan shows everything, it is used alone."""
    import cv2
    import numpy as np
    from PIL import Image
    with Image.open(book.picture(x)) as im:
        page = np.asarray(im.convert("L"))
    alone = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB").convert("L").resize(page.shape[::-1]))
    k = np.ones((5, 5), np.uint8)
    lost = cv2.erode(alone, k).astype(int) - page > 70
    more = cv2.erode(page, k).astype(int) - alone > 70
    return 100 * float(lost.mean()), 100 * float(more.mean())


SITE = re.compile(r"(https?://)?(www\.)?(?!tie\.go\.tz|ol\.tie)[\w-]+(\.[\w-]+)*\.(com|net|org|co\.tz|info|blog)\S*", re.I)


def kind_of(book, x, page):
    """“picture”: one JPEG fills the page and shows everything that is on it, apart from the address of a website that shared the file.
    “page”: anything else, copied as it is. “render”: turned or damaged pages. -> (kind, content, raw JPEG)"""
    try:
        c = content(page.obj if hasattr(page, "obj") else page, page.obj.get("/Resources"))
    except Exception:
        return "render", None, None
    box = [float(v) for v in page.mediabox]
    w, h = box[2] - box[0], box[3] - box[1]
    if int(page.obj.get("/Rotate", 0)) % 360:
        return "render", None, None
    if c["images"]:
        im, m = max(c["images"], key=lambda q: abs(q[1][0] * q[1][3]))
        if abs(m[1]) < .01 and abs(m[2]) < .01 and m[0] > .9 * w and m[3] > .9 * h:
            raw = jpeg_bytes(im)
            if raw:
                lost, more = same_ink(book, x, raw)
                address = bool(SITE.search(re.sub(r"\s", "", visible_text(book, x))))
                if more < .3 and lost < (.6 if address else .05):
                    c["images"] = [(im, m)]
                    return "picture", c, raw
    return "page", c, None


# ---------------------------------------------------------------- hidden text


def font(pdf):
    from pikepdf import Array, Dictionary, Name, Stream, String
    raw = base64.b64decode(FONT)
    ff = Stream(pdf, raw)
    ff.Length1 = len(raw)
    fd = pdf.make_indirect(Dictionary(Type=Name.FontDescriptor, FontName=Name.GlyphLessFont, Flags=5, FontBBox=Array([0, 0, 500, 1000]), Ascent=1000, Descent=-1, CapHeight=1000, ItalicAngle=0, StemV=80, FontFile2=pdf.make_indirect(ff)))
    cid = pdf.make_indirect(Dictionary(Type=Name.Font, Subtype=Name.CIDFontType2, BaseFont=Name.GlyphLessFont, CIDToGIDMap=pdf.make_indirect(Stream(pdf, b"\x00\x01" * 65536)),
                                       CIDSystemInfo=Dictionary(Registry=String("Adobe"), Ordering=String("Identity"), Supplement=0), FontDescriptor=fd, DW=500))
    tu = (b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
          b"1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n1 beginbfrange\n<0000> <FFFF> <0000>\nendbfrange\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n")
    return pdf.make_indirect(Dictionary(Type=Name.Font, Subtype=Name.Type0, BaseFont=Name.GlyphLessFont, Encoding=Name("/Identity-H"), DescendantFonts=Array([cid]), ToUnicode=pdf.make_indirect(Stream(pdf, tu))))


def place_words(blocks, page_size, seen, lines):
    """Give every word of the checked text the place where a program saw it -> [(box, words)] line by line"""
    W, H = page_size
    toks = []                                               # (word, line number, box)
    for n, w in enumerate(seen):
        toks.append((nz(w[0]), ("t", w[6]), (w[2], w[3], w[2] + w[4], w[3] + w[5])))
    for n, (x0, y0, x1, y1, t) in enumerate(lines):         # lines that only the other program saw
        ws, c = t.split(), 0
        total = sum(len(w) + 1 for w in ws) or 1
        for w in ws:
            a = x0 + (x1 - x0) * c / total
            c += len(w) + 1
            b = x0 + (x1 - x0) * (c - 1) / total
            cx, cy = (a + b) / 2, (y0 + y1) / 2
            if not any(q[2][0] - 3 <= cx <= q[2][2] + 3 and q[2][1] - 3 <= cy <= q[2][3] + 3 for q in toks if q[1][0] == "t"):
                toks.append((nz(w), ("r", n), (a, y0, b, y1)))
    words, block = [], []
    for n, (_, t) in enumerate(text.printed_text(blocks)):
        for w in t.split():
            words.append(w)
            block.append(n)
    A, B, pos, used = [nz(w) for w in words], [t[0] for t in toks], [None] * len(words), set()
    for a, b, n in difflib.SequenceMatcher(None, A, B, autojunk=False).get_matching_blocks():
        for i in range(n):
            if A[a + i]:
                pos[a + i] = b + i
                used.add(b + i)
    free = {}
    for j, w in enumerate(B):
        if w and j not in used:
            free.setdefault(w, []).append(j)
    for i, w in enumerate(A):
        if pos[i] is None and w and free.get(w):
            near = next((pos[z] for z in range(i - 1, -1, -1) if pos[z] is not None and block[z] == block[i]), None)
            j = min(free[w], key=lambda q: abs(q - near)) if near is not None else free[w][0]
            free[w].remove(j)
            pos[i] = j
    line = [toks[j][1] if j is not None else None for j in pos]
    for order in (range(1, len(words)), range(len(words) - 2, -1, -1)):
        d = -1 if order.step > 0 else 1
        for i in order:
            if line[i] is None and block[i + d] == block[i]:
                line[i] = line[i + d]
    runs, i = [], 0
    while i < len(words):
        j = i
        while j + 1 < len(words) and line[j + 1] == line[i] and block[j + 1] == block[i]:
            j += 1
        bx = [toks[pos[z]][2] for z in range(i, j + 1) if pos[z] is not None]
        runs.append([[min(q[0] for q in bx), min(q[1] for q in bx), max(q[2] for q in bx), max(q[3] for q in bx)] if bx else None, " ".join(words[i:j + 1])])
        i = j + 1
    last = [60, 60, 400, 84]
    for r in runs:
        if r[0] is None:
            y = min(last[3] + 2, H - 24)
            r[0] = [last[0], y, min(W - 20, last[0] + 11 * len(r[1])), y + 22]
        if r[0][2] - r[0][0] < 6:
            r[0][2] = r[0][0] + 8 * len(r[1])
        last = r[0]
    return runs


def hidden(runs, mark, scale, height, left=0.0, bottom=0.0):
    """Content stream with invisible text. runs are in pixels of the page picture; scale turns them into points."""
    cs = ["q BT 3 Tr"]
    for n, m in enumerate(mark):
        cs.append(f"/LibF 4 Tf 100 Tz 1 0 0 1 {left + 6:.2f} {bottom + height - 8 - 5 * n:.2f} Tm <{(m + ' ').encode('utf-16-be').hex()}> Tj")
    for (x0, y0, x1, y1), t in runs:
        X, Y, wd = left + x0 * scale, bottom + height - (y1 - (y1 - y0) * .18) * scale, max(1, (x1 - x0) * scale)
        fs = max(1.2, min(max(4, min(30, (y1 - y0) * scale * .8)), wd / (len(t) * .25)))
        cs.append(f"/LibF {fs:.2f} Tf {100 * wd / (len(t) * .5 * fs):.2f} Tz 1 0 0 1 {X:.2f} {Y:.2f} Tm <{(t + ' ').encode('utf-16-be').hex()}> Tj")
    return "\n".join(cs + ["ET Q"]).encode()


def without_hidden_text(pdf, page, resources=None, depth=0, alpha=1.0):
    """Remove old invisible text, so that a search finds only the checked text. What is visible stays."""
    import pikepdf
    out, mode, stack = [], 0, []
    resources = resources or page.obj.get("/Resources")
    for o in pikepdf.parse_content_stream(page):
        op = str(o.operator)
        if op == "q":
            stack.append((mode, alpha))
        elif op == "Q" and stack:
            mode, alpha = stack.pop()
        elif op == "gs":
            alpha = fill_alpha(resources, o, alpha)
        elif op == "Tr":
            mode = int(o.operands[0])
        elif op in ("Tj", "TJ", "'", '"') and (mode == 3 or (mode == 0 and alpha == 0)):
            continue
        elif op == "Do" and depth < 5:
            x = resources.XObject[str(o.operands[0])]
            if x.Subtype == "/Form" and "/LibDone" not in x:
                x.LibDone = True
                without_hidden_text(pdf, x, x.get("/Resources", resources), depth + 1, alpha)
        out.append(o)
    raw = pikepdf.unparse_content_stream(out)
    if depth:
        page.write(raw)
    else:
        page.obj.Contents = pdf.make_indirect(pikepdf.Stream(pdf, raw))


# ---------------------------------------------------------------- one PDF


def smallest(raw):
    """The same JPEG in fewer bytes, if every pixel stays the same"""
    from PIL import Image
    best = raw
    try:
        import mozjpeg_lossless_optimization as mz
        m = mz.optimize(raw)
        if len(m) < len(best) and Image.open(io.BytesIO(m)).convert("RGB").tobytes() == Image.open(io.BytesIO(raw)).convert("RGB").tobytes():
            best = m
    except Exception:
        pass
    z = zlib.compress(best, 9)
    return (z, True) if len(z) + 60 < len(best) else (best, False)


def reading_copy(book, x, width, quality):
    im = scan.render(book, x["file"], x["page"], width)
    f = io.BytesIO()
    im.save(f, "JPEG", quality=quality, optimize=True, progressive=True)
    return f.getvalue()


def build(book, part, record, pages, out, small=None):
    """small: (width, quality) for reading copies -> counts of the page kinds"""
    import pikepdf
    from pikepdf import Array, Dictionary, Name, Stream, String
    from PIL import Image
    i, w = book.identity, book.words
    pdf, kinds, labels = pikepdf.new(), collections.Counter(), []
    F, seen, places = font(pdf), book.load("readings/tesseract.json", {}), book.load("readings/places.json", {})
    opened = {}
    for n, x in enumerate(part["pages"]):
        p = x["printed"]
        src = opened.get(x["file"]) or opened.setdefault(x["file"], pikepdf.open(book.job.dir / "originals" / x["file"]))
        old = src.pages[x["page"] - 1]
        kind, c, raw = ("render", None, None) if small else kind_of(book, x, old)
        blocks = text.parse(pages[p], p, part["kind"] == "front")
        with Image.open(book.picture(x)) as im:
            size = im.size
        runs = place_words(blocks, size, seen.get(f"{x['file']}-{x['page']:03d}", {}).get("words", []), places.get(p, []))
        mark = [f"[{text.page_name(p, w)}]"] + ([f"{i['title']}. ISBN {i['isbn'] or '-'}."] if n == 0 else [])
        box = [float(v) for v in old.mediabox]
        kinds[kind] += 1
        if kind == "page":
            pdf.pages.append(old)
            pg = pdf.pages[-1]
            if c["hidden"]:
                without_hidden_text(pdf, pg)
            crop = [float(v) for v in pg.cropbox]
            pg.contents_add(Stream(pdf, b"q"), prepend=True)
            res = pg.obj.get("/Resources") or Dictionary()
            pg.obj.Resources = res = pikepdf.Dictionary(res)
            fonts = pikepdf.Dictionary(res.get("/Font", Dictionary()))
            fonts.LibF = F
            res.Font = fonts
            scale = (crop[2] - crop[0]) / size[0]
            real = len(text.norm(without_addresses(visible_text(book, x)))) > .4 * len(text.norm(" ".join(t for _, t in runs)))        # its own letters can be searched already
            pg.contents_add(Stream(pdf, b"Q\n" + hidden([] if real else runs, mark, scale, crop[3] - crop[1], crop[0], crop[1])))
        else:
            if kind == "picture":
                _, m = c["images"][0]
                W, H, place = box[2] - box[0], box[3] - box[1], (m[0], m[3], m[4] - box[0], m[5] - box[1])
            else:
                raw = reading_copy(book, x, *(small or (1654, 85)))
                turned = int(old.obj.get("/Rotate", 0)) % 180 != 0
                W, H = (box[3] - box[1], box[2] - box[0]) if turned else (box[2] - box[0], box[3] - box[1])
                place = (W, H, 0, 0)
            f = 1 if 300 <= W <= 1000 else 499 / W          # some scans say that a page is two metres wide
            W, H, place = W * f, H * f, [v * f for v in place]
            jpg = Image.open(io.BytesIO(raw))
            bands = len(jpg.getbands())
            data, wrapped = smallest(raw)
            im = Stream(pdf, data)
            im.Type, im.Subtype, im.Width, im.Height, im.BitsPerComponent = Name.XObject, Name.Image, jpg.width, jpg.height, 8
            im.ColorSpace = Name.DeviceRGB if bands == 3 else Name.DeviceGray if bands == 1 else Name.DeviceCMYK
            if bands == 4 and jpg.info.get("adobe_transform") is not None:
                im.Decode = Array([1, 0, 1, 0, 1, 0, 1, 0])
            im.Filter = Array([Name.FlateDecode, Name.DCTDecode]) if wrapped else Name.DCTDecode
            pg = pdf.add_blank_page(page_size=(round(W, 2), round(H, 2)))
            pg.obj.Resources = Dictionary(XObject=Dictionary(Im0=pdf.make_indirect(im)), Font=Dictionary(LibF=F))
            pg.obj.Contents = pdf.make_indirect(Stream(pdf, f"q {place[0]:.3f} 0 0 {place[1]:.3f} {place[2]:.3f} {place[3]:.3f} cm /Im0 Do Q\n".encode() + hidden(runs, mark, W / size[0], H)))
        # the page labels of the PDF show the printed numbers
        roman = re.fullmatch("[ivxlc]+", p)
        before = part["pages"][n - 1]["printed"] if n else ""
        if p.isdigit():
            if not before.isdigit() or int(before) + 1 != int(p):
                labels += [n, Dictionary(S=Name.D, St=int(p))]
        elif roman and p in scan.ROMAN:
            if before not in scan.ROMAN or scan.ROMAN.index(before) + 1 != scan.ROMAN.index(p):
                labels += [n, Dictionary(S=Name.r, St=scan.ROMAN.index(p))]
        else:
            labels += [n, Dictionary(P=String(text.page_name(p, w).lower()))]
    r = pdf.Root
    r.PageLabels = pdf.make_indirect(Dictionary(Nums=Array(labels)))
    r.Lang, r.ViewerPreferences, r.PageMode = String(book.language), Dictionary(DisplayDocTitle=True), Name.UseOutlines
    at = {x["printed"]: n for n, x in enumerate(part["pages"])}
    with pdf.open_outline() as ol:
        parent = None
        for t in record["topics"]:
            if t["kind"] not in ("topic", "task"):
                continue
            it = pikepdf.OutlineItem(t["title"], at[t["page"]])
            if parent is None or (t["kind"] == "topic" and t.get("level") == 1):
                ol.root.append(it)
                parent = it
                it.is_closed = True
            else:
                parent.children.append(it)
    title = f"{i['title']}: " + (f"{part['label']}, {part['title']}" if part["label"] else part["title"])
    date, tag = record["date"], f"{book.id}, ISBN {i['isbn']}, resource version {i['version']}"
    with pdf.open_metadata(set_pikepdf_as_editor=False) as m:
        m["dc:title"], m["dc:creator"], m["dc:publisher"], m["dc:rights"] = title, [i["publisher"]], [i["publisher"]], i["copyright"]
        m["dc:language"], m["dc:identifier"], m["dc:description"], m["pdf:Keywords"] = [book.language], record["id"], record["citation"], tag
        m["xmp:CreateDate"] = m["xmp:ModifyDate"] = date + "T00:00:00Z"
        m["pdf:Producer"] = "Athanas Inspires AI Textbook Library"
    pdf.docinfo["/Title"], pdf.docinfo["/Author"], pdf.docinfo["/Subject"], pdf.docinfo["/Keywords"] = title, i["publisher"], record["citation"], tag
    pdf.docinfo["/Producer"], pdf.docinfo["/CreationDate"] = "Athanas Inspires AI Textbook Library", "D:" + date.replace("-", "") + "000000Z"
    pdf.save(out, object_stream_mode=pikepdf.ObjectStreamMode.generate, compress_streams=True, deterministic_id=True, linearize=False)
    if not scan.qpdf_ok(out):
        raise Stop(f"{out} is damaged")
    return kinds


def smaller(book, budget=BUDGET):
    """The largest page pictures that keep the book below the budget, tried on sample pages -> (width, quality)"""
    some = book.pages[:: max(1, len(book.pages) // 8)]
    for width, quality in ((1654, 82), (1480, 80), (1300, 78), (1200, 72), (1080, 68)):
        if sum(len(reading_copy(book, x, width, quality)) for x in some) / len(some) * len(book.pages) < budget * .95:
            return width, quality
    return 1080, 60


def verify(book, part, path, pages):
    """The finished PDF once more: number of pages, hidden text, and unchanged pictures -> list of problems"""
    import pypdfium2
    bad = []
    doc = pypdfium2.PdfDocument(str(path))
    if len(doc) != len(part["pages"]):
        return [f"{path.name}: {len(doc)} pages instead of {len(part['pages'])}"]
    w = book.words
    for n, x in enumerate(part["pages"]):
        t = doc[n].get_textpage().get_text_range()
        if f"[{text.page_name(x['printed'], w)}]" not in t:
            bad.append(f"{path.name} page {n + 1}: the mark of printed page {x['printed']} is missing in the hidden text")
        want = collections.Counter(q for _, s in text.printed_text(text.parse(pages[x["printed"]], x["printed"], part["kind"] == "front")) for q in text.norm(s))
        lost = sum((want - collections.Counter(text.norm(t))).values())
        if lost > max(3, .03 * sum(want.values())):
            bad.append(f"{path.name} page {n + 1}: {lost} of {sum(want.values())} words cannot be searched")
    doc.close()
    return bad
