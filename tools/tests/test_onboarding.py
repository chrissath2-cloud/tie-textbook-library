"""Tests for the onboarding tools (docs/ONBOARDING-PROTOCOL.md).

The first part needs only Python. The last part, a complete rehearsal with made-up books, also needs Tesseract and the
packages that “onboard.py setup” lists. Where these are missing, for example on GitHub, it is skipped.
Everything is made in a temporary folder and removed at the end. No test text ever reaches content/.
"""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_library as base  # noqa: E402
import library  # noqa: E402
import validate  # noqa: E402
from onboarding import audit, base as ob, intake, records, scan, text  # noqa: E402

TOOLS = library.ROOT / "tools"
READY = all(importlib.util.find_spec(m) for m in intake.PACKAGES) and shutil.which("tesseract") and {"eng", "swa"} <= set(intake.ocr_data(os.environ.get("ONBOARDING_DATA")) or ())
PDF = b"%PDF-1.4\n%made for a test "


def make_zip(files):
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w") as z:
        for n, raw in files:
            z.writestr(n, raw)
    f.seek(0)
    return f


class Unpacking(base.Base):
    def go(self, files):
        taken, unused = [], []
        intake.unpack(make_zip(files), self.tmp / "in", taken, unused)
        return taken, unused

    def test_pdfs_copies_and_other_files(self):
        inner = make_zip([("Maths/Standard 6.pdf", PDF + b"6")]).read()
        taken, unused = self.go([("Maths/Standard 5.pdf", PDF + b"5"), ("copy of 5.pdf", PDF + b"5"), ("more.zip", inner), ("notes.docx", b"x"), ("broken.pdf", b"nothing"), ("__MACOSX/._x.pdf", PDF)])
        self.assertEqual([t["name"] for t in taken], ["Maths/Standard 5.pdf", "Maths/Standard 6.pdf"])
        self.assertEqual(len(unused), 3)
        self.assertIn("the same file as Maths/Standard 5.pdf", unused[0])

    def test_names_cannot_lead_out_of_the_folder(self):
        self.go([("../../evil.pdf", PDF + b"1"), ("/etc/evil.pdf", PDF + b"2"), ("..\\..\\evil.pdf", PDF + b"3")])
        self.assertEqual(sorted(p.name for p in (self.tmp / "in").iterdir()), ["01.pdf", "02.pdf", "03.pdf"])
        self.assertEqual(list(self.tmp.rglob("evil.pdf")), [])

    def test_damaged_zip_is_explained(self):
        with self.assertRaisesRegex(ob.Stop, "not a complete ZIP"):
            intake.unpack(io.BytesIO(b"PK nothing"), self.tmp / "in", [], [])


class Reading(unittest.TestCase):
    def test_what_kind_of_book(self):
        self.assertEqual(intake.isbns("ISBN: 978-9987-09-954-2 and 978-9987-09-954-3, 978 9912 753 80 8"), ["978-9987-09-954-2", "978-9912-753-80-8"])
        for t, want in (("Mathematics Pupil’s Book Standard Five", "std-05"), ("Hisabati Darasa la Tano", "std-05"), ("Syllabus for Standard III to VII", "std-03-07"), ("Elimu ya Awali", "pre-primary"), ("Standard 6", "std-06"), ("nothing here", "")):
            self.assertEqual(intake.level_in(t), want, t)

    def test_page_numbers_with_gaps_and_copies(self):
        truth = [None] * 5 + list(range(1, 26)) + list(range(27, 40)) + [39] + list(range(40, 60)) + [None]
        seen = [set() if n is None or n % 4 == 0 else {n % 10} if n % 7 == 0 else {n} for n in truth]        # a quarter is not seen, some lose a digit
        self.assertEqual(scan.number_pages(seen)[5:-1], truth[5:-1])
        pages = [dict(printed=str(n), use=True, page=i + 1) for i, n in enumerate(truth) if n is not None]
        self.assertEqual(scan.missing_numbers(pages), ["Printed page 26 missing before printed page 27 (PDF page 31).", "Printed page 39 (PDF page 44) comes after 39. The pages are out of order or doubled."])
        self.assertEqual(scan.missing_numbers([p for i, p in enumerate(pages) if i != 38], {26}), [])

    def test_front_page_ii_is_not_page_1(self):
        # a short book without page 3; the front page “ii” is also read as 1
        self.assertEqual(scan.number_pages([set(), {1}, {1}, {2}, {4}, {5}], [set(), {2}, {1}, set(), set(), set()]), [None, None, 1, 2, 4, 5])
        # many front pages whose roman numbers are read as digits too
        front = [set()] + [{n} for n in range(1, 11)]
        self.assertEqual(scan.number_pages(front + [{1}, {2}, {3}], front + [set()] * 3), [None] * 11 + [1, 2, 3])

    def test_missing_front_page(self):
        pages = [dict(printed=p, use=True, page=n) for n, p in enumerate(["cover", "ii", "iii", "v", "1"], 1)]
        self.assertEqual(scan.missing_numbers(pages), ["Front page iv missing before page v."])

    def test_pages_with_few_words_are_no_copies(self):
        page = lambda ink, *w: dict(ink=ink, words=[(x, 95, 0, 0, 1, 1, "1") for x in w])
        self.assertEqual(scan.alike(page(.005, "Mathematics", "Standard", "Five"), page(.0045, "ISBN", "978")), 0)
        many = [f"word{n}" for n in range(60)]
        self.assertEqual(scan.alike(page(.02, *many), page(.03, *many)), 1)

    def test_list_numbers_are_no_page_numbers(self):
        w = lambda t, x, y, line: (t, 90, x, y, 20, 20, line)
        self.assertEqual(scan.number_candidates(dict(size=(1000, 1400), words=[w("5.", 100, 40, "1"), w("Juu", 140, 40, "1"), w("55", 500, 1350, "2"), w("7", 300, 700, "3")])), ({55}, set()))


BOOK = {"confirmed": True, "title": "Test book", "subject": "mathematics", "subject_name": "Mathematics", "level": "std-05", "medium": "em", "language": "en", "type": "pb", "name": None, "year": 2031, "edition": None, "edition_number": 1,
        "publication": "Published 2031", "isbn": "978-9900-777-01-4", "publisher": "Test Publisher", "copyright": "© Test Publisher 2031", "permission": "Nobody has to allow it, because the book is made up for this test.", "version": "1.0.0", "parts": [{"title": "Numbers", "from": "1", "to": "2"}, {"kind": "section", "title": "Glossary", "from": "3", "to": "3"}]}


class Work(base.Base):
    """A work folder with one small book"""

    def book(self, **change):
        job = ob.Job(self.tmp / "work")
        job.data = {}
        job.save()
        b = ob.Book(job, 1)
        b.save("identity.json", {**BOOK, **change})
        b.save("sources.json", [{"file": "01.pdf", "name": "x.pdf", "sha256": "0" * 64, "bytes": 1, "pages": 4}])
        b.save("pages.json", {"pages": [dict(file="01.pdf", page=n + 1, printed=p, use=True) for n, p in enumerate(["cover", "1", "2", "3"])]})
        return b


class Format(Work):
    """The page text format and the Markdown that is made from it"""

    TEXT = """=== cover
Mathematics
=== 1
# Chapter One: Numbers
## Adding
[[Activity 1]]
1. Work out 24 × 5.
- 3 is less than 2.
```
  48
+ 27
----
```
@fig Figure 1.2: Counters
~ ten; one
? Ten round counters lie in two rows of five.
%Note: | Write the sign.
=== 2
@tab Table 1: Prices
| Item | Price |
| Pen | 500 |
| Book | [blank] |
@pic
? A pupil writes on the board.
(a) Is 1⁄2 more than 1⁄4?
! “less than” | The sign is missing in the book.
=== 3
# Glossary
:Sum | The result of adding.
:Total: | The sum of all numbers.
! The word “total” has a printed colon.
"""

    def test_markdown_passes_the_validator_and_the_website_shows_it(self):
        import build
        b = self.book()
        b.path("text.txt").write_text(self.TEXT, encoding="utf-8")
        pages = text.load(b)
        r = [text.markdown(b, p, pages, "2031-01-02") for p in b.parts()]
        self.assertEqual([x["id"][-5:] for x in r], ["front", "ch-01", "ec-02"])
        md = r[1]["text"]
        for s in ("# Chapter One: Numbers\n", "### Activity 1", "1. Work out 24 × 5.", "\\- 3 is less than 2.", "```\n  48\n+ 27\n----\n```", "**Figure 1.2:** Counters", f"![Figure 1.2: Counters](figures/{b.id}-ch-01-fig-01-02.jpg)", "*Words printed in the figure:* ten; one",
                  "| Book | [blank] |", f"![Picture, Page 2](figures/{b.id}-ch-01-pic-002-1.jpg)", "**[Page 2 | PDF page 2 | source PDF page 3]**", "- Page 2: “less than”: The sign is missing in the book.", "Chapter 1: Numbers, pp. 1–2."):
            self.assertIn(s, md)
        self.assertIn("- **Sum:** The result of adding.\n- **Total:** The sum of all numbers.", r[2]["text"])
        self.assertIn("the library added the colon", r[2]["text"])
        self.assertEqual([t["title"] for t in r[2]["topics"]], ["Sum", "Total"])
        part = dict(id=r[1]["id"], status="verified", citation=r[1]["citation"], pages=[dict(printed="1", pdf=1), dict(printed="2", pdf=2)], figures=[dict(file=f["file"]) for f in r[1]["figures"]])
        rep = validate.Report()
        validate.check_markdown(type("B", (), dict(id=b.id, version="1.0.0", identity=dict(isbn=BOOK["isbn"], language="en")))(), part, md.encode(), rep)
        self.assertEqual(rep.errors, [])
        page, _ = build.render(library.split_front_matter(md)[1], "/x/", {}, build.T["en"])
        self.assertIn('<pre class="sum">  48\n+ 27\n----</pre>', page)
        self.assertIn("<p>- 3 is less than 2.</p>", page)

    def test_mistakes_in_the_text_file_are_explained(self):
        b = self.book()
        for bad, words in (("| a | b |\n| c |", "same number of cells"), ("| a |  |\n| c | d |", "empty cell"), ("@fig A dog", "has no number"), ("? A dog.", "directly below a figure"), ("```\n1", "has no end"), ("@what", "not a known sign")):
            with self.assertRaisesRegex(ob.Stop, words):
                text.parse(bad.split("\n"), "9")
        for bad, words in (("=== 1\nx\n=== 1\ny", "there twice"), ("x", "before the first line")):
            b.path("text.txt").write_text(bad, encoding="utf-8")
            with self.assertRaisesRegex(ob.Stop, words):
                text.load(b)

    def test_every_page_belongs_to_a_part(self):
        b = self.book(parts=[{"title": "Numbers", "from": "1", "to": "2"}])
        with self.assertRaisesRegex(ob.Stop, "3 belong to no part"):
            b.parts()

    def test_check_finds_changed_numbers_and_lost_words(self):
        b = self.book()
        b.path("text.txt").write_text(self.TEXT.replace("24 × 5", "25 × 5").replace("Is 1", "This is not 1"), encoding="utf-8")
        real = text.load(b)
        read = {}
        for n, p in enumerate(["cover", "1", "2", "3"]):
            words = " ".join(t for _, t in text.printed_text(text.parse(self.TEXT.split("=== ")[n + 1].split("\n")[1:], p))) + (" important number 77" if p == "3" else "")
            read[f"01.pdf-{n + 1:03d}"] = {"words": [[w, 95, 0, 0, 1, 1, "1"] for w in words.split()]}
        b.save("readings/tesseract.json", read)
        b.save("readings/own.json", {k: [[w[0], 0, 0, 1, 1] for w in v["words"]] for k, v in read.items()})
        b.save("proof.json", {p: {"text": records.fingerprint(real[p])} for p in real})
        stop, look, count = text.check(b)
        self.assertIn("page 1: “25”: no program read this in the picture", stop)
        self.assertIn("page 1: “24”: both programs read this, but the text lacks it", stop)
        self.assertIn("page 2: “not”: no program read this in the picture", stop)
        self.assertIn("page 3: “77”: both programs read this, but the text lacks it", stop)
        self.assertTrue(any("important" in x for x in look))
        b.path("accepted.txt").write_text("3 | 77 | stands on the poster in the picture\n", encoding="utf-8")
        self.assertNotIn("page 3: “77”: both programs read this, but the text lacks it", text.check(b)[0])
        # a better description needs no new comparison; other words of the book do
        now = b.path("text.txt").read_text(encoding="utf-8")
        b.path("text.txt").write_text(now.replace("Ten round counters lie in two rows of five.", "Ten red counters lie in two rows of five."), encoding="utf-8")
        self.assertFalse([x for x in text.check(b)[0] if "was changed after" in x])
        b.path("text.txt").write_text(now.replace("Write the sign", "Write a sign").replace("| Pen | 500 |", "| Pen | [?] |"), encoding="utf-8")
        stop = text.check(b)[0]
        self.assertTrue(any("page 1: the text was changed after it was compared with the picture" in x for x in stop))
        self.assertTrue(any("“[?]” is still in the text" in x for x in stop))          # a cell that no program could read
        # a printed “(?)” stops the work until it was confirmed on its page; “[?]” can never be confirmed away
        b.path("text.txt").write_text(now.replace("| Pen | 500 |", "| Pen | (?) |"), encoding="utf-8")
        self.assertTrue(any("“(?)” is still in the text" in x for x in text.check(b)[0]))
        b.path("accepted.txt").write_text("1 | (?) | printed in the price table\n2 | (?) | x\n3 | (?) | x\n", encoding="utf-8")
        self.assertFalse(any("“(?)” is still in the text" in x for x in text.check(b)[0]))
        b.save("proof.json", {})
        self.assertIn("were not compared with their picture", text.check(b)[0][0])

    def test_accuracy_check_counts_only_real_mistakes(self):
        b = self.book()
        d = b.path("audit", "typed")
        d.mkdir(parents=True)
        line = "The sum of 24 and 5 is 29 and it is not 28. " * 30
        key = lambda ours: dict(seed="s", date="2031-01-02", pages={"P01": dict(printed="1", kind="random", text=[["text", ours], ["words", "ten one"]])})
        (d / "P01.txt").write_text(line + "\n{picture: one ten}", encoding="utf-8")
        b.save("audit/key.json", key(line))
        r, open_ = audit.compare(b)
        self.assertEqual((r["passed"], r["word_differences"], open_), (True, 0, []))
        # one wrong number is enough to fail, and an undecided difference is never counted as right
        b.save("audit/key.json", key(line.replace("29", "20", 1)))
        r, open_ = audit.compare(b)
        self.assertEqual((r, open_), (None, ["P01-1"]))
        f = b.path("audit", "differences.txt")
        f.write_text(re.sub(r"P01-1 \| \?(.*)\| $", r"P01-1 | library\1| the page shows 29", f.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
        r, _ = audit.compare(b)
        self.assertEqual((r["passed"], r["numbers_units_negatives_differences"]), (False, 1))

    def test_page_list_needs_eyes(self):
        b = self.book()
        d = b.load("pages.json")
        d["pages"][2]["seen"] = [7]
        b.save("pages.json", {**d, "untouched": True})
        with self.assertRaisesRegex(ob.Stop, "(?s)was not confirmed.*another number was read on PDF page 3.*--checked 3"):
            scan.accept_pages(b)
        b.save("pages.json", {**d, "untouched": False})
        with self.assertRaisesRegex(ob.Stop, "another number was read"):
            scan.accept_pages(b)
        self.assertEqual(len(scan.accept_pages(b, {"3"})), 3)

    def test_words_for_other_publishers(self):
        self.assertIn("not the publisher’s text", ob.words_of("en", "Example Maps Ltd")["desc"])
        self.assertIn("si maandishi ya mchapishaji", ob.words_of("sw", "Example Maps Ltd")["desc"])
        self.assertIn("[Added by the library, not TIE text]", ob.words_of("en", "Tanzania Institute of Education")["desc"])
        self.assertIn("[Imeongezwa na maktaba, si maandishi ya TET]", ob.words_of("sw", "Taasisi ya Elimu Tanzania")["desc"])

    def test_another_publisher_needs_a_written_permission(self):
        self.assertEqual(intake.check_identity(self.book()), [])
        self.assertIn("covers TIE only", intake.check_identity(self.book(permission=""))[0])
        self.assertEqual(intake.check_identity(self.book(permission="", publisher="Taasisi ya Elimu Tanzania")), [])

    def test_nothing_enters_the_library_before_every_step_is_done(self):
        b = self.book()
        b.path("text.txt").write_text(self.TEXT, encoding="utf-8")
        with self.assertRaisesRegex(ob.Stop, "(?s)page list was not accepted.*accuracy check has not passed"):
            records.make(b)

    def test_work_folder_must_stay_outside_the_public_repository(self):
        with self.assertRaisesRegex(ob.Stop, "outside the repository"):
            ob.Job(library.ROOT / "work")


class Place(Work):
    """How a new book stands to the books that are there"""

    def setUp(self):
        super().setUp()
        for m in (intake, records, ob):
            p = mock.patch.object(m, "ROOT", self.root)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(intake, "discover", lambda root=None: library.discover(self.root))
        p.start()
        self.addCleanup(p.stop)
        base.add_book(self.root, "mathematics-std-05-em-pb-2025", 3)

    def test_new_newer_older_same_and_wrong(self):
        num = lambda n: json.loads((self.root / "ledger/identifiers.json").read_text())["identifiers"][n]["isbn"]
        kind = lambda **k: intake.relation(self.book(**k))[0]
        self.assertEqual(kind(level="std-06"), "new")
        self.assertEqual(kind(type="tg"), "new")
        self.assertEqual(kind(type="ref", name="atlas"), "new")
        self.assertEqual(kind(year=2031), "newer")
        self.assertEqual(kind(year=2019), "older")
        self.assertEqual(kind(year=2025, isbn=num("mathematics-std-05-em-pb-2025")), "version")
        self.assertEqual(kind(year=2025), "stop")                     # the same identifier with another ISBN
        self.assertEqual(kind(year=2031, isbn=num("mathematics-std-05-em-pb-2025")), "stop")
        self.assertEqual(kind(year=2025, edition_number=2), "newer")

    def test_new_names_go_into_the_taxonomy(self):
        b = self.book(subject="vocational-skills", subject_name="Vocational Skills", type="ws", level="form-01")
        self.assertEqual(len([x for x in intake.check_identity(b) if "is new" in x]), 3)
        b = self.book(subject="vocational-skills", subject_name="Vocational Skills", type="ws", level="form-01", subject_names={"en": "Vocational Skills", "sw": "Stadi za Kazi"}, type_names={"en": "Workbook", "sw": "Kitabu cha mazoezi"}, level_names={"en": "Form", "sw": "Kidato"})
        self.assertEqual(intake.check_identity(b), [])
        before = json.loads((self.root / "taxonomy.json").read_text(encoding="utf-8"))
        records.names_in_taxonomy(b)
        now = json.loads((self.root / "taxonomy.json").read_text(encoding="utf-8"))
        self.assertEqual(now["subjects"]["vocational-skills"]["sw"], "Stadi za Kazi")
        self.assertEqual((now["resource_types"]["ws"]["en"], now["levels"]["form"]["sw"]), ("Workbook", "Kidato"))
        self.assertEqual({k: v if isinstance(v, list) else {a: c for a, c in v.items() if a in before[k]} for k, v in now.items()}, before)


# ---------------------------------------------------------------- the complete rehearsal

EN = {1: ["# Chapter One: Whole numbers", "## Place value", "Every digit in a number has a place value. The value depends on where the digit stands in the number. In the number 4,725 the digit 7 stands for seven hundreds.",
          "[[Activity 1]]", "1. Write the number 6,318 in words.", "2. Name the place value of the digit 3 in 6,318."],
      2: ["## Adding large numbers", "To add large numbers, write the digits below each other. Add the ones first, then the tens, then the hundreds. Do not forget the numbers that you carry.", "@fig Figure 1: Counting board", "~ hundreds; tens; ones", "? A board with three columns. Round counters lie in every column.",
          "The board in Figure 1 shows how many ones, tens and hundreds a number has."],
      3: ["## Prices at the market", "The table shows what Amina paid at the market on Monday. All prices are in shillings.", "@tab Table 1: Prices at the market", "| Item | Amount | Price |", "| Rice | 3 kg | 7,500 |", "| Beans | 2 kg | 6,400 |", "| Salt | 1 packet | 800 |", "Work out how much Amina paid for the rice and the beans together."],
      4: ["# Chapter Two: Fractions", "## What is a fraction?", "A fraction is a part of a whole. When a loaf is cut into four equal pieces, each piece is one quarter of the loaf. The pieces must be equal.", "[[Exercise 1]]", "1. How many quarters make one whole?", "2. Draw a circle and shade one half of it."],
      5: ["## Comparing fractions", "One half is more than one quarter. Two quarters are the same as one half. Fractions that have the same value are called equal fractions.", "@fig Figure 2: A loaf in four equal pieces", "? A long loaf is cut into four pieces of the same size.", "Look at the pieces in Figure 2. Two of them are half of the loaf."],
      6: ["## Words to remember", "Read these words again and explain each of them to your neighbour. Use them in a sentence of your own about sharing food at home.", "1. Numerator", "2. Denominator", "3. Equal fractions"]}
SW = {1: ["# Sura ya Kwanza: Mpango wa somo", "## Maandalizi", "Mwalimu aandae vifaa vyote kabla ya kipindi kuanza. Vifaa hivyo ni pamoja na vihesabio, kadi za namba na mizani. Usianze somo bila vifaa hivi.", "1. Wapange wanafunzi katika vikundi vya watu 5.", "2. Mpe kila mwanafunzi kadi 10 za namba."],
      2: ["## Tathmini", "Mwishoni mwa kipindi, mwalimu atathmini kama wanafunzi wote wameelewa. Wanafunzi ambao hawakuelewa wapewe mazoezi ya ziada kwa siku 2."]}


class Synthetic:
    """Made-up books: one that looks like a scan with an old hidden text, one with real letters"""

    def __init__(self, folder):
        from PIL import ImageFont
        self.dir = Path(folder)
        self.dir.mkdir(parents=True, exist_ok=True)
        path = next((p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf") if Path(p).is_file()), None)
        self.font = lambda s: ImageFont.truetype(path, s) if path else ImageFont.load_default(s)

    def page(self, lines, number, mark=True):
        import textwrap
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (1240, 1754), "white")
        d = ImageDraw.Draw(im)
        y = 150
        for l in lines:
            if l.startswith(("~ ", "? ")):
                continue
            if l.startswith("@fig"):
                d.rectangle((330, y, 910, y + 230), outline="black", width=3, fill=(225, 235, 250))
                for k in range(3):
                    d.ellipse((400 + 190 * k, y + 110, 470 + 190 * k, y + 180), fill=(190, 60, 50))
                words = next((x[2:].split("; ") for x in lines if x.startswith("~ ")), []) if "board" in l else []
                for k, w in enumerate(words):
                    d.text((385 + 190 * k, y + 30), w, fill="black", font=self.font(26))
                y += 250
                d.text((400, y), l[5:], fill="black", font=self.font(27))
                y += 70
            elif l.startswith("| "):
                for k, c in enumerate(l[2:-2].split(" | ")):
                    d.rectangle((160 + 300 * k, y, 460 + 300 * k, y + 52), outline="black", width=2)
                    d.text((176 + 300 * k, y + 9), c, fill="black", font=self.font(28))
                y += 52
            else:
                big, s = 28, l
                if l.startswith("# "):
                    big, s = 44, l[2:]
                elif l.startswith("## "):
                    big, s = 36, l[3:]
                elif l.startswith("@tab "):
                    s = l[5:]
                elif l.startswith("[["):
                    s = l[2:-2]
                    d.rectangle((150, y - 8, 520, y + 46), fill=(30, 90, 140))
                y += 22 if l.startswith(("| ", "@")) else 0
                for q in textwrap.wrap(s, int(1650 / big)):
                    d.text((160, y), q, fill="white" if l.startswith("[[") else (150, 40, 30) if big > 28 else "black", font=self.font(big))
                    y += int(big * 1.6)
                y += 18
        if number:
            d.text((610, 1655), str(number), fill="black", font=self.font(28))
        return im

    def scan(self, name, pages):
        """Every page is one JPEG picture, with a wrong invisible text behind it"""
        import pikepdf
        from pikepdf import Dictionary, Name, Stream
        pdf = pikepdf.new()
        f = pdf.make_indirect(Dictionary(Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica))
        for im in pages:
            raw = io.BytesIO()
            im.save(raw, "JPEG", quality=88)
            x = Stream(pdf, raw.getvalue())
            x.Type, x.Subtype, x.Width, x.Height, x.BitsPerComponent, x.ColorSpace, x.Filter = Name.XObject, Name.Image, im.width, im.height, 8, Name.DeviceRGB, Name.DCTDecode
            pg = pdf.add_blank_page(page_size=(595, 842))
            pg.obj.Resources = Dictionary(XObject=Dictionary(X=pdf.make_indirect(x)), Font=Dictionary(F=f))
            pg.obj.Contents = pdf.make_indirect(Stream(pdf, b"q 595 0 0 842 0 0 cm /X Do Q BT 3 Tr /F 9 Tf 40 700 Td (wr0ng old h1dden text) Tj ET"))
        pdf.save(self.dir / name)
        return self.dir / name

    def letters(self, name, pages):
        """Real letters, no pictures, as a word processor writes them"""
        import textwrap
        import pikepdf
        from pikepdf import Dictionary, Name, Stream
        pdf = pikepdf.new()
        f = pdf.make_indirect(Dictionary(Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica, Encoding=Name.WinAnsiEncoding))
        for lines, number in pages:
            y, cs = 760, ["BT"]
            for l in lines:
                s = 20 if l.startswith("# ") else 16 if l.startswith("## ") else 12
                for q in textwrap.wrap(re.sub(r"^#+ ", "", l), int(980 / s)):
                    cs.append(f"/F {s} Tf 1 0 0 1 60 {y} Tm ({q}) Tj")
                    y -= int(s * 1.6)
                y -= 8
            cs += [f"/F 12 Tf 1 0 0 1 295 40 Tm ({number}) Tj"] if number else []
            pg = pdf.add_blank_page(page_size=(595, 842))
            pg.obj.Resources = Dictionary(Font=Dictionary(F=f))
            pg.obj.Contents = pdf.make_indirect(Stream(pdf, "\n".join(cs + ["ET"]).encode("cp1252")))
        pdf.save(self.dir / name)
        return self.dir / name

    COVER = ["# Mathematics", "Pupil’s Book", "Standard Five", "Made only for testing"]
    RIGHTS = ["© Test Publisher 2031", "ISBN 978-9900-777-01-4", "This book does not exist. It was made to test the library tools, and it is removed after the test. The pages have the same parts as a real book."]

    def subject_zip(self):
        """A new subject as the owner would send it, with the faults that really happen: a missing page, a doubled page, a copy of a file"""
        en = {n: self.page(l, n) for n, l in EN.items()}
        a = self.scan("maths std 5.pdf", [self.page(self.COVER, None), self.page(self.RIGHTS, "ii"), en[1], en[2], en[3], en[3], en[5], en[6]])       # printed page 4 is missing, 3 is there twice
        b = self.letters("kiongozi.pdf", [(["# Hisabati", "Kiongozi cha Mwalimu", "Darasa la Tano", "ISBN 978-9900-777-02-1", "© Test Publisher 2031"], None)] + [(l, n) for n, l in SW.items()])
        self.scan("page four.pdf", [self.page(["Front of another copy"], None), en[4]])
        z = self.dir / "Mathematics.zip"
        with zipfile.ZipFile(z, "w") as q:
            q.write(a, "Mathematics/English/maths std 5.pdf")
            q.write(a, "Mathematics/English/maths std 5 (1).pdf")
            q.write(b, "Mathematics/Kiswahili/kiongozi.pdf")
            q.writestr("Mathematics/readme.txt", "thank you")
        return z


def draw_text(book):
    """What a careful reader makes of the pages: the known text"""
    front = {"cover": ["## Mathematics", "Pupil’s Book", "Standard Five", "Made only for testing"], "ii": Synthetic.RIGHTS}
    return "\n".join(f"=== {k}\n" + "\n".join(v) + "\n" for k, v in (front | {str(n): l for n, l in EN.items()}).items())


@unittest.skipUnless(READY, "Tesseract or the packages of onboard.py setup are not here")
@unittest.skipIf(os.environ.get("ONBOARDING_NESTED"), "already inside a rehearsal")
class Rehearsal(base.Base):
    """A new subject in two mediums: from the ZIP to the update package, without touching the books that are there"""

    def run_tool(self, *a, ok=True):
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "ONBOARDING_NESTED": "1"}
        r = subprocess.run([sys.executable, str(self.lib / "tools" / "onboard.py"), *map(str, a)], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode == 0, ok, f"{a}\n{r.stdout}\n{r.stderr}")
        return r.stdout + r.stderr

    def step(self, name, n, *a, ok=True):
        return self.run_tool(name, "--work", self.work, "--book", n, *a, ok=ok)

    def file(self, n, *p):
        return self.work.joinpath("books", str(n), *p)

    def change(self, n, name, fn):
        d = json.loads(self.file(n, name).read_text(encoding="utf-8"))
        fn(d)
        self.file(n, name).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def type_again(self, n, change=None):
        """The independent reviewer of the accuracy check, who makes one typing mistake"""
        key = json.loads(self.file(n, "audit", "key.json").read_text(encoding="utf-8"))["pages"]
        for k, (name, e) in enumerate(key.items()):
            t = "\n".join("{picture: " + x + "}" if kind == "words" else x for kind, x in e["text"])
            for a, b in (change or {}).items():
                t = t.replace(a, b)
            self.file(n, "audit", "typed", f"{name}.txt").write_text(t.replace(" the ", " teh ", 1) if k == 0 else t, encoding="utf-8")

    def setUp(self):
        super().setUp()
        self.lib, self.work = self.root, self.tmp / "work"
        for x in ("tools", "docs", ".github"):
            shutil.copytree(library.ROOT / x, self.lib / x, ignore=shutil.ignore_patterns("__pycache__"))
        for x in ("README.md", "START-HERE.md", "LICENSE-NOTICE.md", ".gitignore", ".gitattributes"):
            shutil.copy(library.ROOT / x, self.lib / x)
        git = lambda *a: subprocess.run(["git", "-C", str(self.lib), "-c", "user.name=t", "-c", "user.email=t@example.org", *a], check=True, capture_output=True)
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-q", "-m", "the library before")
        data = os.environ.get("ONBOARDING_DATA")
        if data:
            shutil.copytree(Path(data) / "tessdata", self.work / "tessdata")
        self.made = Synthetic(self.tmp / "made")

    def test_new_subject_from_zip_to_package(self):
        before = {b.id: b.fingerprint() for b in library.discover(self.lib)}
        out = self.run_tool("start", "--work", self.work, "--zip", self.made.subject_zip())
        self.assertIn("the same file as Mathematics/English/maths std 5.pdf", out)
        found = [json.loads(self.file(n, "identity.json").read_text(encoding="utf-8")) for n in (1, 2)]
        self.assertEqual([(i["subject"], i["level"], i["medium"], i["type"], i["year"], i["isbn"]) for i in found],
                         [("mathematics", "std-05", "em", "pb", 2031, "978-9900-777-01-4"), ("mathematics", "std-05", "km", "tg", 2031, "978-9900-777-02-1")])

        # book 1: a scan with a missing and a doubled page
        out = self.step("pages", 1)
        self.assertIn("PDF page 6: is a copy of PDF page 5 (printed page 3)", out)
        self.assertIn("7 pages are used, 1 left out", out)
        self.assertIn("Printed page 4 missing", out)
        self.change(1, "identity.json", lambda d: d.update(confirmed=True, title="Mathematics Pupil’s Book Standard Five", publication="Published 2031", publisher="Test Publisher", copyright="© Test Publisher 2031", permission="Nobody has to allow it, because the book is made up for this test.",
                                                           parts=[{"title": "Whole numbers", "from": "1", "to": "3"}, {"title": "Fractions", "from": "4", "to": "6"}]))
        out = self.step("accept-pages", 1, ok=False)
        self.assertIn("Printed page 4 missing", out)
        self.assertIn("pages.json was not confirmed", out)
        self.assertIn("Finish first", self.step("read", 1, ok=False))
        self.step("add-source", 1, "--pdf", self.made.dir / "page four.pdf", "--origin", "Another copy of the same printing")

        def put_page_4(d):
            at = next(k for k, p in enumerate(d["pages"]) if p["printed"] == "5")
            d["pages"].insert(at, {"file": json.loads(self.file(1, "sources.json").read_text())[1]["file"], "page": 2, "printed": "4", "use": True})
            d["untouched"] = False
        self.change(1, "pages.json", put_page_4)
        self.step("pages", 1)
        self.assertIn("ch-02: Chapter Two: Fractions, 3 pages", self.step("accept-pages", 1))
        self.step("read", 1)
        draft = self.file(1, "draft.txt").read_text(encoding="utf-8")
        want = [w for l in draw_text(None).split("\n") if not l.startswith(("=== ", "? ")) for w in text.norm(l)]
        got = " ".join(text.norm(draft))
        self.assertGreater(sum(w in got for w in want) / len(want), .97)          # the machines read almost everything; the rest is the reader's work
        self.assertIn("# Chapter One: Whole numbers", draft)
        self.assertIn("| Rice | 3 kg | 7,500 |\n| Beans | 2 kg | 6,400 |\n| Salt | 1 packet | 800 |", draft)

        # a careless reader changes one number: the check finds it
        self.file(1, "text.txt").write_text(draw_text(None).replace("Beans | 2 kg | 6,400", "Beans | 2 kg | 6,900"), encoding="utf-8")
        self.assertIn("were not compared with their picture yet", self.step("check", 1, ok=False))
        self.assertIn("Picture:", self.step("show", 1, "--pages", "1-2"))
        self.step("done", 1, "--pages", "cover,ii,1-6")
        self.assertIn("“900”", self.step("check", 1, ok=False))
        self.file(1, "text.txt").write_text(draw_text(None), encoding="utf-8")
        self.step("done", 1, "--pages", "3")
        self.assertIn("Nothing to repair", self.step("check", 1))
        self.step("figures", 1)
        self.assertIn("2 figures accepted", self.step("accept-figures", 1))
        self.assertIn("accuracy check has not passed", self.step("make", 1, ok=False))
        # a sample that finds a wrong number does not pass, and the next sample draws other pages
        self.step("sample", 1)
        self.assertIn("a sample is waiting", self.run_tool("status", "--work", self.work))
        self.assertIn("A sample is waiting already", self.step("sample", 1, ok=False))
        key = json.loads(self.file(1, "audit", "key.json").read_text(encoding="utf-8"))
        name = next(k for k, e in key["pages"].items() if e["printed"] == "3")
        for x in key["pages"][name]["text"]:
            x[1] = x[1].replace("7,500", "7,300")
        self.file(1, "audit", "key.json").write_text(json.dumps(key), encoding="utf-8")
        self.type_again(1, {"7,300": "7,500"})
        self.step("compare", 1, ok=False)
        f = self.file(1, "audit", "differences.txt")
        f.write_text(re.sub(r"^(P\d+-\d+) \| \? \| (.*) \| $", lambda m: f"{m[1]} | {'library' if '7,300' in m[2] else 'typed'} | {m[2]} | the page shows it", f.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
        self.assertIn("NOT passed", self.step("compare", 1, ok=False))
        self.step("sample", 1)
        again = json.loads(self.file(1, "audit", "key.json").read_text(encoding="utf-8"))
        self.assertEqual(len(again["pages"]), 7)            # all six numbered pages and the page with the ISBN
        self.assertNotEqual((again["seed"], [e["printed"] for e in again["pages"].values()]), (key["seed"], [e["printed"] for e in key["pages"].values()]))
        self.type_again(1)
        self.assertIn("wait for a decision", self.step("compare", 1, ok=False))
        f = self.file(1, "audit", "differences.txt")
        f.write_text(re.sub(r"^(P\d+-\d+) \| \? \| (.*) \| $", r"\1 | typed | \2 | the page shows “the”", f.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
        self.assertIn("passed", self.step("compare", 1))
        self.assertIn("New in the library: mathematics-std-05-em-pb-2031", self.step("make", 1))

        # book 2: real letters, Kiswahili, a teacher's guide
        self.step("pages", 2)
        self.change(2, "identity.json", lambda d: d.update(confirmed=True, title="Hisabati Kiongozi cha Mwalimu Darasa la Tano", publication="Toleo la Kwanza 2031", edition="Toleo la Kwanza 2031", publisher="Test Publisher", copyright="© Test Publisher 2031", permission="Nobody has to allow it, because the book is made up for this test.",
                                                           parts=[{"title": "Mpango wa somo", "from": "1", "to": "2"}]))
        self.change(2, "pages.json", lambda d: d.update(untouched=False))
        self.step("accept-pages", 2)
        self.step("read", 2)
        self.file(2, "text.txt").write_text("=== cover\n## Hisabati\nKiongozi cha Mwalimu\nDarasa la Tano\nISBN 978-9900-777-02-1\n© Test Publisher 2031\n" + "\n".join(f"=== {n}\n" + "\n".join(l) for n, l in SW.items()), encoding="utf-8")
        self.step("done", 2, "--pages", "cover,1,2")
        self.step("check", 2)
        self.step("figures", 2)
        self.step("accept-figures", 2)
        self.step("sample", 2)
        self.type_again(2)
        self.assertIn("passed", self.step("compare", 2))
        self.assertIn("3 pages are not single pictures", self.step("make", 2))

        out = self.run_tool("package", "--work", self.work, "--name", "2031-01-mathematics-5", "--summary", "Adds Mathematics Standard Five", "--out", self.tmp / "out")
        self.assertIn("Books from before that stay unchanged, byte for byte: 2", out)
        self.assertIn("Old library plus this package gives exactly the new library", out)
        self.look_at_the_result(before)
        self.go_on_elsewhere()

    def look_at_the_result(self, before):
        import build
        new = {b.id: b for b in library.discover(self.lib)}
        self.assertEqual({i: new[i].fingerprint() for i in before}, before)
        self.assertEqual(set(new) - set(before), {"mathematics-std-05-em-pb-2031", "mathematics-std-05-km-tg-2031"})
        with zipfile.ZipFile(self.tmp / "out" / "2031-01-mathematics-5_UPDATE_ONLY.zip") as z:
            names = [n for n in z.namelist() if n.startswith("UPLOAD-THESE/")]
            how = z.read("HOW-TO-UPLOAD.txt").decode()
        self.assertTrue(all(n.split("/", 1)[1].startswith(("content/mathematics/", "ledger/identifiers.json", "updates/")) for n in names), names)
        self.assertIn(f"The tab Changes shows {len(names)} files", how)
        self.assertIn(f"The folder UPLOAD-THESE holds {len(names)} files", how)
        site = self.tmp / "site"
        s = build.Site(self.lib, site, base.SITE, "owner/library", "0" * 40, {}, "2031-01-02")
        s.build()
        self.assertEqual(build.check_links(site, base.SITE)[1], [])
        read = lambda p: (site / p).read_text(encoding="utf-8")
        self.assertIn("4 books, 7 chapters, 21 pages, 6 figures", read("index.html"))
        for p, words in (("index.html", "Mathematics / Hisabati"), ("mathematics/index.html", "Standard Five"), ("mathematics/km/std-05/index.html", "Kiongozi cha Mwalimu"), ("index.json", "mathematics-std-05-em-pb-2031-ch-02"), ("llms.txt", "Hisabati Kiongozi"), ("ai/index.html", "978-9900-777-01-4"),
                         ("mathematics/em/std-05/pb-2031/ch-01/index.html", "[Page 3]"), ("mathematics/em/std-05/pb-2031/mathematics-std-05-em-pb-2031-ch-01.txt", "| Beans | 2 kg | 6,400 |"), ("mathematics/km/std-05/tg-2031/ch-01/index.html", "[Ukurasa 2]"), ("search/index.json", "Counting board"), ("search/w/de.json", "denominator"),
                         ("latest/mathematics-std-05-em-pb/index.html", "mathematics-std-05-em-pb-2031")):
            self.assertIn(words, read(p), p)
        # the hidden text of the PDFs carries the page mark and the ISBN, and the old wrong text is gone
        import pypdfium2
        doc = pypdfium2.PdfDocument(str(new["mathematics-std-05-em-pb-2031"].folder / "mathematics-std-05-em-pb-2031-ch-02.pdf"))
        t = doc[0].get_textpage().get_text_range()
        self.assertIn("[Page 4]", t)
        self.assertIn("ISBN 978-9900-777-01-4", t)
        self.assertNotIn("wr0ng", t)
        self.assertEqual(doc.get_page_label(0), "4")
        doc.close()
        doc = pypdfium2.PdfDocument(str(new["mathematics-std-05-km-tg-2031"].folder / "mathematics-std-05-km-tg-2031-ch-01.pdf"))
        t = doc[1].get_textpage().get_text_range()
        self.assertEqual((t.count("Tathmini"), "[Ukurasa 2]" in t), (1, True))
        doc.close()
        d = new["mathematics-std-05-em-pb-2031"].data
        self.assertEqual(d["source"]["recovered"], [{"pages": ["4"], "origin": "Another copy of the same printing"}])
        self.assertTrue(any("4 were missing" in x for x in d["quality"]["limitations"]))
        with zipfile.ZipFile(self.tmp / "out" / "2031-01-mathematics-5_PRIVATE_EVIDENCE.zip") as z:
            self.assertFalse([n for n in z.namelist() if n.endswith((".pdf", ".png", ".jpg"))])
            self.assertIn("books/1/audit/differences.txt", z.namelist())

    def go_on_elsewhere(self):
        """The saved state, the same ZIP and a fresh clone are enough to go on in another conversation"""
        self.run_tool("save", "--work", self.work, "--out", self.tmp / "progress.zip")
        fresh = self.tmp / "fresh"
        subprocess.run(["git", "clone", "-q", str(self.lib), str(fresh)], check=True)
        old, self.lib = self.lib, fresh
        out = self.run_tool("resume", "--work", self.tmp / "work2", "--progress", self.tmp / "progress.zip", "--zip", self.made.dir / "Mathematics.zip", ok=False)
        self.assertIn("page four.pdf", out)                 # the added source has to be given again too
        shutil.rmtree(self.tmp / "work2", ignore_errors=True)
        with zipfile.ZipFile(self.tmp / "extra.zip", "w") as z:
            z.write(self.made.dir / "page four.pdf", "page four.pdf")
        subprocess.run(["git", "-C", str(fresh), "clean", "-fdq"], check=True)
        subprocess.run(["git", "-C", str(fresh), "checkout", "-q", "--", "."], check=True)
        out = self.run_tool("resume", "--work", self.tmp / "work2", "--progress", self.tmp / "progress.zip", "--zip", self.made.dir / "Mathematics.zip", "--zip", self.tmp / "extra.zip")
        self.assertIn("this book is finished", out)
        # published books are left out, and going on stops if the library does not hold them
        subprocess.run(["git", "-C", str(fresh), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(fresh), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "published"], check=True)
        out = self.run_tool("save", "--work", self.tmp / "work2", "--out", self.tmp / "small.zip")
        self.assertIn("Unfinished books: 0", out)
        with zipfile.ZipFile(self.tmp / "small.zip") as z:
            self.assertFalse([n for n in z.namelist() if n.startswith(("finished/", "work/books/"))])
        bare = self.tmp / "not-uploaded"
        subprocess.run(["git", "clone", "-q", str(old), str(bare)], check=True)
        self.lib = bare
        out = self.run_tool("resume", "--work", self.tmp / "work3", "--progress", self.tmp / "small.zip", "--zip", self.made.dir / "Mathematics.zip", ok=False)
        self.assertIn("Upload it first", out)
        self.lib = fresh
        subprocess.run(["git", "-C", str(fresh), "reset", "-q", "HEAD~1"], check=True)
        self.assertIn("Picture:", self.run_tool("show", "--work", self.tmp / "work2", "--book", 1, "--pages", "2"))      # page pictures are made again when needed
        self.assertEqual({b.id: b.fingerprint() for b in library.discover(old)}, {b.id: b.fingerprint() for b in library.discover(fresh)})
        self.run_tool("package", "--work", self.tmp / "work2", "--name", "2031-01-mathematics-5", "--summary", "Adds Mathematics Standard Five", "--out", self.tmp / "out2")


if __name__ == "__main__":
    unittest.main()
