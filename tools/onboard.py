"""Turn original textbook PDFs into books of this library. The whole way is described in docs/ONBOARDING-PROTOCOL.md.

  python tools/onboard.py setup --install                     get what this computer needs
  python tools/onboard.py start --work ../work --zip NEW.zip  unpack, find copies, propose what every PDF is
  python tools/onboard.py status --work ../work               what is done, and the next step of every book

Every other step is for one book: --work FOLDER --book NUMBER
  pages, accept-pages    page pictures, printed numbers, missing and doubled pages
  read                   two readings of every page, compared; writes a first text.txt
  show, done             a page beside its text, for comparing them; “done” remembers that it was compared
  figures, accept-figures  cut out the figures and look at them
  check                  compare the finished text with both readings, and look for gaps
  sample, compare        accuracy check with random pages typed again by somebody else
  make                   write the book into content/ of this library folder
Then, for all finished books together:
  package                test everything and make the update package, the private evidence and the report
  save, resume           go on in another conversation
  add-source, join, new-shelf   for special cases, see the protocol
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from onboarding.base import Job, Stop, number_range, write_json  # noqa: E402

STEPS = [("pages", "pages, then correct pages.json and identity.json, then accept-pages"), ("read", "read"), ("proof", "show and done, page by page, while you correct text.txt and describe the figures"), ("figures", "figures, then accept-figures"), ("check", "check"), ("audit", "sample, then compare"), ("make", "make")]


def next_step(book):
    steps = dict(book.load("steps.json", {}))
    if steps.get("read"):
        proof = book.load("proof.json", {})
        steps["proof"] = len(proof) >= len(book.pages)
        if steps["proof"]:
            steps["check"] = bool(book.load("check.json", {}).get("clean"))
    n = next((s for s in STEPS if not steps.get(s[0])), None)
    if n and n[0] == "audit" and book.path("audit", "key.json").is_file() and not book.path("audit", "result.json").is_file():
        return "audit", f"compare, as soon as the typed pages are in {book.path('audit', 'typed')} (a sample is waiting)"
    return n


def status(job):
    for b in job.books():
        s, i = b.sources, b.load("identity.json", {})
        n = next_step(b)
        print(f"Book {b.key}: {i.get('title') or s[0]['name']}")
        print(f"  files: {', '.join(x['name'] for x in s)} ({sum(x['pages'] for x in s)} PDF pages)")
        if b.load("steps.json", {}).get("read"):
            print(f"  compared with the pictures: {len(b.load('proof.json', {}))} of {len(b.pages)} pages")
        print(f"  next: {n[1] if n else 'package (this book is finished)'}")
    for k in ("already_here", "unused"):
        for x in job.data[k]:
            print(f"Not used: {x}")


def show(book, printed, grid=False):
    """Pages side by side as one picture, and their text"""
    from PIL import Image, ImageDraw
    from onboarding import scan, text
    pages, at = text.load(book), {p["printed"]: p for p in book.pages}
    bad = [p for p in printed if p not in at]
    if bad:
        raise Stop(f"Not in the page list: {', '.join(bad)}")
    ims = [Image.open(book.picture(at[p])).convert("RGB") for p in printed]
    if grid:
        for im in ims:
            d = ImageDraw.Draw(im)
            for k in range(0, 100, 5):
                x, y = im.width * k // 100, im.height * k // 100
                d.line((x, 0, x, im.height), fill=(0, 130, 255) if k % 10 else (255, 0, 0), width=1 if k % 10 else 2)
                d.line((0, y, im.width, y), fill=(0, 130, 255) if k % 10 else (255, 0, 0), width=1 if k % 10 else 2)
                if not k % 10:
                    d.text((x + 3, 2), str(k), fill=(255, 0, 0), font=scan.font(20))
                    d.text((2, y + 2), str(k), fill=(255, 0, 0), font=scan.font(20))
    S = Image.new("RGB", (sum(i.width for i in ims) + 12 * (len(ims) - 1), max(i.height for i in ims)), (90, 90, 90))
    x = 0
    for im in ims:
        S.paste(im, (x, 0))
        x += im.width + 12
    f = book.path("look", "compare", f"{printed[0]}{'-' + printed[-1] if len(printed) > 1 else ''}{'-grid' if grid else ''}.jpg".replace(" ", "-"))
    f.parent.mkdir(parents=True, exist_ok=True)
    S.save(f, quality=88)
    print(f"Picture: {f}\n")
    doubts, now = {}, None
    for l in book.path("doubts.txt").read_text(encoding="utf-8").splitlines() if book.path("doubts.txt").is_file() else []:
        if l.startswith("=== "):
            now = l[4:]
        elif l:
            doubts.setdefault(now, []).append(l)
    for p in printed:
        print(f"=== {p}\n" + "\n".join(pages.get(p, ["(no text)"])))
        if doubts.get(p):
            print("The programs did not agree here:\n  " + "\n  ".join(doubts[p][:25]))
        print()


def done(book, printed):
    import datetime
    from onboarding import records, text
    pages, proof = text.load(book), book.load("proof.json", {})
    for p in printed:
        if p not in pages or p not in {x["printed"] for x in book.pages}:
            raise Stop(f"Page {p} has no text or is not in the page list")
        text.parse(pages[p], p)
        proof[p] = {"date": datetime.date.today().isoformat(), "text": records.fingerprint(pages[p])}
    book.save("proof.json", proof)
    left = [p["printed"] for p in book.pages if p["printed"] not in proof]
    print(f"{len(proof)} of {len(book.pages)} pages compared." + (f" Next: {', '.join(left[:6])}" if left else " All pages are done. Next: check"))


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest="do", required=True)

    def add(command, book=False, **more):
        q = s.add_parser(command)
        q.add_argument("--work", required=command not in ("new-shelf", "setup"), default="../work")
        if book:
            q.add_argument("--book", required=True)
        for k, v in more.items():
            q.add_argument("--" + k.replace("_", "-"), **v)
        return q
    add("setup", install=dict(action="store_true"), languages=dict(default="en,sw"))
    add("start", zip=dict(action="append", required=True))
    add("status")
    for n in ("pages", "read", "accept-figures", "figures", "check", "make"):
        add(n, True)
    add("accept-pages", True, checked=dict(default="", help="PDF pages whose number you have looked at, for example 8,13,18"))
    add("compare", True, typed_by=dict(default="ai", choices=("ai", "person")))
    add("show", True, pages=dict(required=True), grid=dict(action="store_true"))
    add("done", True, pages=dict(required=True))
    add("sample", True, seed={}, size=dict(default=0, type=int, help="more random pages than usual"))
    add("add-source", True, pdf=dict(required=True), origin=dict(default=""), url={})
    add("join", True, **{"with": dict(required=True)})
    add("package", name=dict(required=True), summary=dict(required=True), out=dict(required=True))
    add("save", out=dict(required=True), also=dict(action="append", default=[]), delivered=dict(action="append", default=[]))
    add("resume", progress=dict(required=True), zip=dict(action="append", required=True), partial=dict(action="store_true"))
    add("new-shelf", name=dict(required=True), out=dict(required=True))
    o = a.parse_args(argv)
    try:
        return go(o)
    except Stop as e:
        print(f"Not yet: {e}", file=sys.stderr)
        return 1


def go(o):
    from onboarding import intake
    if o.do == "setup":
        rows = intake.setup(o.work, o.languages.split(","), o.install)
        for what, state in rows:
            print(f"{what}: {state}")
        return 0 if all(x == "ready" for _, x in rows) else 1
    if o.do == "new-shelf":
        from onboarding import delivery
        print(f"Ready: {delivery.new_shelf(o.out, o.name)}. Follow “When the website is almost full” in docs/ONBOARDING-PROTOCOL.md.")
        return 0
    job = Job(o.work)
    if o.do == "start":
        intake.start(job, o.zip)
        status(job)
        return 0
    if o.do == "resume":
        from onboarding import delivery
        delivery.resume(job, o.progress, o.zip, o.partial)
        status(job)
        return 0
    job.need()
    if o.do == "status":
        status(job)
        return 0
    if o.do == "save":
        from onboarding import delivery
        r = delivery.save(job, o.out, [Job(x).need() for x in o.also], o.delivered)
        print(f"Saved: {r['file']} ({r['size'] / 1048576:.1f} MB). Unfinished books: {len(r['unfinished'])}. Left out as published: {len(r['published'])}, as delivered: {len(r['awaiting'])}.")
        if r["finished_included"]:
            print(f"Finished but neither published nor delivered, so kept: {', '.join(r['finished_included'])}")
        if r["size"] > 10 * 1048576:
            print("Over 10 MB. Report this to the owner with the reason.")
        return 0
    if o.do == "package":
        from onboarding import delivery
        r = delivery.package(job, o.name, o.summary, o.out)
        print("\n".join("- " + x for x in r["lines"]))
        print(f"Update package: {r['update']}\nPrivate evidence: {r['evidence']}\nReport: {r['report']}")
        return 0
    from onboarding import scan
    book = job.book(o.book)
    if o.do == "pages":
        pages, problems, sheets = scan.pages_step(book)
        print(f"{sum(p['use'] for p in pages)} pages are used, {sum(not p['use'] for p in pages)} left out.")
        print("Look at:\n  " + "\n  ".join(problems) if problems else "No gaps, copies or damaged pages were found.")
        print("Compare the numbers on these sheets with the ones written above them:\n  " + "\n  ".join(sheets))
    elif o.do == "accept-pages":
        for p in scan.accept_pages(book, set(number_range(o.checked))):
            print(f"{p['suffix']}: {(p['label'] + ': ') if p['label'] else ''}{p['title']}, {len(p['pages'])} pages")
        print(f"{intake.relation(book)[1]}\nNext: read")
    elif o.do == "read":
        from onboarding import reading
        n, doubts, skip = reading.read_step(book)
        print(f"{n} pages read. The programs disagree in {doubts} lines (doubts.txt).\nLeft out as watermark or running title: {', '.join(skip) or 'nothing'}\nNext: show and done, page by page. The text is right only after it was compared with the picture.")
    elif o.do == "show":
        show(book, number_range(o.pages), o.grid)
    elif o.do == "done":
        done(book, number_range(o.pages))
    elif o.do == "figures":
        from onboarding import figures
        out, open_, sheets = figures.step(book)
        print("Look at every sheet. Is every figure whole, and without text that does not belong to it?\n  " + "\n  ".join(sheets))
        if open_:
            print("No place was found for these. Write one into boxes.json (percent of the page: left, top, right, bottom; “show --grid” helps):\n  " + "\n  ".join(open_))
        print("When all are right: accept-figures" if not open_ else "Then run figures again.")
        return 1 if open_ else 0
    elif o.do == "accept-figures":
        from onboarding import figures
        print(f"{figures.accept(book)} figures accepted.")
    elif o.do == "check":
        from onboarding import text
        stop, look, count = text.check(book)
        book.save("check.json", dict(count, clean=not stop, to_repair=stop, to_look_at=look))
        if count:
            print(f"{count['words']} words; {100 * count['alike'] / max(1, count['words']):.1f}% read alike by two programs; {count['alone']} read by no program; {count['lost']} read by both but not in the text")
        print("To repair (or to write into accepted.txt as “page | word | what the page shows”):\n  " + "\n  ".join(stop) if stop else "Nothing to repair.")
        if look:
            print("To look at:\n  " + "\n  ".join(look[:150]) + (f"\n  … and {len(look) - 150} more in check.json" if len(look) > 150 else ""))
        return 1 if stop else 0
    elif o.do == "sample":
        from onboarding import audit
        d, n, ids = audit.sample(book, o.seed, o.size)
        print(f"{n} random pages and {ids} front pages are in {d}\nGive only this folder to somebody who has not seen the text (another agent or a new conversation). HOW-TO-TYPE.txt says what to do. Then: compare")
    elif o.do == "compare":
        from onboarding import audit
        r, open_ = audit.compare(book, o.typed_by)
        if open_:
            print(f"{len(open_)} differences wait for a decision in {book.path('audit', 'differences.txt')}: {', '.join(open_[:12])}")
            return 1
        print(f"{r['word_differences']} wrong words in {r['words']}, {r['numbers_units_negatives_differences']} wrong numbers, units or negatives: {'passed' if r['passed'] else 'NOT passed. Compare all pages with their pictures once more, then draw a new sample.'}")
        return 0 if r["passed"] else 1
    elif o.do == "make":
        from onboarding import records
        target, notes = records.make(book)
        print(f"Written: {target}\n  " + "\n  ".join(notes))
    elif o.do == "add-source":
        f, n = scan.add_source(book, o.pdf, o.origin, o.url)
        print(f"Added as {f} with {n} pages. Run pages again; the new pages go into pages.json by hand, in the right place, with their printed number." if o.origin else f"Added as {f} with {n} pages. Run pages again.")
        d = book.load("pages.json")
        if d and not o.origin and d.get("untouched"):
            book.path("pages.json").unlink()
    elif o.do == "join":
        other = job.book(getattr(o, "with"))
        s = book.sources + other.sources
        write_json(book.path("sources.json"), s)
        book.path("pages.json").unlink(missing_ok=True)
        import shutil
        shutil.rmtree(other.dir)
        print(f"Book {book.key} now has {len(s)} files: {', '.join(x['name'] for x in s)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
