"""The page text format (docs/ONBOARDING-PROTOCOL.md, step 5): reading it, checking it, and writing the library's Markdown from it."""
import collections
import json
import re
import unicodedata

from .base import ORDINAL, Stop

STEP = {1: "# ", 2: "## ", 3: "### ", 4: "#### "}
NUMBERED = re.compile(r"^(?P<label>[^\d:]*?)\s*(?P<number>\d+(?:\.\d+)*(?:\s?\([a-z]\)|[a-z](?![a-z]))?)\s*[:.]?\s*(?P<rest>.*)$")
ADDED = re.compile(r"\[(?:picture|picha):[^\]]*\]|\[blank\]|\[wazi\]|\[[^\]]*\]")


def load(book):
    """text.txt -> {printed page: [lines]}"""
    p = book.path("text.txt")
    if not p.is_file():
        raise Stop(f"Run first: onboard.py read --book {book.key}")
    out, now = {}, None
    for n, l in enumerate(p.read_text(encoding="utf-8").replace("\r", "").split("\n"), 1):
        if l.startswith("=== "):
            now = l[4:].strip()
            if now in out:
                raise Stop(f"text.txt line {n}: page {now} is there twice")
            out[now] = []
        elif l.strip() and now is None:
            raise Stop(f"text.txt line {n}: text before the first line with ===")
        elif now is not None:
            out[now].append(l.rstrip())
    return {k: v for k, v in out.items()}


def parse(lines, where="", front=False):
    """Lines of one page -> list of blocks. Every block is a dict with “type”."""
    out, i = [], 0
    fail = lambda text: (_ for _ in ()).throw(Stop(f"text.txt, page {where}: {text}"))
    lines = list(lines)
    while i < len(lines):
        l = lines[i]
        i += 1
        if not l.strip() or l == "<blank>":
            continue
        if l == "```":
            try:
                j = lines.index("```", i)
            except ValueError:
                fail("a block that begins with ``` has no end")
            out.append(dict(type="sum", text="\n".join(x or " " for x in lines[i:j])))
            i = j + 1
            continue
        m = re.match(r"(#{1,4}) (.+)$", l)
        if m:
            out.append(dict(type="head", level=max(2, len(m[1])) if front else len(m[1]), text=m[2].strip()))
            continue
        m = re.match(r"\[\[(.+)\]\]$", l)
        if m:
            out.append(dict(type="box", text=m[1].strip()))
            continue
        m = re.match(r"([%:])(.+?) ?\| ?(.*)$", l)
        if m:
            out.append(dict(type="label" if m[1] == "%" or front else "term", text=m[2].strip(), rest=m[3].strip()))
            continue
        m = re.match(r"@(fig|pic|tab)\b ?(.*)$", l)
        if m:
            if m[1] == "tab":
                out.append(dict(type="table-title", text=m[2].strip()))
                continue
            b = dict(type="figure", label="", number="", caption=m[2].strip(), words=[], description="")
            if m[1] == "fig":
                q = NUMBERED.match(m[2].strip())
                if not q:
                    fail(f"“{l}” has no number. Use @pic for a picture without a number.")
                b.update(label=q["label"].strip(), number=re.sub(r"\s", "", q["number"]), caption=q["rest"].strip())
            while i < len(lines) and re.match(r"[~?] ", lines[i]):
                if lines[i][0] == "~":
                    b["words"] += [x.strip() for x in lines[i][2:].split(";") if x.strip()]
                else:
                    b["description"] = (b["description"] + " " + lines[i][2:].strip()).strip()
                i += 1
            out.append(b)
            continue
        if re.match(r"[~?] ", l):
            fail(f"“{l[:60]}” must stand directly below a figure")
        m = re.match(r"! (.*?)(?: \| (.+))?$", l)
        if m:
            out.append(dict(type="note", quote=m[1].strip() if m[2] else "", text=(m[2] or m[1]).strip()))
            continue
        if l.startswith("| "):
            rows = [l]
            while i < len(lines) and lines[i].startswith("| "):
                rows.append(lines[i])
                i += 1
            cells = [[c.strip() for c in re.split(r"(?<!\\)\|", r.strip())[1:-1]] for r in rows]
            if len({len(c) for c in cells}) != 1 or not cells[0]:
                fail(f"the rows of the table “{rows[0][:50]}” do not have the same number of cells")
            if any(not c for r in cells for c in r):
                fail(f"the table “{rows[0][:50]}” has an empty cell. Write [blank], or [wazi] in a Kiswahili book.")
            if len(cells) < 2:
                fail(f"the table “{rows[0][:50]}” has only one row. The first row is the heading.")
            out.append(dict(type="table", rows=cells))
            continue
        m = re.match(r"_(.+)_$", l)
        if m and "_" not in m[1]:
            out.append(dict(type="italic", text=m[1]))
            continue
        m = re.match(r"(\d+)\.(?: (.*))?$", l)
        if m:
            out.append(dict(type="number", number=m[1], text=(m[2] or "").strip()))
            continue
        m = re.match(r"\(([a-z]{1,4})\) (.*)$", l)
        if m:
            out.append(dict(type="letter", number=m[1], text=m[2].strip()))
            continue
        if l.startswith("@") or l.startswith("==="):
            fail(f"“{l[:60]}” is not a known sign")
        out.append(dict(type="text", text=l.strip()))
    return out


def printed_text(blocks):
    """Only the words that the book prints, in reading order -> [(kind, text)]"""
    out = []
    for b in blocks:
        t = b["type"]
        if t in ("head", "box", "italic", "text", "table-title"):
            out.append((t, b["text"]))
        elif t in ("label", "term"):
            out.append((t, f"{b['text']} {b['rest']}"))
        elif t == "number":
            out.append((t, f"{b['number']}. {b['text']}"))
        elif t == "letter":
            out.append((t, f"({b['number']}) {b['text']}"))
        elif t == "sum":
            out += [(t, x) for x in b["text"].split("\n")]
        elif t == "figure":
            if b["words"]:
                out.append(("words", " ".join(b["words"])))
            if b["number"]:
                out.append((t, f"{b['label']} {b['number']}: {b['caption']}".strip()))
        elif t == "table":
            last = None
            for r in b["rows"]:
                r = [ADDED.sub("", c).strip() for c in r]
                key = r[0]
                out.append(("row", " ".join(c for c in (r[1:] if key and key == last else r) if c)))
                last = key
    return [(k, re.sub(r"\s+", " ", re.sub(r"\[(?:picture|picha):[^\]]*\]", "", t)).strip() if k != "sum" else t) for k, t in out if t.strip()]


# ---------------------------------------------------------------- checks


def norm(t):
    t = unicodedata.normalize("NFKC", t).lower().replace("’", "'").replace("‘", "'")
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", t)


NEGATIVE = {"en": r"not|no|never|cannot|without|none|nor|\w+n't", "sw": r"si|sio|siyo|hapana|hakuna|haina|hayana|hawana|hana|bila|wala|kamwe|ha[a-z]{4,}|usi[a-z]{2,}|msi[a-z]{2,}|\w*(?:sio|siyo|siye|zisizo|visivyo|yasiyo|isiyo)\w*"}
UNIT = r"cm|mm|m|km|g|kg|mg|ml|l|litres?|metres?|grams?|minutes?|hours?|seconds?|days?|degrees?|dakika|saa|sekunde|siku|nyuzi|digrii|lita|gramu|mita|c|f"


def critical(w, language):
    return bool(re.search(r"\d", w) or re.fullmatch(NEGATIVE["sw" if language == "sw" else "en"], w))


def confirm(book, pages, readings):
    """Compare the text with what the programs read.
    -> counts, words that no program saw, words that every program saw but the text lacks"""
    count, alone, lost = collections.Counter(), [], []
    for p in book.pages:
        blocks = parse(pages[p["printed"]], p["printed"])
        mine = [w for _, t in printed_text(blocks) for w in norm(t)]
        seen = {k: norm(v) for k, v in readings.texts(p).items()}
        machine = [k for k in ("tesseract", "rapid", "own") if k in seen]
        sets = {k: set(seen[k]) for k in machine}
        blob = {k: "".join(seen[k]) for k in machine}
        has = lambda k, w: w in sets[k] or (len(w) > 3 and w.replace("'", "") in blob[k].replace("'", ""))
        for w in mine:
            n = sum(has(k, w) for k in machine)
            count["words"] += 1
            count["two"] += n >= 2
            if not n:
                alone.append((p["printed"], w))
        have = collections.Counter(mine)
        joined = "".join(mine)
        described = " ".join(b.get("description", "") + " " + b.get("text", "") for b in blocks if b["type"] in ("figure", "note", "text"))
        extra = set(norm(described))
        if len(machine) >= 2:
            both = set.intersection(*(sets[k] for k in machine[:2]))
            for w in sorted(both):
                if w not in have and not (len(w) > 3 and w in joined) and (len(w) > 2 or w.isdigit()) and w not in extra:
                    lost.append((p["printed"], w))
    return count, alone, lost


def accepted(book):
    """accepted.txt: page | word | reason. Differences that somebody looked at on the page. The page * means every page."""
    p = book.path("accepted.txt")
    out = set()
    for l in p.read_text(encoding="utf-8").splitlines() if p.is_file() else []:
        x = [q.strip() for q in l.split("|")]
        if len(x) >= 3 and x[2] and not l.startswith("#"):
            out |= {(x[0], w) for w in norm(x[1])}
    return out


def printed_marks(book):
    """Pages where the book itself prints “(?)”, confirmed on the page: a line “page | (?) | reason” in accepted.txt"""
    p = book.path("accepted.txt")
    rows = (l.split("|") for l in (p.read_text(encoding="utf-8").splitlines() if p.is_file() else []) if not l.startswith("#"))
    return {x[0].strip() for x in rows if len(x) >= 3 and x[1].strip() == "(?)" and x[2].strip()}


def check(book):
    """-> (problems that stop the work, points to look at, counts)"""
    from .reading import Readings
    pages, want = load(book), [p["printed"] for p in book.pages]
    stop, look = [], []
    for p in want:
        if p not in pages:
            stop.append(f"page {p} has no text (a line “=== {p}” is missing)")
    stop += [f"page {p} is in text.txt but not in the page list" for p in pages if p not in want]
    if stop:
        return stop, look, {}
    proof = book.load("proof.json", {})
    unread = [p for p in want if p not in proof]
    if unread:
        stop.append(f"{len(unread)} pages were not compared with their picture yet: {', '.join(unread[:15])}{' …' if len(unread) > 15 else ''}")
    from .records import changed_after_audit
    stop += [f"page {p}: the text was changed after it was compared with the picture. Compare it again, then: onboard.py done --work … --book {book.key} --pages {p}" for p in changed_after_audit(book)]
    lang = book.language
    for part in book.parts():
        figures, seen_title = [], False
        for x in part["pages"]:
            p = x["printed"]
            last = None
            for b in parse(pages[p], p, part["kind"] == "front"):
                t = b["type"]
                seen_title |= t == "head" and b["level"] == 1
                if t == "figure":
                    if b["number"]:
                        figures.append((b["number"], p))
                    if len(b["description"]) < 12:
                        stop.append(f"page {p}: {b['label'] or 'the picture'} {b['number'] or b['caption']} has no description (a line that starts with “? ”)")
                if t == "head" and re.match(r"[a-z]", b["text"]):
                    look.append(f"page {p}: the heading “{b['text']}” begins with a small letter")
                if t == "number":
                    n = int(b["number"])
                    if last is not None and n not in (last + 1, 1):
                        look.append(f"page {p}: the list goes from {last} to {n}")
                    last = n
                elif t in ("head", "box"):
                    last = None
                s = b.get("text", "") + b.get("rest", "")
                s += " ".join(c for r in b.get("rows", []) for c in r)
                for bad in ("\ufffd", "[?]", "(?)"):
                    if bad in s and not (bad == "(?)" and p in printed_marks(book)):
                        stop.append(f"page {p}: “{bad}” is still in the text: {s[:60]}")
                m = re.search(r"(\b\w{4,}\b) \1\b", s)
                if m:
                    look.append(f"page {p}: the word “{m[1]}” stands twice")
        if part["kind"] != "front" and not seen_title:
            stop.append(f"{part['label'] or part['title']}: the title is missing (a line that starts with “# ”)")
        base = [int(re.match(r"\d+", n.split(".")[-1])[0]) for n, _ in figures]
        for (n, p), a, b in zip(figures[1:], base, base[1:]):
            if b not in (a, a + 1):
                look.append(f"page {p}: figure {n} comes after figure {figures[figures.index((n, p)) - 1][0]}")
        for n, c in collections.Counter(n for n, _ in figures).items():
            if c > 1:
                look.append(f"{part['label'] or part['title']}: figure number {n} is used {c} times")
    count, alone, lost = confirm(book, pages, Readings(book))
    ok = accepted(book)
    for title, rows in (("no program read this in the picture", alone), ("both programs read this, but the text lacks it", lost)):
        soft, often = {}, collections.Counter(w for _, w in rows)
        for p, w in rows:
            if (p, w) in ok or ("*", w) in ok:
                continue
            if critical(w, lang):
                stop.append(f"page {p}: “{w}”: {title}")
            elif often[w] > max(6, .15 * len(want)):        # a watermark or running title
                soft.setdefault("on many pages", {})[w] = 1
            else:
                soft.setdefault(f"page {p}", {})[w] = 1
        look += [f"{p}: {title}: {', '.join(ws)}" for p, ws in soft.items()]
    return stop, look, dict(words=count["words"], alike=count["two"], alone=len(alone), lost=len(lost))


# ---------------------------------------------------------------- Markdown


def citation(book, part=None):
    i, w = book.identity, book.words
    s = f"{i['publisher']} ({i['year']}). {i['title']}. " if i["year"] else f"{i['publisher']}. {i['title']}. "
    if i["edition"]:
        s += i["edition"] + ". "
    if i["isbn"]:
        s += f"ISBN {i['isbn']}."
    if part and part["kind"] != "front":
        name = f"Chapter {part['number']}" if part["label"] == f"Chapter {ORDINAL['en'][min(part['number'], 20)]}" else part["label"]
        label = f"{name}: {part['title']}" if name else part["title"]
        one = part["a"] == part["b"]
        s += f" {label}, {'uk.' if book.language == 'sw' else 'p.' if one else 'pp.'} {part['a'] if one else part['a'] + '–' + part['b']}."
    return f"{s.strip()} Athanas Inspires AI Textbook Library, {book.id}, {w['version']} {i['version']}."


def quoted(v):
    return json.dumps(v, ensure_ascii=False)


def cell(c):
    return re.sub(r"(?<!\\)\|", r"\\|", c)


def safe(t):
    """A printed line that begins like a Markdown sign gets a backslash, so that nothing is read as a list or heading."""
    return "\\" + t if re.match(r"([-*+>#|] |\||```|#{1,6} |\d+\. |\([a-z]{1,4}\) )", t) else t


def figure_file(book, part, block, used):
    """fig-03, fig-03a, fig-01-12 for numbered figures; pic-045-1 for pictures without a number"""
    if block["number"]:
        base = "fig-" + "-".join(re.sub(r"\D*(\d+)\W*([a-z]?)\W*", lambda m: f"{int(m[1]):02d}{m[2]}", x) for x in block["number"].split("."))
        names = [base] + [f"{base}-{n}" for n in range(2, 99)]
    else:
        page = block["page"].zfill(3) if block["page"].isdigit() else re.sub("[^a-z]+", "-", block["page"].lower())
        names = [f"pic-{page}-{n}" for n in range(1, 99)]
    s = next(n for n in names if n not in used)
    used.add(s)
    return f"{book.id}-{part['suffix']}-{s}.jpg"


def figures_of(book, part, pages):
    """Every figure of a part with its page and file name"""
    out, used = [], set()
    for x in part["pages"]:
        for b in parse(pages[x["printed"]], x["printed"], part["kind"] == "front"):
            if b["type"] == "figure":
                b["page"] = x["printed"]
                b["file"] = figure_file(book, part, b, used)
                out.append(b)
    return out


def source_words(book, page, w):
    s = next(s for s in book.sources if s["file"] == page["file"])
    if s.get("origin"):
        return f"{s['origin']}, {'ukurasa' if book.language == 'sw' else 'page'} {page['page']}"
    main = [q["file"] for q in book.sources if not q.get("origin")]
    return f"{w['source']} {page['page']}" + (f" ({'faili' if book.language == 'sw' else 'file'} {main.index(page['file']) + 1})" if len(main) > 1 else "")


def page_name(printed, w):
    return {"cover": w["cover"], "back cover": w["back"]}.get(printed, printed if not re.fullmatch(r"\d+|[ivxlc]+", printed) else f"{w['page']} {printed}")


def markdown(book, part, pages, date):
    """One chapter (or the front pages) in the library's Markdown -> dict(id, text, topics, figures, notes, citation)"""
    i, w = book.identity, book.words
    pid, cite, front = f"{book.id}-{part['suffix']}", citation(book, part), part["kind"] == "front"
    meta = [("id", pid), ("textbook", i["title"]), ("textbook_id", book.id), ("subject", i["subject_name"]), ("medium", {"em": "English", "km": "Kiswahili"}.get(i["medium"], "both")), ("language", i["language"]), ("level", names(book)["level"]),
            ("resource_type", names(book)["type"]), ("publisher", i["publisher"]), ("publication", i["publication"]), ("edition", i["edition"] or "not stated in the book"), ("isbn", i["isbn"])]
    meta += [("part", "front pages and covers"), ("printed_pages", ", ".join(x["printed"] for x in part["pages"]))] if front else [(part["kind"], part["number"]), (part["kind"] + "_title", part["title"]), ("printed_pages", f"{part['a']}-{part['b']}")]
    meta += [("pdf_file", pid + ".pdf"), ("status", "verified"), ("resource_version", i["version"]), ("processed", date), ("rights", i["copyright"]), ("citation", cite)]
    out, topics, figs, notes, title, colon = [], [], [], [], "", False
    files = {(b["page"], n): b["file"] for n, b in enumerate(figures_of(book, part, pages))}
    k = 0
    for n, x in enumerate(part["pages"], 1):
        p = x["printed"]
        out.append(f"**[{page_name(p, w)} | {w['pdf']} {n} | {source_words(book, x, w)}]**")
        blocks, run = parse(pages[p], p, front), []
        if not [b for b in blocks if b["type"] != "note"]:
            out.append(f"[{w['blank']}]")
        for b in blocks + [dict(type="end")]:
            t = b["type"]
            if t == "number":
                run.append(f"{b['number']}. {b['text']}".rstrip())
                continue
            if run:
                out.append("\n".join(run))
                run = []
            if t == "head":
                if b["level"] == 1:
                    if title:
                        raise Stop(f"page {p}: a second title (“# {b['text']}”) in {part['label'] or part['title']}")
                    title = b["text"]
                    continue
                out.append("#" * b["level"] + " " + b["text"])
                if b["level"] < 4:
                    topics.append(dict(kind="topic", level=b["level"] - 1, title=b["text"], page=p))
            elif t == "box":
                out.append("### " + b["text"])
                topics.append(dict(kind="task", title=b["text"], page=p))
            elif t == "label":
                out.append(f"**{b['text']}** {b['rest']}".rstrip())
            elif t == "term":
                printed = b["text"].endswith(":")           # the book itself prints a colon
                s = f"- **{b['text']}{'' if printed else ':'}** {b['rest']}"
                topics.append(dict(kind="term", title=b["text"].rstrip(":"), page=p))
                colon |= not printed
                if out[-1].startswith("- **"):
                    out[-1] += "\n" + s
                else:
                    out.append(s)
            elif t == "italic":
                out.append(f"*{b['text']}*")
            elif t == "letter":
                out.append(f"({b['number']}) {b['text']}")
            elif t == "text":
                out.append(safe(b["text"]))
            elif t == "sum":
                out.append("```\n" + b["text"] + "\n```")
            elif t == "table-title":
                m = NUMBERED.match(b["text"])
                head = f"{m['label'].strip()} {m['number']}" if m and m["rest"] else ""
                out.append(f"**{head}:** {m['rest']}" if head else f"**{b['text']}**")
                topics.append(dict(kind="table", title=f"{head}: {m['rest']}" if head else b["text"], page=p))
            elif t == "table":
                rows = [[cell(c) for c in r] for r in b["rows"]]
                out.append("\n".join(["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * len(rows[0])] + ["| " + " | ".join(r) + " |" for r in rows[1:]]))
            elif t == "figure":
                f = files[(p, k)]
                k += 1
                name = f"{b['label'] or w['figure']} {b['number']}" if b["number"] else f"{w['picture']}, {page_name(p, w)}"
                if b["number"]:
                    out.append(f"**{name}:** {b['caption']}" if b["caption"] else f"**{name}**")
                alt = f"{name}: {b['caption']}" if b["caption"] else name
                out.append(f"![{alt.replace('[', '(').replace(']', ')')}](figures/{f})")
                if b["words"]:
                    out.append(f"*{w['printed']}:* " + "; ".join(b["words"]))
                out.append(f"> {w['desc']} {b['description']}")
                figs.append(dict(label=b["label"], number=b["number"], caption=b["caption"], page=p, file=f, printed_words=b["words"], description=b["description"]))
            elif t == "note":
                notes.append(dict(page=p, note=(f"“{b['quote'].strip('“”')}”: " if b["quote"] else "") + b["text"]))
    what = w["front_what"] if front else w["what"].format(a=part["a"], b=part["b"])
    about = w["about"].format(what=what, title=i["title"], copy=i["copyright"]) + (w["voc"] if colon and not front else "")
    top = [f"# {i['title']}: {part['title'].lower()}" if front else f"# {title or part['title']}", "> " + about]
    if notes:
        out += ["## " + w["front_notes" if front else "notes"], w["note_head"], "\n".join(f"- {page_name(n['page'], w)}: {n['note']}" for n in notes)]
    front_matter = "---\n" + "\n".join(f"{a}: {quoted(v) if isinstance(v, str) else 'null' if v is None else v}" for a, v in meta) + "\n---"
    return dict(id=pid, text="\n\n".join([front_matter] + top + out) + "\n", topics=topics, figures=figs, notes=notes, citation=cite)


def names(book):
    """Names of level and type in the language of the book"""
    from .base import ROOT, read_json
    i, tax = book.identity, read_json(ROOT / "taxonomy.json")
    k = "sw" if book.language == "sw" else "en"
    for a, b in (("subjects", "subject_names"), ("resource_types", "type_names"), ("levels", "level_names")):
        if i.get(b):
            key = {"subjects": i["subject"], "resource_types": i["type"], "levels": i["level"].split("-")[0] if i["level"] != "pre-primary" else i["level"]}[a]
            tax[a].setdefault(key, i[b])
    m = re.match(r"([a-z]+)-(\d+)(?:-(\d+))?$", i["level"])
    if m and i["level"] not in tax["levels"]:
        num = lambda x: tax["numbers"][k][int(x)] if int(x) < len(tax["numbers"][k]) else str(int(x))
        level = f"{tax['levels'][m[1]][k]} {num(m[2])}" + (f" {'to' if k == 'en' else 'hadi'} {num(m[3])}" if m[3] else "")
    else:
        level = tax["levels"][i["level"]][k]
    title = " ".join(x if x in ("cha", "ya", "wa", "la", "na", "of", "and") else x[:1].upper() + x[1:] for x in tax["resource_types"][i["type"]][k].split())
    return dict(level=i.get("level_name") or level, type=i.get("type_name") or title, tax=tax)
