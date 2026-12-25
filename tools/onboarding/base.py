"""Shared parts of the onboarding tools: the work folder, its books, and the words of each language."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from library import ROOT, TIE, discover, expected_path, read_json, sha256  # noqa: E402,F401

VERSION = "1"                       # version of the onboarding protocol, written into every book.json
WIDTH = 1080                        # width in pixels of the page pictures that are read and looked at


class Stop(Exception):
    """Something that the person or AI at work has to decide or repair. The message says what."""


# The library's own words. Books in other languages than Kiswahili get the English ones, because the page marks,
# prompts and checks of the website know these two forms.
WORDS = {
    "en": dict(page="Page", pdf="PDF page", source="source PDF page", chapter="Chapter", blank="This page is blank in the book.", printed="Words printed in the figure",
               desc="**[Added by the library, not TIE text]** Picture description:", notes="Library notes on this chapter (not TIE text)", front_notes="Library notes (not TIE text)", cover="Cover", back="Back cover", front="Front pages", picture="Picture", figure="Figure",
               about="**About this file (added by the library, not TIE text).** This file holds the text of {what} of *{title}* ({copy}), copied page by page. The mark `[Page N]` shows the page number printed in the book. Words in [square brackets] and paragraphs marked “Added by the library” are not TIE text. In tables, a printed cell that covers several rows or columns is repeated in each of them.",
               voc=" In word lists, the library added the colon after each word.", what="printed pages {a}–{b}", front_what="the cover and front pages",
               note_head="These points were seen while checking the text. The words above are kept exactly as printed.", version="version", cite="{label}: {title}, pp. {a}–{b}.", first="First public version.",
               limits=["Picture descriptions were written with AI help by looking at each figure. They are not TIE text and are marked in the files.", "Small words inside pictures are listed only where they matter for understanding the figure."],
               recovered="Printed pages {pages} were missing in the supplied file. They were taken from: {origin}.", reading="The page pictures in the PDFs are smaller copies of the originals, made for reading on a screen.",
               skipped="The printed numbers {pages} are not used in the book itself. No content is missing there.", front_title="Front pages"),
    "sw": dict(page="Ukurasa", pdf="ukurasa wa PDF", source="ukurasa wa PDF chanzo", chapter="Sura ya", blank="Ukurasa huu ni mtupu kwenye kitabu.", printed="Maneno yaliyochapishwa kwenye kielelezo",
               desc="**[Imeongezwa na maktaba, si maandishi ya TET]** Maelezo ya picha:", notes="Maelezo ya maktaba kuhusu sura hii (si maandishi ya TET)", front_notes="Maelezo ya maktaba (si maandishi ya TET)", cover="Jalada", back="Jalada la nyuma", front="Kurasa za mwanzo", picture="Picha", figure="Kielelezo namba",
               about="**Kuhusu faili hii (imeongezwa na maktaba, si maandishi ya TET).** Faili hii ina maandishi ya {what} za *{title}* ({copy}), yaliyonakiliwa ukurasa kwa ukurasa. Alama `[Ukurasa N]` inaonesha namba ya ukurasa iliyochapishwa kwenye kitabu. Maneno yaliyo ndani ya [mabano ya mraba] na aya zenye alama “Imeongezwa na maktaba” si maandishi ya TET. Katika majedwali, kisanduku kimoja kinachochukua safu au safuwima kadhaa kimerudiwa katika kila moja.",
               voc=" Katika orodha za msamiati, nukta mbili baada ya kila neno imeongezwa na maktaba.", what="kurasa {a}–{b}", front_what="kurasa za mwanzo na jalada",
               note_head="Mambo haya yalionekana wakati wa kukagua maandishi. Maneno yaliyo juu yameachwa kama yalivyochapishwa.", version="toleo", cite="{label}: {title}, uk. {a}–{b}.", first="Toleo la kwanza la umma.",
               limits=["Maelezo ya picha yameandikwa kwa msaada wa AI kwa kuangalia kila kielelezo. Si maandishi ya TET na yamewekewa alama kwenye faili.", "Maneno madogo yaliyo ndani ya picha yameorodheshwa pale tu yanapohitajika ili kuelewa kielelezo."],
               recovered="Kurasa {pages} hazikuwepo kwenye faili lililotolewa. Zilichukuliwa kutoka: {origin}.", reading="Picha za kurasa kwenye PDF ni nakala ndogo za picha za awali, kwa ajili ya kusoma kwenye skrini.",
               skipped="Namba {pages} hazikutumika kwenye kitabu chenyewe. Hakuna maudhui yanayokosekana hapo.", front_title="Kurasa za mwanzo"),
}
ORDINAL = {"en": ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen", "Twenty"],
           "sw": ["", "Kwanza", "Pili", "Tatu", "Nne", "Tano", "Sita", "Saba", "Nane", "Tisa", "Kumi", "Kumi na Moja", "Kumi na Mbili", "Kumi na Tatu", "Kumi na Nne", "Kumi na Tano", "Kumi na Sita", "Kumi na Saba", "Kumi na Nane", "Kumi na Tisa", "Ishirini"]}
OCR_LANGUAGE = {"en": "eng", "sw": "swa", "fr": "fra", "ar": "ara", "zh": "chi_sim"}
ROMAN = ["", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii", "xviii", "xix", "xx", "xxi", "xxii", "xxiii", "xxiv", "xxv"]


def words_of(language, publisher="TIE"):
    """The library's words in the language of the book. For other publishers than TIE they do not speak of TIE."""
    w = WORDS["sw" if language == "sw" else "en"]
    if TIE.search(publisher or ""):
        return w
    other = lambda s: s.replace("not TIE text", "not the publisher’s text").replace("ya TET", "ya mchapishaji") if isinstance(s, str) else [other(x) for x in s]
    return {k: other(v) for k, v in w.items()}


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def chapter_label(language, n):
    k = "sw" if language == "sw" else "en"
    return f"{words_of(language)['chapter']} {ORDINAL[k][n] if n < len(ORDINAL[k]) else n}"


def git(root, *a, binary=False):
    r = subprocess.run(["git", "-C", str(root), *a], capture_output=True)
    if r.returncode:
        raise Stop(f"git {' '.join(a)} did not work: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return r.stdout if binary else r.stdout.decode("utf-8", "replace").strip()


class Book:
    """One book in the work folder."""

    def __init__(self, job, key):
        self.job, self.key, self.dir = job, str(key), job.dir / "books" / str(key)

    def path(self, *p):
        return self.dir.joinpath(*p)

    def load(self, name, default=None):
        p = self.path(name)
        return read_json(p) if p.is_file() else default

    def save(self, name, value):
        write_json(self.path(name), value)

    @property
    def sources(self):
        """[{file, name, sha256, bytes, pages, origin?, url?}] in the order in which they are used"""
        return self.load("sources.json", [])

    @property
    def identity(self):
        d = self.load("identity.json")
        if d is None:
            raise Stop(f"Book {self.key} has no identity.json. Run: onboard.py start")
        return d

    @property
    def language(self):
        return self.identity["language"]

    @property
    def words(self):
        return words_of(self.language, self.identity["publisher"])

    @property
    def pages(self):
        """Every page of the finished book, in order."""
        d = self.load("pages.json")
        if d is None:
            raise Stop(f"Run first: onboard.py pages --book {self.key}")
        return [p for p in d["pages"] if p["use"]]

    def need(self, step, command):
        if not self.load("steps.json", {}).get(step):
            raise Stop(f"Book {self.key} is not ready for this. Finish first: onboard.py {command} --book {self.key}")

    def did(self, step, value=True):
        d = self.load("steps.json", {})
        d[step] = value
        self.save("steps.json", d)

    def undo(self, *steps):
        d = self.load("steps.json", {})
        for s in steps:
            d.pop(s, None)
        self.save("steps.json", d)

    def picture(self, page):
        """The picture of one page, WIDTH pixels wide. After “resume” it is made again when it is needed."""
        f = self.path("look", "pages", f"{page['file']}-{page['page']:03d}.jpg")
        if not f.is_file():
            from .scan import render
            f.parent.mkdir(parents=True, exist_ok=True)
            render(self, page["file"], page["page"]).save(f, quality=90)
        return f

    @property
    def id(self):
        i = self.identity
        name = f"-{i['name']}" if i.get("name") else ""
        n = int(i.get("edition_number") or 1)
        return f"{i['subject']}-{i['level']}-{i['medium']}-{i['type']}{name}-{i['year'] or 'nd'}{f'-e{n}' if n > 1 else ''}"

    def parts(self):
        """Front pages first, then every chapter or section, with the pages of each."""
        i, w = self.identity, self.words
        pages, out, taken = self.pages, [], set()
        at = {p["printed"]: n for n, p in enumerate(pages)}
        for n, c in enumerate(i["parts"], 1):
            for k in ("from", "to"):
                if str(c[k]) not in at:
                    raise Stop(f"identity.json: part {n} names printed page {c[k]}, which is not in the page list")
            a, b = at[str(c["from"])], at[str(c["to"])]
            if b < a or taken & set(range(a, b + 1)):
                raise Stop(f"identity.json: the pages of part {n} ({c['from']} to {c['to']}) run backwards or overlap another part")
            taken |= set(range(a, b + 1))
            kind = c.get("kind", "chapter")
            label = c["label"] if "label" in c else chapter_label(self.language, n) if kind == "chapter" else None
            out.append(dict(kind=kind, number=n, label=label, title=c["title"], a=str(c["from"]), b=str(c["to"]), pages=pages[a:b + 1], suffix=f"{'ch' if kind == 'chapter' else 'sec'}-{n:02d}"))
        rest = [p for n, p in enumerate(pages) if n not in taken]
        loose = [p["printed"] for p in rest if p["printed"].isdigit()]
        if loose:
            raise Stop(f"identity.json: printed pages {', '.join(loose[:12])} belong to no part. Add them to a chapter, or add a part with the kind “section” (for example a glossary).")
        front = [dict(kind="front", number=None, label=None, title=w["front_title"], pages=rest, suffix="front")] if rest else []
        return front + out

    def part_of(self, printed):
        return next(p for p in self.parts() if any(x["printed"] == printed for x in p["pages"]))


class Job:
    """The work folder. It stays outside the repository, because it holds originals, drafts and evidence."""

    def __init__(self, work):
        self.dir = Path(work).resolve()
        if self.dir == ROOT or ROOT in self.dir.parents:
            raise Stop("The work folder must be outside the repository. The repository is public, and originals and drafts are not.")
        self.file = self.dir / "job.json"
        self.data = read_json(self.file) if self.file.is_file() else None

    def need(self):
        if self.data is None:
            raise Stop(f"{self.dir} is not a work folder yet. Run: onboard.py start --work {self.dir} --zip FILE.zip")
        return self

    def save(self):
        write_json(self.file, self.data)

    def books(self):
        d = self.dir / "books"
        return [Book(self, p.name) for p in sorted(d.iterdir(), key=lambda p: (len(p.name), p.name)) if p.is_dir()] if d.is_dir() else []

    def book(self, key):
        b = Book(self, key)
        if not b.dir.is_dir():
            raise Stop(f"There is no book {key}. The books are: {', '.join(x.key for x in self.books()) or 'none'}")
        return b

    def original(self, source):
        return self.dir / "originals" / source["file"]


def number_range(text):
    """'3', '3-7', '3-5,9' -> the names of printed pages as written"""
    out = []
    for x in str(text).split(","):
        m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", x)
        out += [str(n) for n in range(int(m[1]), int(m[2]) + 1)] if m else [x.strip()]
    return out


def tool(name):
    return shutil.which(name)
