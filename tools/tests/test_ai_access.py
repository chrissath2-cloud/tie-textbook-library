"""Tests for version 1.0.2: how AI tools find, read and cite the books.

  python -m unittest discover -s tools/tests
"""
import functools
import html
import http.server
import json
import re
import shutil
import subprocess
import sys
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_library as base  # noqa: E402
from test_library import A, B, C, SITE, add_book, edit, sha  # noqa: E402
import build  # noqa: E402
import library  # noqa: E402
import livecheck  # noqa: E402
import withdrawals  # noqa: E402

REPO, REF = "owner/library", "0123456789abcdef0123456789abcdef01234567"
RAW = f"https://raw.githubusercontent.com/{REPO}/{REF}/content/"


def kiswahili(root, bid):
    """Turn a made-up book into a Kiswahili one, with the page marks that Kiswahili books have."""
    folder = root / "content" / library.expected_path(bid)
    for f in folder.glob("*.md"):
        t = re.sub(r"\*\*\[Page (\d+) \| PDF page (\d+) \| source PDF page (\d+)\]\*\*", r"**[Ukurasa \1 | ukurasa wa PDF \2 | ukurasa wa PDF chanzo \3]**", f.read_text(encoding="utf-8"))
        t = t.replace('\nlanguage: "en"', '\nlanguage: "sw"', 1)
        f.write_bytes(t.encode())

    def fix(d):
        d["identity"]["language"] = "sw"
        for p in d["parts"]:
            raw = (folder / p["files"]["markdown"]["name"]).read_bytes()
            p["files"]["markdown"].update(bytes=len(raw), sha256=sha(raw))
    edit(folder, fix)


class AccessBase(base.Base):
    def setUp(self):
        super().setUp()
        kiswahili(self.root, B)

    def build(self, repo=REPO, address=SITE, name="site"):
        out = self.tmp / name
        s = build.Site(self.root, out, address, repo, REF if repo else "", {}, "2026-12-26")
        s.build()
        n, bad = build.check_links(out, address)
        self.assertEqual(bad, [])
        return out

    def json(self, out, path):
        return json.loads((out / path).read_text(encoding="utf-8"))

    def prompt(self, out, path, n=0):
        t = (out / path / "index.html").read_text(encoding="utf-8")
        return html.unescape(re.findall(r'<textarea id="[^"]+"[^>]*>(.*?)</textarea>', t, re.S)[n])


PA, PB = library.expected_path(A), library.expected_path(B)


class CompleteIndex(AccessBase):
    """Finding 2: index.json at the top of the site lists everything, down to the files of every chapter."""

    def test_every_book_and_chapter_with_every_address(self):
        add_book(self.root, C, 3)
        out = self.build()
        d = self.json(out, "index.json")
        books = {b.id: b for b in library.discover(self.root)}
        self.assertEqual(d["counts"], {"subjects": 2, "books": 3, "chapters": 6, "pages": 15, "figures": 6})
        self.assertEqual({r["id"] for r in d["resources"]}, set(books))
        for r in d["resources"]:
            b = books[r["id"]]
            self.assertEqual((r["isbn"], r["chapters"], r["title"]), (b.identity["isbn"], 2, b.identity["title"]))
            self.assertTrue(r["subject_name"] and r["medium_name"] and r["level_name"])
            self.assertEqual([p["id"] for p in r["parts"]], [p["id"] for p in b.parts])
            for p, q in zip(r["parts"], b.parts):
                self.assertEqual((p["number"], p["title"], p["printed_pages"], p["pdf_pages"]), (q["number"], q["title"], q["printed_pages"], len(q["pages"])))
                for k in ("web_page", "text", "markdown", "pdf"):
                    u = p[k][len(SITE):]
                    self.assertTrue((out / (u + "index.html" if u.endswith("/") else u)).is_file(), p[k])
                self.assertEqual(p["markdown_on_github"], RAW + b.rel + "/" + q["files"]["markdown"]["name"])

    def test_subjects_mediums_and_standards(self):
        add_book(self.root, C, 3)
        d = self.json(out := self.build(), "index.json")
        found = [(s["id"], m["id"], lv["id"], i) for s in d["subjects"] for m in s["mediums"] for lv in m["standards"] for i in lv["books"]]
        self.assertEqual(sorted(found), sorted([("science", "em", "std-05", A), ("science", "km", "std-05", B), ("mathematics", "em", "std-05", C)]))
        for s in d["subjects"]:
            for x in [s, *s["mediums"], *(lv for m in s["mediums"] for lv in m["standards"])]:
                self.assertTrue(x["name"] and x["name_sw"])
                self.assertTrue((out / x["index"][len(SITE):]).is_file())
                self.assertTrue((out / x["url"][len(SITE):] / "index.html").is_file())

    def test_a_reader_of_the_first_lines_can_go_on(self):
        keys = list(self.json(self.build(), "index.json"))
        self.assertLess(keys.index("how_to_use"), keys.index("resources"))
        self.assertLess(keys.index("subjects"), keys.index("resources"))

    def test_what_version_1_0_1_published_is_still_there(self):
        """Programs written for the older files must go on working."""
        out = self.build()
        book = ["id", "title", "subject", "medium", "language", "level", "resource_type", "publisher", "year", "edition", "isbn", "status", "version", "url", "index"]
        part = ["id", "kind", "number", "title", "printed_pages", "web_page", "text", "pdf", "markdown", "markdown_on_github"]
        has = lambda d, keys: self.assertEqual([k for k in keys if k not in d], [])
        d = self.json(out, "index.json")
        has(d, ["schema", "name", "description", "url", "rights", "published", "sections", "catalog", "resources"])
        self.assertEqual((d["schema"], d["catalog"], d["sections"]), ("ai-textbook-library/index/1", SITE + "catalog.json", [SITE + "science/index.json"]))
        c = self.json(out, "catalog.json")
        has(c, ["schema", "name", "url", "published", "resources"])
        for r in d["resources"] + c["resources"]:
            has(r, book + ["parts"])
            for p in r["parts"]:
                has(p, part)
        lv = self.json(out, "science/em/std-05/index.json")
        has(lv, ["schema", "path", "names", "url", "sections", "current", "resources"])
        for path in (PA + "/index.json", "latest/science-std-05-em-pb/index.json"):
            b = self.json(out, path)
            has(b, book + ["rights", "citation", "superseded_by", "limitations", "topics", "downloads", "parts"])
            for p in b["parts"]:
                has(p, part + ["citation", "words", "sha256", "bytes"])
        for f in ("state.json", "llms.txt", "sitemap.xml", "robots.txt", "ai/index.html", "about/index.html", "search/index.html", "search/index.json", "404.html", PA + "/book.json", PA + "/topics.json", PA + "/topics/index.html",
                  PA + f"/{A}-ch-01.txt", PA + f"/{A}-ch-01.md", PA + f"/{A}-ch-01.pdf", PA + f"/figures/{A}-ch-01-fig-01.jpg"):
            self.assertTrue((out / f).is_file(), f)

    def test_withdrawn_book_and_chapter_are_not_listed(self):
        withdrawals.withdraw(self.root, B, "Asked for by the publisher", "2027-01-01")
        withdrawals.withdraw(self.root, A + "-ch-01", "Rights of one picture", "2027-01-01")
        out = self.build()
        t = (out / "index.json").read_text(encoding="utf-8")
        self.assertNotIn(B, t)
        self.assertNotIn(A + "-ch-01", t)
        self.assertEqual(self.json(out, "index.json")["counts"], {"subjects": 1, "books": 1, "chapters": 1, "pages": 3, "figures": 1})
        for f in ("llms.txt", "ai/index.html", "index.html", "science/index.html"):
            self.assertNotIn(A + "-ch-01", (out / f).read_text(encoding="utf-8"), f)

    def test_empty_library(self):
        shutil.rmtree(self.root / "content")
        (self.root / "content").mkdir()
        d = self.json(self.build(), "index.json")
        self.assertEqual((d["resources"], d["subjects"], d["counts"]["books"]), ([], [], 0))


class PageMarks(AccessBase):
    """Finding 3: prompts explain the short and the long page mark, in both languages."""

    EN = ("[Page 1]", "[Page 1 | PDF page 1 | source PDF page 1]")
    EN3 = ("[Page 3]", "[Page 3 | PDF page 1 | source PDF page 3]")
    SW3 = ("[Ukurasa 3]", "[Ukurasa 3 | ukurasa wa PDF 1 | ukurasa wa PDF chanzo 3]")

    def has(self, text, *marks):
        for m in marks:
            for form in m:
                self.assertIn(form, text)
        self.assertNotIn("[Page N]", text)
        self.assertNotIn("[Ukurasa N]", text)

    def test_every_kind_of_prompt(self):
        out = self.build()
        self.has(self.prompt(out, PA + "/ch-02"), self.EN3)
        self.has(self.prompt(out, PB + "/ch-02"), self.SW3)
        self.has(self.prompt(out, PA), self.EN3)            # a book shows the example that cannot be misread
        self.has(self.prompt(out, PB), self.SW3)
        self.has(self.prompt(out, "latest/science-std-05-km-pb"), self.SW3)
        for path in ("", "science"):
            self.has(self.prompt(out, path), self.EN3, self.SW3)
        self.has(self.prompt(out, "science/em"), self.EN3)
        self.has(self.prompt(out, "science/km/std-05"), self.SW3)
        self.assertIn("straight after “Page”", self.prompt(out, PA + "/ch-02"))
        self.assertIn("baada ya neno “Ukurasa”", self.prompt(out, PB + "/ch-02"))

    def test_indexes_overview_and_help_page(self):
        out = self.build()
        for path in ("index.json", "science/index.json", "science/km/std-05/index.json", PB + "/index.json"):
            m = self.json(out, path)["how_to_use"]["page_marks"]
            self.assertIn(self.SW3[0], m["short"])
            for form in m["short"] + m["long"]:
                self.assertIsNotNone(re.fullmatch(m["pattern"], form), form)
        self.has((out / "llms.txt").read_text(encoding="utf-8"), self.EN3, self.SW3)
        self.assertIn(self.EN3[1], (out / "ai/index.html").read_text(encoding="utf-8"))

    def test_pattern(self):
        for text, page in (("[Page 16]", "16"), ("[Ukurasa 75 | ukurasa wa PDF 1 | ukurasa wa PDF chanzo 94]", "75"), ("[Page iv | PDF page 5 | TIE online edition, viewer page 5]", "iv")):
            self.assertEqual(re.fullmatch(library.PRINTED_PAGE, text)[1], page)
        for text in ("[Page N]", "[blank]", "[Cover | PDF page 1 | source PDF page 1]", "[picture: Page 3]"):
            self.assertIsNone(re.fullmatch(library.PRINTED_PAGE, text), text)

    def test_text_file_explains_itself(self):
        out = self.build()
        t = (out / PB / f"{B}-ch-02.txt").read_text(encoding="utf-8").split("\n# ")[0]
        for x in ("Kurasa zilizochapishwa: 3–5", self.SW3[1] + " maana yake ni ukurasa uliochapishwa 3", "ISBN 978", SITE + PB + "/ch-02/", RAW + PB):
            self.assertIn(x, t)

    def test_real_books(self):
        """Every page of every book in this repository has a mark that the published pattern finds, in the right order."""
        books = library.discover(base.REPO)
        for b in books:
            for p in b.parts:
                t = (b.folder / p["files"]["markdown"]["name"]).read_text(encoding="utf-8")
                want = [x["printed"] for x in p["pages"] if re.fullmatch("[0-9]+|[ivxlc]+", x["printed"])]
                self.assertEqual(livecheck.printed_marks(t), want, p["id"])


class Formats(AccessBase):
    """Finding 1: web page, text and Markdown are for reading and citing. The PDF is for looking."""

    def test_pdf_is_the_last_choice_and_says_why(self):
        out = self.build()
        for path, label in ((PA + "/ch-02", "PDF, only for looking"), (PB + "/ch-02", "PDF, kwa ajili ya kuangalia")):
            p = self.prompt(out, path)
            at = [p.index(x) for x in (path + "/", ".txt", ".md", "raw.githubusercontent.com", ".pdf")]
            self.assertEqual(at, sorted(at))
            self.assertIn(label, p)
        self.assertIn("PDF page 1 is printed page 3, PDF page 2 is 4", self.prompt(out, PA + "/ch-02"))
        self.assertIn("ukurasa wa PDF 1 ni ukurasa uliochapishwa 3, ukurasa wa PDF 2 ni 4", self.prompt(out, PB + "/ch-02"))
        d = self.json(out, "index.json")
        self.assertEqual(d["how_to_use"]["read_in_this_order"], ["web_page", "text", "markdown", "markdown_on_github"])
        self.assertEqual([k for k in d["resources"][0]["parts"][0] if k in livecheck.KINDS], ["web_page", "text", "markdown", "markdown_on_github", "pdf"])

    def test_pages_of_the_pdf(self):
        d = self.json(self.build(), PA + "/index.json")
        self.assertEqual(d["parts"][1]["pdf_page_1_is_printed_page"], "3")
        self.assertEqual(d["parts"][1]["printed_to_pdf_page"], {"3": 1, "4": 2, "5": 3})

    def test_no_counting_rule_when_pages_do_not_count_on(self):
        s = build.Site(self.root, self.tmp / "x", SITE)
        page = lambda printed, pdf: {"printed": printed, "pdf": pdf}
        self.assertEqual(s.first_printed({"pages": [page("7", 1), page("8", 2)]}), 7)
        for pages in ([page("7", 1), page("9", 2)], [page("cover", 1), page("i", 2)], []):
            self.assertIsNone(s.first_printed({"pages": pages}))

    def test_book_without_isbn(self):
        edit(self.root / "content" / PA, lambda d: d["identity"].update(isbn=None))
        out = self.build()
        for path in (PA, PA + "/ch-01"):
            self.assertIn("ISBN not stated", self.prompt(out, path))
        for path in (PA, PA + "/ch-01", ""):
            self.assertNotIn("None", self.prompt(out, path))
        # the library prompt no longer lists the books itself: the list and the map that it points to carry the ISBN
        listed = {r["id"]: r for r in self.json(out, "select/all/all-standards/index.json")["resources"]}
        self.assertIsNone(listed[A]["isbn"])
        self.assertIn("ISBN not stated", (out / PA / "map.txt").read_text(encoding="utf-8"))


class GitHubCopies(AccessBase):
    """The same words at a second address, for tools whose network does not reach GitHub Pages."""

    def test_every_prompt_offers_them(self):
        out = self.build()
        self.assertIn(RAW + f"{PA}/{A}-ch-01.md", self.prompt(out, PA + "/ch-01"))
        # a whole-book prompt names one GitHub folder holding every chapter file, and the map
        self.assertIn(f"https://github.com/{REPO}/tree/{REF}/content/{PB}", self.prompt(out, PB))
        self.assertIn(SITE + PB + "/map.txt", self.prompt(out, PB))
        home = self.prompt(out, "")
        self.assertIn(f"https://github.com/{REPO}", home)     # one address for the copies; the chapter addresses are in llms.txt
        for x in (RAW + f"{PA}/{A}-ch-01.md", RAW + f"{PB}/{B}-ch-01.md"):
            self.assertIn(x, (out / "llms.txt").read_text(encoding="utf-8"))
        self.assertEqual(self.json(out, "index.json")["resources"][0]["record_on_github"], RAW + PA + "/book.json")
        self.assertIn(RAW, (out / "llms.txt").read_text(encoding="utf-8"))

    def test_a_block_is_not_called_a_missing_page(self):
        out = self.build()
        for path, words in ((PA + "/ch-01", "comes from your own tool"), (PA, "comes from your own tool"), ("", "comes from your own tool"), (PB, "hutoka kwenye zana yako")):
            self.assertIn(words, self.prompt(out, path))
        self.assertIn("If it opens for you, the website works", (out / "ai/index.html").read_text(encoding="utf-8"))

    def test_none_are_invented_without_a_repository(self):
        out = self.build(repo="")
        for f in out.rglob("*"):
            if f.suffix in (".html", ".json", ".txt"):
                self.assertNotIn("raw.githubusercontent.com", f.read_text(encoding="utf-8"), f)


class ManyBooks(AccessBase):
    """The same files stay usable when the library grows."""

    def test_two_hundred_books(self):
        s = build.Site(self.root, self.tmp / "big", SITE, REPO, REF)
        s.out.mkdir()
        s.books = s.books * 100
        s.machine_files()
        s.ai_page()
        s.home()
        d = json.loads((s.out / "index.json").read_text(encoding="utf-8"))
        self.assertEqual((d["counts"]["books"], len(d["resources"])), (200, 200))
        start = (s.out / "index.json").read_text(encoding="utf-8").split('"resources"')[0]
        self.assertLess(len(start), 20000)                  # the way to every section stands at the beginning
        self.assertIn(SITE + "science/km/std-05/index.json", start)
        self.assertLess((s.out / "llms.txt").stat().st_size, 90000)
        self.assertLess(len(self.prompt(s.out, "")), 4000)
        t = (s.out / "ai/index.html").read_text(encoding="utf-8")
        self.assertIn(SITE + "science/em/std-05/", t)
        self.assertLess(len(t), 30000)

    def test_a_new_subject_standard_and_medium_appear_by_themselves(self):
        new = "geography-environment-std-03-06-both-ref-nd"
        add_book(self.root, new, 9)
        out = self.build()
        d = self.json(out, "index.json")
        self.assertIn("geography-environment", [s["id"] for s in d["subjects"]])
        self.assertIn("/geography-environment/both/std-03-06/ref-nd/ch-01/", (out / "index.json").read_text(encoding="utf-8"))
        self.assertIn("geography-environment/both", (out / "llms.txt").read_text(encoding="utf-8"))


class Server(AccessBase):
    """A small web server that can misbehave, in place of the public website."""

    def setUp(self):
        super().setUp()
        self.count, self.trouble = {}, {}
        test = self

        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def list_directory(self, path):                 # GitHub Pages shows no folder lists
                self.send_error(404)

            def answer(self, send):
                p = self.path.split("?")[0].lstrip("/")
                test.count[p] = test.count.get(p, 0) + 1
                code, times = test.trouble.get(p, (0, 0))
                if test.count[p] <= times:
                    return self.send_error(code)
                send()

            def do_GET(self):
                self.answer(super().do_GET)

            def do_HEAD(self):
                self.answer(super().do_HEAD)
        Handler.extensions_map = {**Handler.extensions_map, ".md": "text/markdown; charset=utf-8", ".txt": "text/plain; charset=utf-8"}
        self.out = self.tmp / "live"
        self.out.mkdir()
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(self.out)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.address = f"http://127.0.0.1:{srv.server_port}/"
        self.out.rmdir()
        self.build(address=self.address, name="live")
        real = livecheck.open_once
        self.hub = self.tmp / "hub"                         # the files as GitHub shows them
        shutil.copytree(self.root / "content", self.hub)

        def no_internet(url, only_size, timeout):           # the GitHub copies are read from the test library
            if url.startswith(RAW):
                f = self.hub / url[len(RAW):]
                if not f.is_file():
                    raise urllib.error.HTTPError(url, 404, "", {"Server": "github.com"}, None)
                return livecheck.Answer(url, 200, "text/plain; charset=utf-8", f.read_bytes(), f.stat().st_size)
            if url in livecheck.OUTSIDE:
                return livecheck.Answer(url, 200)
            return real(url, only_size, timeout)
        p = mock.patch.object(livecheck, "open_once", no_internet)
        p.start()
        self.addCleanup(p.stop)

    def live(self, **k):
        return livecheck.run(self.address, wait=0, **{"root": self.root, **k})


class LiveCheck(Server):
    """Problems of the website, short breaks and limits of the network are told apart."""

    def test_good_website(self):
        for full in (False, True):
            code, report = self.live(full=full)
            self.assertEqual(code, 0, report)
            self.assertIn("2 of 2 books, 4 chapters", report)
            self.assertIn("| Copy on GitHub | 4 of 4 | 0 | 0 |", report)
            self.assertIn("the limit is in that tool or its network", report)

    def test_faults_of_the_website_are_found(self):
        page, text = self.out / PA / "ch-02/index.html", self.out / PB / f"{B}-ch-01.txt"
        for f, change, words in (
                (page, None, "404: the address does not exist"),
                (page, lambda t: t.replace("[Page 4]", "[Page four]"), "lacks the marks of printed pages 4"),
                (text, lambda t: t.split("**[Ukurasa 2")[0], "lacks the marks of printed pages 2"),
                (text, lambda t: t.replace("ISBN 978", "ISBN 000"), "does not show the ISBN"),
                (self.out / PA / f"{A}-ch-01.md", lambda t: t.replace("Words", "Wordz"), "is not the file that was checked"),
                (self.out / PA / f"{A}-ch-01.pdf", lambda t: t + "x", "bytes instead of"),
                (self.out / PA / f"figures/{A}-ch-01-fig-01.jpg", None, "404"),
                (self.out / PA / "index.json", lambda t: "{ broken", "is not readable JSON"),
                (self.out / "science/km/index.json", None, "404")):
            keep = f.read_bytes()
            if change:
                f.write_bytes(change(keep.decode("utf-8")).encode())
            else:
                f.unlink()
            code, report = self.live()
            f.write_bytes(keep)
            self.assertEqual(code, 1, f)
            self.assertIn(words, report)
        self.assertEqual(self.live()[0], 0)

    def test_missing_or_altered_map_is_found(self):
        f = self.out / PA / "map.txt"
        keep = f.read_bytes()
        self.assertIn("| Book map |", self.live()[1])
        for change in (None, keep + b"x"):
            f.unlink() if change is None else f.write_bytes(change)
            code, report = self.live()
            f.write_bytes(keep)
            self.assertEqual(code, 1, report)
            self.assertIn("/map.txt", report)

    def test_missing_github_copy(self):
        (self.hub / PA / f"{A}-ch-01.md").unlink()
        code, report = self.live()
        self.assertEqual(code, 1)
        self.assertIn("| Copy on GitHub | 3 of 4 | 0 | 1 |", report)

    def test_short_break_is_not_a_fault(self):
        self.trouble = {f"{PA}/ch-01/": (503, 2), f"{PB}/{B}-ch-02.txt": (429, 1)}
        code, report = self.live()
        self.assertEqual(code, 0, report)
        self.assertIn("2 addresses opened only after another try", report)
        self.assertIn("| Web page | 4 of 4 | 1 | 0 |", report)

    def test_long_break_is_reported(self):
        self.trouble = {f"{PA}/ch-01/": (503, 99)}
        code, report = self.live()
        self.assertEqual(code, 1)
        self.assertIn("503: GitHub had a problem", report)

    def test_blocked_network_says_nothing_about_the_website(self):
        for e in (urllib.error.URLError(OSError("Tunnel connection failed: 403 Forbidden")), urllib.error.HTTPError(self.address, 403, "Forbidden", {"Server": "proxy"}, None)):
            with mock.patch.object(livecheck, "open_once", side_effect=e):
                code, report = self.live()
            self.assertEqual(code, 2)
            self.assertIn("says nothing about the website", report)

    def test_no_network_at_all(self):
        with mock.patch.object(livecheck, "open_once", side_effect=urllib.error.URLError(TimeoutError())):
            self.assertEqual(self.live()[0], 2)

    def test_website_is_off_but_github_opens(self):
        shutil.rmtree(self.out)
        code, report = self.live()
        self.assertEqual(code, 1)
        self.assertIn("the problem is the website or its address", report)

    def test_very_large_library_is_sampled_and_says_so(self):
        code, report = self.live(books=1)
        self.assertEqual(code, 0, report)
        self.assertIn("1 of 2 books, 2 chapters", report)

    def test_address(self):
        self.assertEqual(library.site_address("", "Owner/Library"), "https://owner.github.io/Library/")
        self.assertEqual(library.site_address("", "Owner/owner.github.io"), "https://owner.github.io/")
        self.assertEqual(library.site_address("http://library.example.org", "a/b"), "https://library.example.org/")


class Independent(Server):
    """The live check must not believe what the website says about itself (findings of the independent review of V1.0.2)."""

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.org", *a], capture_output=True, text=True, check=True).stdout.strip()

    def publish(self, n, name="live"):
        """What the publishing run does: build the committed version and give it a name."""
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", f"version {n}")
        sha = self.git("rev-parse", "HEAD")
        self.online(self.root, sha, name)
        self.git("tag", f"published/{n}", sha)
        return sha

    def online(self, tree, sha, name="live"):
        shutil.rmtree(self.tmp / name, ignore_errors=True)
        s = build.Site(tree, self.tmp / name, self.address, REPO, sha, {}, "2026-12-26")
        s.build()

    def start(self):
        """A repository with history. GitHub copies are read from the named commit, as on the real raw address."""
        shutil.copytree(library.ROOT / "tools", self.root / "tools", ignore=shutil.ignore_patterns("tests", "__pycache__"))
        self.git("init", "-q", "-b", "main")
        before = livecheck.open_once

        def raw(url, only_size, timeout):
            m = re.match(rf"https://raw\.githubusercontent\.com/{REPO}/([0-9a-f]{{40}})/(.+)$", url)
            if not m:
                return before(url, only_size, timeout)
            r = subprocess.run(["git", "-C", str(self.root), "show", f"{m[1]}:{m[2]}"], capture_output=True)
            if r.returncode:
                raise urllib.error.HTTPError(url, 404, "", {"Server": "github.com"}, None)
            return livecheck.Answer(url, 200, "text/plain; charset=utf-8", r.stdout, len(r.stdout))
        p = mock.patch.object(livecheck, "open_once", raw)
        p.start()
        self.addCleanup(p.stop)
        return self.publish(1)

    def catalogue(self, change):
        f = self.out / "catalog.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        change(d["resources"])
        f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    def test_empty_catalogue_is_a_problem(self):            # finding 1
        self.catalogue(lambda r: r.clear())
        code, report = self.live()
        self.assertEqual(code, 1, report)
        self.assertIn(f"({A})", report)
        self.assertIn(f"({B})", report)
        self.assertNotIn("is correct", report)

    def test_completely_empty_website_is_a_problem(self):
        for n, d in (("catalog.json", {"resources": []}), ("index.json", {"subjects": [], "resources": []}), ("state.json", {"books": {}})):
            (self.out / n).write_text(json.dumps(d), encoding="utf-8")
        code, report = self.live()
        self.assertEqual(code, 1, report)
        self.assertIn(f"({A}) should be online but is missing", report)

    def test_missing_book(self):
        self.catalogue(lambda r: r.pop(0))
        code, report = self.live()
        self.assertEqual(code, 1, report)
        self.assertIn("does not list", report)

    def test_missing_chapter(self):
        self.catalogue(lambda r: r[0]["parts"].pop())
        code, report = self.live()
        self.assertEqual(code, 1, report)
        self.assertIn(f"-ch-02)", report)

    def test_chapter_missing_in_the_book_index_only(self):
        f = self.out / PA / "index.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        d["parts"].pop()
        f.write_text(json.dumps(d), encoding="utf-8")
        code, report = self.live()
        self.assertEqual(code, 1, report)
        self.assertIn(f"{PA}/index.json", report)

    def test_altered_text_with_the_same_isbn_and_page_marks(self):     # finding 2
        for rel, old, new in ((f"{PB}/{B}-ch-02.txt", "Words", "Wards"), (f"{PA}/ch-02/index.html", "Words", "Wards"), (f"{PA}/{A}-ch-01.md", "Words", "Wards")):
            f = self.out / rel
            keep = f.read_text(encoding="utf-8")
            head, _, tail = keep.rpartition(old)
            self.assertTrue(head, rel)
            f.write_text(head + new + tail, encoding="utf-8")
            code, report = self.live()
            f.write_text(keep, encoding="utf-8")
            self.assertEqual(code, 1, rel)
            self.assertIn("1 problem on the website", report)
            self.assertIn("is not the file that was checked" if rel.endswith(".md") else "has other words than the checked book on ", report)
        self.assertEqual(self.live()[0], 0)

    def test_altered_page_index_search_or_guide(self):
        for rel in ("index.html", "ai/index.html", "llms.txt", "index.json", "search/index.json", "science/index.html", f"{PA}/topics.json", "assets/app.js", "404.html"):
            f = self.out / rel
            keep = f.read_bytes()
            f.write_bytes(keep.replace(b"e", b"3", 1) if rel.endswith("js") else keep.replace(b"Science", b"Sciense", 1) if b"Science" in keep else keep + b"<!-- x -->")
            code, report = self.live()
            f.write_bytes(keep)
            self.assertEqual(code, 1, rel)

    def test_altered_picture_or_pdf_is_found_by_the_full_check(self):
        for rel in (f"{PA}/{A}-ch-01.pdf", f"{PA}/figures/{A}-ch-01-fig-01.jpg"):
            f = self.out / rel
            keep = f.read_bytes()
            f.write_bytes(keep[:-1] + bytes([keep[-1] ^ 1]))
            self.assertEqual(self.live(full=True)[0], 1, rel)
            f.write_bytes(keep)

    def test_website_of_an_older_library_without_history(self):
        f = self.out / "index.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        d.pop("library_version")
        f.write_text(json.dumps(d), encoding="utf-8")
        code, report = self.live()
        self.assertEqual(code, 1, report)
        self.assertIn("built with another version of the library (before 1.0.2)", report)

    def test_history_good_website(self):
        self.start()
        code, report = self.live(full=True)
        self.assertEqual(code, 0, report)
        self.assertIn("Compared with published/1", report)

    def test_old_website_was_not_replaced(self):
        first = self.start()
        withdrawals.set_version(self.root / "content" / PA, "1.0.1", "A correction.", "2027-01-02")
        sha = self.publish(2, name="elsewhere")             # recorded, but the public website still shows the first version
        code, report = self.live()
        self.assertEqual(code, 1, report)
        self.assertIn(f"still shows the version published/1 (commit {first[:7]}), not published/2", report)
        self.assertIn("is online in version 1.0.0, but version 1.0.1 was published", report)
        self.online(self.root, sha)
        self.assertEqual(self.live()[0], 0)

    def test_newer_files_that_are_not_published_yet_are_no_fault(self):
        self.start()
        withdrawals.set_version(self.root / "content" / PA, "1.0.1", "A correction.", "2027-01-02")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "not published")
        code, report = self.live()
        self.assertEqual(code, 0, report)
        self.assertIn(f"{A} version 1.0.1 is in the repository but not published yet", report)

    def test_going_back_is_no_fault(self):
        first = self.start()
        withdrawals.set_version(self.root / "content" / PA, "1.0.1", "A correction.", "2027-01-02")
        self.publish(2)
        withdrawals.go_back(self.root, "published/1", self.tmp / "back")
        self.online(self.tmp / "back", first)
        code, report = self.live()                          # the website changed, the record is not saved yet
        self.assertEqual(code, 1, report)
        self.git("tag", "published/3", first)
        code, report = self.live()
        self.assertEqual(code, 0, report)
        self.assertIn("Compared with published/3", report)

    def test_withdrawal(self):
        self.start()
        withdrawals.withdraw(self.root, B, "The permission ended.", "2027-01-02")
        code, report = self.live()                          # written down, but the website was not published again
        self.assertEqual(code, 1, report)
        self.assertIn(f"{B} is online although it was withdrawn", report)
        self.publish(2)
        code, report = self.live()
        self.assertEqual(code, 0, report)
        self.assertIn("1 of 1 book", report)
        f = self.out / PB / f"{B}-ch-01.txt"                # one file stayed behind
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("old", encoding="utf-8")
        code, report = self.live()
        self.assertEqual(code, 1, report)
        self.assertIn("opens although this book or chapter was withdrawn", report)

    def test_withdrawn_chapter_and_going_back_over_it(self):
        first = self.start()
        withdrawals.withdraw(self.root, f"{A}-ch-02", "A mistake in the chapter.", "2027-01-02")
        self.assertEqual(self.live()[0], 1)
        self.publish(2)
        self.assertEqual(self.live()[0], 0, self.live()[1])
        withdrawals.go_back(self.root, "published/1", self.tmp / "back")
        self.online(self.tmp / "back", first)
        self.git("tag", "published/3", first)
        code, report = self.live()
        self.assertEqual(code, 0, report)

    def test_download_of_another_version(self):
        f = self.out / PA / "index.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        for version, code in (("1.0.0", 0), ("0.9.0", 1)):
            u = f"https://github.com/{REPO}/releases/download/{A}-v{version}/{A}-v{version}.zip"
            d["downloads"] = {"zip": u}
            f.write_text(json.dumps(d), encoding="utf-8")
            real = livecheck.open_once
            with mock.patch.object(livecheck, "open_once", lambda url, only, t: livecheck.Answer(url, 200) if url == u else real(url, only, t)):
                got, report = self.live()
            self.assertEqual(got, code, report)
        self.assertIn("is not a download of", report)


if __name__ == "__main__":
    unittest.main()
