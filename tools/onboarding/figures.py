"""Cut every figure out of the page pictures."""

from . import scan, text
from .base import WIDTH, Stop


def flat(t):
    return "".join(text.norm(t)).replace("'", "")


def native_width(book, page):
    """Width in pixels of the largest picture inside the PDF page, so that figures keep their sharpness"""
    pg = scan.document(book, page["file"])[page["page"] - 1]
    best = 0
    for o in pg.get_objects(max_depth=4):
        if o.type == 3:                                     # an image
            try:
                w, _ = o.get_px_size()
                a, b, c, d = o.get_bounds()
            except Exception:
                continue
            if c - a > .1:
                best = max(best, w * pg.get_width() / (c - a))
    return int(min(best, 2600)) if best > 500 else 1600     # a page that is drawn, not scanned, has no width of its own


def proposals(book, printed, blocks, places):
    """A box in percent for every figure of one page, from the lines above its caption -> list of box or None"""
    from PIL import Image
    page = next(p for p in book.pages if p["printed"] == printed)
    with Image.open(book.picture(page)) as q:
        H = q.height
    lines = sorted(places, key=lambda l: l[1])
    body = [flat(t) for k, t in text.printed_text([b for b in blocks if b["type"] != "figure"])]
    inside = "".join(flat(w) for b in blocks if b["type"] == "figure" for w in b["words"])

    def belongs(t):
        """Is this line part of the running text? Short words can be labels inside a picture, so they count only when they end or fill a paragraph."""
        t = flat(t)
        if len(t) < 3 or (t in inside and t not in body):
            return False
        return any(t == b or (len(t) > 18 and t in b) or (len(t) > 5 and b.endswith(t) and t not in inside) for b in body)
    is_body = [belongs(l[4]) for l in lines]
    out, taken = [], []
    for b in (b for b in blocks if b["type"] == "figure"):
        if not b["number"]:
            out.append(None)
            continue
        want = flat(f"{b['label']} {b['number']}")
        cap = next((l for l in lines if flat(l[4]).startswith(want)), None)
        if not cap:
            out.append(None)
            continue
        tops = [l[3] for l, y in zip(lines, is_body) if y and l[3] <= cap[1] + 4] + [t[3] for t in taken if t[3] <= cap[1]]
        top = max(tops, default=.04 * H)
        box = None if cap[1] - top < .035 * H else [6.0, 100 * (top + 4) / H, 94.0, 100 * (cap[1] - 4) / H]
        cap_end = max([l[3] for l in lines if cap[1] <= l[1] < cap[3] + 40 and flat(l[4]) and flat(l[4]) in flat(f"{b['label']} {b['number']} {b['caption']}")], default=cap[3])
        taken.append([0, 0, WIDTH, cap_end])
        out.append(box)
    if None in out:                                         # pictures without a number: the empty bands of the page
        used = sorted([(l[1], l[3]) for l, y in zip(lines, is_body) if y] + [(b_[1] * H / 100, b_[3] * H / 100) for b_ in out if b_])
        bands, y = [], .06 * H
        for a, b_ in used + [(.93 * H, .93 * H)]:
            if a - y > .05 * H:
                bands.append([6.0, 100 * (y + 3) / H, 94.0, 100 * (a - 3) / H])
            y = max(y, b_)
        for n, b_ in enumerate(out):
            if b_ is None and bands:
                out[n] = bands.pop(0)
    return [[round(v, 1) for v in b] if b else None for b in out]


def trim(im, pad=8):
    import numpy as np
    a = np.asarray(im.convert("L")).astype(int)
    edge = int(np.median(np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])))
    m = abs(a - edge) > 18
    ys, xs = np.where(m.sum(1) > 2)[0], np.where(m.sum(0) > 2)[0]
    if len(ys) < 20 or len(xs) < 20:
        return im
    return im.crop((max(0, xs[0] - pad), max(0, ys[0] - pad), min(im.width, xs[-1] + pad), min(im.height, ys[-1] + pad)))


def cut(book, page, box):
    im = scan.render(book, page["file"], page["page"], native_width(book, page))
    x0, y0, x1, y1 = box
    return trim(im.crop((int(im.width * x0 / 100), int(im.height * y0 / 100), int(im.width * x1 / 100), int(im.height * y1 / 100))))


def step(book, say=print):
    """Cut all figures. boxes.json holds the places that somebody corrected: {"45/1": [left, top, right, bottom]} in percent of the page,
    or a list of [page, box] pairs when one figure runs over two pages. -> (figures, those without a place, sheets)"""
    from PIL import Image
    book.need("read", "read")
    pages, places = text.load(book), book.load("readings/places.json", {})
    fixed, used, out, open_ = book.load("boxes.json", {}), {}, [], []
    folder = book.path("figures")
    folder.mkdir(exist_ok=True)
    for f in folder.glob("*.jpg"):
        f.unlink()
    at = {p["printed"]: p for p in book.pages}
    for part in book.parts():
        listed = text.figures_of(book, part, pages)
        for x in part["pages"]:
            p = x["printed"]
            blocks = text.parse(pages[p], p, part["kind"] == "front")
            mine = [f for f in listed if f["page"] == p]
            guess = proposals(book, p, blocks, places.get(p, [])) if mine else []
            for n, (f, g) in enumerate(zip(mine, guess), 1):
                key = f"{p}/{n}"
                box = fixed.get(key) or g
                if not box:
                    open_.append(f"{key} ({f['label']} {f['number']}{f['caption'][:40]})")
                    continue
                if isinstance(box[0], (int, float)):
                    im = cut(book, x, box)
                else:
                    bits = [cut(book, at[str(q)], b) for q, b in box]
                    im = Image.new("RGB", (max(i.width for i in bits), sum(i.height for i in bits) + 10 * (len(bits) - 1)), "white")
                    y = 0
                    for i in bits:
                        im.paste(i, ((im.width - i.width) // 2, y))
                        y += i.height + 10
                if im.width > 1600:
                    im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
                im.save(folder / f["file"], quality=88, optimize=True, progressive=True)
                used[key] = box
                out.append(dict(key=key, file=f["file"], size=im.size, what=f"{f['label']} {f['number']} {f['caption']}".strip()))
    book.save("boxes-used.json", used)
    book.save("figures.json", out)
    book.undo("figures")
    say(f"  {len(out)} figures cut")
    return out, open_, sheets(book, out)


def sheets(book, figs, per=24):
    from PIL import Image, ImageDraw
    out = []
    for k in range(0, len(figs), per):
        S = Image.new("RGB", (6 * 330, 4 * 330), (110, 110, 110))
        d = ImageDraw.Draw(S)
        for n, f in enumerate(figs[k:k + per]):
            im = Image.open(book.path("figures", f["file"]))
            im.thumbnail((322, 296))
            x, y = (n % 6) * 330 + 4, (n // 6) * 330 + 26
            S.paste(im, (x, y))
            d.text((x, y - 23), f"{f['key']}  {f['what'][:30]}", fill="white", font=scan.font(15))
        p = book.path("look", "figures", f"{k // per + 1:02d}.jpg")
        p.parent.mkdir(parents=True, exist_ok=True)
        S.save(p, quality=86)
        out.append(str(p))
    return out


def accept(book):
    """Somebody looked at every sheet and found every figure whole and clean"""
    pages = text.load(book)
    want = {f["file"] for part in book.parts() for f in text.figures_of(book, part, pages)}
    have = {f["file"] for f in book.load("figures.json", [])}
    if want != have or not all(book.path("figures", f).is_file() for f in want):
        raise Stop(f"The figures do not match the text (missing: {', '.join(sorted(want - have)[:5]) or 'none'}; too many: {', '.join(sorted(have - want)[:5]) or 'none'}). Run: onboard.py figures --book {book.key}")
    book.did("figures")
    return len(want)
