"""Write a finished book into the library folder: Markdown, PDFs, figures, book.json, names and registers."""
import collections
import datetime
import io
import json
import shutil
import zipfile

from . import pdfs, scan, text
from .base import ROOT, VERSION, Stop, discover, expected_path, read_json, sha256

STAMP = (2020, 1, 1, 0, 0, 0)       # the same for every file, so that the same figures always give the same ZIP


def cover_of(book):
    from PIL import Image
    n = int(book.identity.get("cover_page") or 1)
    p = next((x for x in book.pages if x["printed"] == "cover"), None) or dict(file=book.sources[0]["file"], page=n)
    im = scan.render(book, p["file"], p["page"], 1040)
    im.thumbnail((520, 760), Image.LANCZOS)
    f = io.BytesIO()
    im.save(f, "JPEG", quality=86, optimize=True, progressive=True)
    return f.getvalue(), im.size


def ready(book):
    """Everything that has to be true before a book may enter the public folder"""
    from .intake import check_identity, relation
    out = [f"the identity is not finished: {x}" for x in check_identity(book)]
    steps = book.load("steps.json", {})
    for s, what in (("pages", "the page list was not accepted"), ("read", "the pages were not read"), ("figures", "the figures were not accepted"), ("audit", "the accuracy check has not passed")):
        if not steps.get(s):
            out.append(what)
    if not out:
        kind, words, _ = relation(book)
        if kind == "stop":
            out.append(words)
        stop, _, _ = text.check(book)
        out += stop
        after = changed_after_audit(book)
        if after:
            out.append(f"the text of {', '.join(after)} was changed after it was compared with the picture. Compare these pages with their pictures again: onboard.py done --book {book.key} --pages {','.join(after)}")
    return out


def fingerprint(lines):
    """Of the words of the book. Descriptions and library notes may be written or improved later."""
    return sha256("\n".join(l for l in lines if l.strip() and not l.startswith(("? ", "! "))).encode())[:16]


def changed_after_audit(book):
    pages, proof = text.load(book), book.load("proof.json", {})
    return [p for p, v in proof.items() if p in pages and v.get("text") != fingerprint(pages[p])]


def make(book, say=print, date=None):
    """-> (folder in the library, notes)"""
    from .intake import relation
    problems = ready(book)
    if problems:
        raise Stop(f"Book {book.key} may not enter the library yet:\n- " + "\n- ".join(problems))
    date = date or datetime.date.today().isoformat()
    i, L, bid = book.identity, book.words, book.id
    kind, about, other = relation(book)
    pages, parts, out = text.load(book), book.parts(), book.path("build")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    record = [dict(text.markdown(book, p, pages, date), date=date) for p in parts]
    kinds = collections.Counter()
    for p, r in zip(parts, record):
        kinds += pdfs.build(book, p, r, pages, out / f"{r['id']}.pdf")
    size, small = sum(f.stat().st_size for f in out.glob("*.pdf")), None
    if size > pdfs.BUDGET:
        small = pdfs.smaller(book)
        say(f"  the PDFs have {size / 1048576:.0f} MB, so reading copies are made ({small[0]} pixels wide)")
        for p, r in zip(parts, record):
            pdfs.build(book, p, r, pages, out / f"{r['id']}.pdf", small)
    bad = [x for p, r in zip(parts, record) for x in pdfs.verify(book, p, out / f"{r['id']}.pdf", pages)]
    if bad:
        raise Stop("The PDFs are not right:\n- " + "\n- ".join(bad))
    pack = io.BytesIO()
    cover, csize = cover_of(book)
    parts_json, nfig = [], 0
    with zipfile.ZipFile(pack, "w", zipfile.ZIP_STORED) as z:
        def put(name, raw):
            info = zipfile.ZipInfo(name, STAMP)
            info.external_attr = 0o644 << 16
            z.writestr(info, raw)
        cname = f"{bid}-cover.jpg"
        put(cname, cover)
        from PIL import Image
        for p, r in zip(parts, record):
            md = r["text"].encode()
            (out / f"{r['id']}.md").write_bytes(md)
            pdf = (out / f"{r['id']}.pdf").read_bytes()
            figs = []
            for f in r["figures"]:
                raw = book.path("figures", f["file"]).read_bytes()
                put(f["file"], raw)
                nfig += 1
                with Image.open(io.BytesIO(raw)) as im:
                    figs.append(dict({k: v for k, v in f.items() if k != "label" or v}, bytes=len(raw), sha256=sha256(raw), width=im.width, height=im.height))
            sources = {s["file"]: s for s in book.sources}
            main = [s["file"] for s in book.sources if not s.get("origin")]
            listing = []
            for n, x in enumerate(p["pages"], 1):
                s = sources[x["file"]]
                listing.append(dict(printed=x["printed"], pdf=n, **({"recovered": f"{s['origin']}, page {x['page']}"} if s.get("origin") else {"source": x["page"], **({"file": main.index(x["file"]) + 1} if len(main) > 1 else {})})))
            parts_json.append(dict(id=r["id"], kind=p["kind"], number=p["number"], label=p["label"], title=p["title"], status="verified", printed_pages=[p["pages"][0]["printed"], p["pages"][-1]["printed"]], pages=listing,
                                   words=sum(len(text.norm(t)) for x in p["pages"] for _, t in text.printed_text(text.parse(pages[x["printed"]], x["printed"], p["kind"] == "front"))), citation=r["citation"],
                                   files=dict(markdown=dict(name=f"{r['id']}.md", bytes=len(md), sha256=sha256(md)), pdf=dict(name=f"{r['id']}.pdf", bytes=len(pdf), sha256=sha256(pdf))),
                                   topics=r["topics"], figures=figs, notes=r["notes"]))
    raw = pack.getvalue()
    pname = f"{bid}-figures.zip"
    (out / pname).write_bytes(raw)

    tax_names = text.names(book)
    extra = [s for s in book.sources if s.get("origin")]
    recovered = {s["file"]: [x["printed"] for x in book.pages if x["file"] == s["file"]] for s in extra}
    limits = list(L["limits"]) + list(i.get("limitations") or [])
    limits += [L["recovered"].format(pages=", ".join(recovered[s["file"]]), origin=s["origin"]) for s in extra if recovered[s["file"]]]
    limits += [L["reading"]] if small else []
    unused = i.get("numbers_not_used") or []
    limits += [L["skipped"].format(pages=", ".join(x["printed"] for x in unused))] if unused else []
    audit, check = book.load("audit/result.json"), book.load("check.json", {})
    target = ROOT / "content" / expected_path(bid)
    history = [dict(version=i["version"], date=date, summary=i.get("change") or L["first"])]
    if target.exists():
        old = read_json(target / "book.json")
        history += old["history"]
    data = dict(schema="ai-textbook-library/book/1", id=bid, status="superseded" if kind == "older" else "verified", version=i["version"], processed=date,
                identity=dict(title=i["title"], subject=i["subject"], subject_name=i["subject_name"], medium=i["medium"], language=i["language"], level=i["level"], level_name=tax_names["level"], resource_type=i["type"], resource_type_name=tax_names["type"],
                              publisher=i["publisher"], year=i["year"], publication=i["publication"], edition=i["edition"], isbn=i["isbn"], syllabus=i.get("syllabus"), approval=i.get("approval")),
                rights=dict(notice=i["copyright"], holder=i["publisher"], public_hosting=True, ai_readable=True, **({"permission": i["permission"]} if i.get("permission") else {})), citation=text.citation(book),
                source=dict(files=[dict(name=s["name"].split("/")[-1], sha256=s["sha256"], bytes=s["bytes"], pages=s["pages"]) for s in book.sources if not s.get("origin")],
                            recovered=[dict(pages=recovered[s["file"]], origin=s["origin"], **({"url": s["url"]} if s.get("url") else {})) for s in extra]),
                page_count=len(book.pages), complete=True,
                figures_pack=dict(name=pname, files=nfig + 1, cover=dict(file=cname, bytes=len(cover), sha256=sha256(cover), width=csize[0], height=csize[1]), bytes=len(raw), sha256=sha256(raw)),
                parts=parts_json,
                quality=dict(pages_checked=len(book.pages), figures_checked=nfig, open_issues=0, protocol=VERSION, limitations=limits, **({"numbers_not_used": unused} if unused else {}),
                             machine_agreement=dict(words=check["words"], read_alike_by_two_programs=check["alike"], note="Agreement between reading programs. It is not a measure of accuracy.") if check.get("words") else None,
                             accuracy_check={**{k: v for k, v in audit.items() if k not in ("seed", "settled")}, "method": f"{'A person' if audit.get('reviewer') == 'person' else 'A separate AI reviewer'} typed the pages from the page pictures without seeing the library text. The two texts were then compared word by word, and every difference was settled on the page picture.",
                                             "pass_mark": "99.5% of words and all numbers, units and negatives"}),
                supersedes=other if kind == "newer" else None, superseded_by=other if kind == "older" else None, history=history)
    (out / "book.json").write_bytes(json.dumps(data, ensure_ascii=False, indent=1).encode() + b"\n")
    notes = [about, f"{len(book.pages)} pages, {len(parts)} parts, {nfig} figures, {sum(f.stat().st_size for f in out.iterdir()) / 1048576:.1f} MB"]
    if kinds["page"]:
        notes.append(f"{kinds['page']} pages are not single pictures. They were copied into the PDFs as they are.")

    # only now is anything written into the library
    if target.exists():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(out, target)
    register(book, date)
    names_in_taxonomy(book)
    if kind == "newer":
        notes.append(supersede(other, bid, date))
    book.did("make", i["version"])
    return target, notes


def register(book, date):
    f = ROOT / "ledger" / "identifiers.json"
    d, i = read_json(f), book.identity
    d["identifiers"].setdefault(book.id, {"isbn": i["isbn"], "year": i["year"], "edition": i["edition"], "added": date})
    rows = ",\n".join(f"    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(d["identifiers"].items()))
    head = f'  "note": {json.dumps(d["note"], ensure_ascii=False)},\n' if d.get("note") else ""
    f.write_text("{\n" + head + '  "identifiers": {\n' + rows + "\n  }\n}\n", encoding="utf-8")


def names_in_taxonomy(book):
    """A subject, type or level that is used for the first time gets its names in both languages."""
    f = ROOT / "taxonomy.json"
    old, i = read_json(f), book.identity
    new = json.loads(json.dumps(old))
    for table, field, key in (("subjects", "subject_names", i["subject"]), ("resource_types", "type_names", i["type"]), ("levels", "level_names", i["level"] if i["level"] == "pre-primary" else i["level"].split("-")[0])):
        if i.get(field) and key not in new[table]:
            new[table][key] = i[field]
    if new == old:
        return
    blocks = []
    for k, v in new.items():
        if isinstance(v, list):                                 # common_subjects and legacy_ids are plain lists
            blocks.append(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}")
            continue
        blocks.append(f"  {json.dumps(k)}: {{\n" + ",\n".join(f"    {json.dumps(a)}: {json.dumps(b, ensure_ascii=False)}" for a, b in v.items()) + "\n  }")
    f.write_text("{\n" + ",\n".join(blocks) + "\n}\n", encoding="utf-8")


def supersede(old_id, new_id, date):
    """The older edition stays at its address. Only its record says that a newer one exists, so it gets a new version."""
    from withdrawals import set_version, write_book
    b = next(b for b in discover(ROOT) if b.id == old_id)
    if b.data.get("superseded_by") == new_id:
        return f"{old_id} is already marked as superseded"
    a, m, c = (int(x) for x in b.version.split("."))
    d = set_version(b.folder, f"{a}.{m}.{c + 1}", f"A newer edition is in the library: {new_id}.", date)
    d.update(status="superseded", superseded_by=new_id)
    write_book(b.folder, d)
    return f"{old_id} is now marked as superseded (version {a}.{m}.{c + 1}); its text is unchanged"
