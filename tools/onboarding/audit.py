"""Accuracy check: random pages are typed again by somebody who sees only the pictures, and the two texts are compared word by word."""
import collections
import datetime
import difflib
import json
import random
import re
import shutil
import unicodedata

from . import text
from .base import Stop

PASS = 0.005
HOW = """Type every page in this folder again, exactly as it is printed.

You must not look at any other copy of this book: not at the library, not at the website, not at other files of this work folder.

1. Write one text file for each picture, with the same name: P01.png becomes P01.txt, in the folder “typed” next to this one.
2. Type every word, number and sign in reading order. Keep printed mistakes. Do not correct, shorten or explain anything.
3. Leave out only the page number at the edge, watermarks, and marks that the printer or a website put on the page.
4. Start a new line where a new paragraph, heading or list item starts. Type a table row by row, with | between the cells. A cell that covers several rows is typed once.
5. Write the words inside a picture as {picture: words}. Write a line for an answer as ____ and an empty table cell as [blank].
6. If you cannot read a word, write (?) in its place. Do not guess.
"""
MARKS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-", "…": "..."})


def core(w):
    return re.sub(r"^[^\w√°×÷=+<>%]+|[^\w√°×÷=+<>%]+$", "", w)


def tokens(lines):
    t = re.sub(r"_{2,}|\.{4,}", " ", unicodedata.normalize("NFKC", " ".join(lines)).translate(MARKS))
    return [c for c in (core(w) for w in t.split()) if c]


def sample(book, seed=None, pages_wanted=0):
    """Draw at least 10 numbered pages, with pages of every part, and the front pages that carry the ISBN or certificate."""
    from PIL import Image
    book.need("read", "read")
    pages = text.load(book)
    if len(book.load("proof.json", {})) < len(book.pages):
        raise Stop("Compare every page with its picture first. The sample measures the finished text.")
    d = book.path("audit")
    if (d / "key.json").is_file():
        old = d / "result.json"
        if not old.is_file():
            raise Stop(f"A sample is waiting already. Its pages are in {d / 'to-type'}, the typed files go into {d / 'typed'}. Then: compare")
        result = json.loads(old.read_text(encoding="utf-8"))
        if result["passed"]:
            raise Stop("This book has passed already.")
        history = book.load("audit-history.json", []) + [result]
        book.save("audit-history.json", history)
        shutil.move(str(d), str(book.path(f"audit-{len(history)}")))
    n = 1 + len(book.load("audit-history.json", []))        # every new sample draws other pages
    seed = seed or f"{book.id} {book.identity['version']} sample {n}"
    rnd = random.Random(seed)
    parts = [p for p in book.parts() if p["kind"] != "front"]
    numbered = {p["suffix"]: [x for x in p["pages"] if x["printed"].isdigit() and [b for b in text.parse(pages[x["printed"]], x["printed"]) if b["type"] != "note"]] for p in parts}
    total = sum(map(len, numbered.values()))
    size = min(total, max(12, len(parts), round(total * .06), int(pages_wanted or 0)))
    quota = {k: min(1, len(v)) for k, v in numbered.items()}
    while sum(quota.values()) < size:                       # the next page goes to the part that is covered least for its length
        k = max((k for k in numbered if quota[k] < len(numbered[k])), key=lambda k: len(numbered[k]) / (quota[k] + 1))
        quota[k] += 1
    pick = [x for k, v in numbered.items() for x in rnd.sample(v, quota[k])]
    rnd.shuffle(pick)
    i = book.identity
    ids = [x for p in book.parts() if p["kind"] == "front" for x in p["pages"] if any(v and v in " ".join(pages[x["printed"]]) for v in (i["isbn"], (i.get("approval") or {}).get("number")))]
    (d / "to-type").mkdir(parents=True)
    (d / "typed").mkdir()
    key = {}
    for n, x in enumerate(pick + ids[:3], 1):
        name = f"P{n:02d}"
        from . import scan
        scan.render(book, x["file"], x["page"], 1500).save(d / "to-type" / f"{name}.png")
        key[name] = dict(printed=x["printed"], kind="random" if n <= len(pick) else "identification", text=text.printed_text(text.parse(pages[x["printed"]], x["printed"], n > len(pick))))
    Image.init()
    (d / "to-type" / "HOW-TO-TYPE.txt").write_text(HOW, encoding="utf-8")
    book.save("audit/key.json", dict(seed=seed, date=datetime.date.today().isoformat(), pages=key))
    book.undo("audit")
    return d / "to-type", len(pick), len(ids[:3])


def typed(path):
    out, inside = [], []
    for l in path.read_text(encoding="utf-8").split("\n"):
        inside += re.findall(r"\{picture:?([^}]*)\}", l)
        out.append(re.sub(r"\{picture:?[^}]*\}|\[blank\]|\[wazi\]", " ", l).replace("|", " "))
    return out, inside


def differences(book):
    """Every difference between the text at sampling time and the typed pages -> {id: [ours, typed, context]}"""
    key, out, words = book.load("audit/key.json"), {}, {}
    if not key:
        raise Stop(f"Run first: onboard.py sample --book {book.key}")
    missing = [n for n in key["pages"] if not book.path("audit", "typed", f"{n}.txt").is_file()]
    if missing:
        raise Stop(f"These pages were not typed yet: {', '.join(missing)}")
    for name, e in key["pages"].items():
        theirs, pics = typed(book.path("audit", "typed", f"{name}.txt"))
        a = tokens([t for k, t in e["text"] if k != "words"])
        b = tokens(theirs)
        words[name] = b
        labels = collections.Counter(tokens([t for k, t in e["text"] if k == "words"]))
        others = collections.Counter(tokens(pics))
        blocks = [(a[i1:i2], b[j1:j2], b[max(0, j1 - 4):j2 + 4]) for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]
        # the same words in another place are a question of order, not of accuracy
        ours, their = collections.Counter(w for x in blocks for w in x[0]), collections.Counter(w for x in blocks for w in x[1])
        both = ours & their
        n = 0
        for x, y, around in blocks:
            keep = []
            for side, pool in ((x, both.copy()), (y, both.copy())):
                rest = []
                for w in side:
                    if pool[w] > 0:
                        pool[w] -= 1
                    else:
                        rest.append(w)
                keep.append(rest)
            keep[1] = [w for w in keep[1] if not take(labels, w)]
            keep[0] = [w for w in keep[0] if not take(others, w)]
            if "".join(keep[0]).lower() == "".join(keep[1]).lower():
                continue
            n += 1
            out[f"{name}-{n}"] = [" ".join(keep[0]), " ".join(keep[1]), " ".join(around)]
    return key, words, out


def take(pool, w):
    if pool[w] > 0:
        pool[w] -= 1
        return True
    return False


def compare(book, typed_by="ai"):
    """-> (result or None, open differences). differences.txt gets one line for each difference; the word after the number says who was right."""
    key, words, diff = differences(book)
    f = book.path("audit", "differences.txt")
    given = {}
    for l in f.read_text(encoding="utf-8").splitlines() if f.is_file() else []:
        x = [q.strip() for q in l.split("|")]
        if len(x) >= 4 and re.fullmatch(r"P\d+-\d+", x[0]):
            given[(x[0], x[2], x[3])] = (x[1], x[5] if len(x) > 5 else "")
    lines = ["# Look at the page picture for every line. Replace the ? with one of these words, and say at the end of the line what the page shows:",
             "#   library   the library's text was wrong (then also correct text.txt)", "#   typed     the typed page was wrong", "#   layout    both have the same words, only their order or cutting differs",
             "# number | who was wrong | library | typed | words around it | what the page shows"]
    open_, wrong = [], []
    for i, (a, b, c) in diff.items():
        a, b, c = (q.replace("|", "/") for q in (a, b, c))
        who, why = given.get((i, a, b), ("?", ""))
        lines.append(f"{i} | {who} | {a} | {b} | {c} | {why}")
        if who not in ("library", "typed", "layout") or len(why) < 4:
            open_.append(i)
        elif who == "library":
            wrong.append((i, a, b))
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if open_:
        return None, open_
    rnd = [n for n, e in key["pages"].items() if e["kind"] == "random"]
    size = lambda ns: sum(max(len(a.split()), len(b.split())) for i, a, b in wrong if i.split("-")[0] in ns)
    total, errors = sum(len(words[n]) for n in rnd), size(rnd)
    serious = [f"{a} / {b}" for _, a, b in wrong if any(text.critical(w.lower(), book.language) for w in (a + " " + b).split())]
    others = [n for n in key["pages"] if n not in rnd]
    every = [w for n in rnd for w in words[n]]
    result = dict(reviewer=typed_by, date=key["date"], seed=key["seed"], pages=sorted((key["pages"][n]["printed"] for n in rnd), key=int), words=total, word_differences=errors,
                  identification_pages=[key["pages"][n]["printed"] for n in others], identification_differences=size(others),
                  numbers_units_negatives=sum(text.critical(w.lower(), book.language) or bool(re.fullmatch(text.UNIT, w.lower())) for w in every), numbers_units_negatives_differences=len(serious),
                  settled=len(diff), passed=total > 0 and errors <= PASS * total and not serious and not size(others))
    book.save("audit/result.json", result)
    if result["passed"]:
        book.did("audit")
    else:
        book.undo("audit")
    return result, []
