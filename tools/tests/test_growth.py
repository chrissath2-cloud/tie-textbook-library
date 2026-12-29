"""Tests for a library that grows: other subjects, standards, mediums, languages and kinds of resources, and more than one website.

  python -m unittest discover -s tools/tests
"""
import io
import json
import re
import shutil
import sys
import tokenize
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_library as base  # noqa: E402
from test_library import A, SITE, add_book, edit, sha  # noqa: E402
import build  # noqa: E402
import library  # noqa: E402
import update  # noqa: E402
import validate  # noqa: E402
from onboarding import delivery  # noqa: E402


class Growth(base.Base):
    def site(self, root=None, name="site"):
        s = build.Site(root or self.root, self.tmp / name, SITE, "owner/library", "0" * 40, {}, "2027-01-02")
        s.build()
        self.assertEqual(build.check_links(self.tmp / name, SITE)[1], [])
        return self.tmp / name

    def errors(self):
        r, _ = validate.run(self.root)
        return r.errors

    def language(self, bid, code, words):
        """Give a made-up book another language"""
        f = self.root / "content" / library.expected_path(bid)
        for p in f.glob("*.md"):
            p.write_text(p.read_text(encoding="utf-8").replace('language: "en"', f'language: "{code}"').replace("Some more plain words to read.", words), encoding="utf-8", newline="\n")

        def fix(d):
            d["identity"]["language"] = code
            for p in d["parts"]:
                raw = (f / p["files"]["markdown"]["name"]).read_bytes()
                p["files"]["markdown"].update(bytes=len(raw), sha256=sha(raw))
        edit(f, fix)
        return f

    def test_every_kind_of_resource_and_level(self):
        for n, i in enumerate(("mathematics-std-01-em-pb-2025", "mathematics-std-07-km-tg-2026", "kiswahili-pre-primary-both-syl-2024", "geography-environment-std-03-07-em-ref-atlas-2024", "geography-environment-std-03-07-em-ref-map-skills-2024", "arts-sports-std-06-km-pb-nd", "historia-ya-tanzania-na-maadili-std-05-both-pb-2025-e2"), 10):
            m = library.ID_RE.match(i)
            self.assertTrue(m, i)
            add_book(self.root, i, n)
        self.assertEqual(library.expected_path("geography-environment-std-03-07-em-ref-map-skills-2024"), "geography-environment/em/std-03-07/ref-map-skills-2024")
        self.assertEqual(self.errors(), [])
        out = self.site()
        home = (out / "index.html").read_text(encoding="utf-8")
        for words in ("Mathematics / Hisabati", "Pre-primary", "Standard Three to Seven", "Standard One", "In the library now: 9 books, 18 chapters, 45 pages, 18 figures."):
            self.assertIn(words, home)
        level = json.loads((out / "geography-environment/em/std-03-07/index.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(level["current"]), ["ref-atlas", "ref-map-skills"])
        self.assertTrue((out / "latest/geography-environment-std-03-07-em-ref-atlas/index.html").is_file())

    def test_historia_keeps_its_official_name(self):
        """Decision of the owner: this subject has its Kiswahili name everywhere, in every medium. See docs/ONBOARDING-PROTOCOL.md, “Fixed names”."""
        key, name = "historia-ya-tanzania-na-maadili", "Historia ya Tanzania na Maadili"
        real = Path(__file__).resolve().parents[2]
        subjects = json.loads((real / "taxonomy.json").read_text(encoding="utf-8"))["subjects"]
        self.assertEqual(subjects[key], {"en": name, "sw": name})
        used = list(subjects) + list(json.loads((real / "ledger/identifiers.json").read_text(encoding="utf-8"))["identifiers"])
        self.assertEqual([i for i in used if i.startswith("history")], [])
        for f in (real / "content").rglob("book.json"):
            d = json.loads(f.read_text(encoding="utf-8"))
            if name.lower() in d["identity"]["title"].lower():
                self.assertTrue(d["id"].startswith(key + "-"), d["id"])
        for n, level in enumerate(("std-05", "std-06"), 12):
            add_book(self.root, f"{key}-{level}-both-pb-2025", n)
        self.assertEqual(self.errors(), [])
        out = self.site()
        self.assertIn(name, (out / "index.html").read_text(encoding="utf-8"))
        self.assertIn(f"<h1>{name}</h1>", (out / key / "index.html").read_text(encoding="utf-8"))

    def test_common_subjects_are_for_all_schools(self):
        """Decision of the owner: English, Kiswahili and Historia have no medium categories."""
        real = Path(__file__).resolve().parents[2]
        tax = json.loads((real / "taxonomy.json").read_text(encoding="utf-8"))
        self.assertEqual(tax["common_subjects"], ["english", "kiswahili", "historia-ya-tanzania-na-maadili"])
        self.assertEqual(tax["subjects"]["english"], {"en": "English", "sw": "English"})
        self.assertEqual(tax["legacy_ids"], ["english-std-04-em-pb-2024"])
        for f in (real / "content").rglob("book.json"):
            d = json.loads(f.read_text(encoding="utf-8"))
            if d["identity"]["subject"] in tax["common_subjects"]:
                self.assertEqual(d["identity"]["medium"], "both", d["id"])
                for p in d["parts"]:
                    head = (f.parent / p["files"]["markdown"]["name"]).read_text(encoding="utf-8").partition("\n---\n")[0]
                    self.assertIn('medium: "both"', head, p["id"])

    def test_a_medium_on_a_new_common_book_is_refused(self):
        add_book(self.root, "english-std-06-em-pb-2025", 14)
        self.assertTrue(any("common to all schools" in e for e in self.errors()))

    def test_old_medium_addresses_of_a_common_book_stay(self):
        f = add_book(self.root, "english-std-04-em-pb-2024", 15)
        d = json.loads((f / "book.json").read_text(encoding="utf-8"))
        d["identity"]["medium"] = "both"
        (f / "book.json").write_text(json.dumps(d), encoding="utf-8")
        self.assertFalse(any("medium" in e or "common" in e for e in self.errors()))
        out = self.site()
        for p in ("english/em", "english/em/std-04", "english/both", "english/both/std-04", "english/em/std-04/pb-2024"):
            self.assertTrue((out / p / "index.html").is_file(), p)
        old = json.loads((out / "english/em/std-04/index.json").read_text(encoding="utf-8"))
        self.assertEqual(old["moved_to"], SITE + "english/both/std-04/index.json")
        record = json.loads((out / "catalog.json").read_text(encoding="utf-8"))["resources"]
        mine = next(x for x in record if x["id"] == "english-std-04-em-pb-2024")
        self.assertEqual((mine["medium"], mine["medium_name"]), ("both", "All schools"))

    def test_only_a_reclassification_may_touch_a_published_book(self):
        from onboarding.delivery import only_reclassified
        f = add_book(self.root, "english-std-06-both-pb-2025", 16)
        kept = self.root.parent / (self.root.name + "-before")        # package() compares two separate folders
        shutil.copytree(self.root, kept)
        self.addCleanup(shutil.rmtree, kept)
        load = lambda root=self.root: next(b for b in library.discover(root) if b.id == "english-std-06-both-pb-2025")
        before = load(kept)
        d = json.loads((f / "book.json").read_text(encoding="utf-8"))
        before.data["identity"]["medium"] = "em"
        self.assertTrue(only_reclassified(before, load()))
        md = f / d["parts"][0]["files"]["markdown"]["name"]
        md.write_text(md.read_text(encoding="utf-8") + "\nOne added line.\n", encoding="utf-8", newline="\n")
        self.assertFalse(only_reclassified(before, load()))

    def test_two_current_editions_are_still_refused(self):
        add_book(self.root, "science-std-05-em-pb-2027", 10)
        self.assertTrue(any("both marked as the current edition" in e for e in self.errors()))

    def test_unknown_kind_or_level_is_refused(self):
        for i in ("science-std-05-em-zz-2027", "science-form-01-em-pb-2027"):
            f = add_book(self.root, i, 11)
            self.assertTrue(any("is not in taxonomy.json" in e for e in self.errors()), i)
            shutil.rmtree(f)

    def test_other_languages(self):
        fr, ar, zh = "french-std-05-em-pb-2025", "arabic-std-05-em-pb-2025", "chinese-std-05-em-pb-2025"
        for n, (i, code, words) in enumerate(((fr, "fr", "Les élèves écoutent le maître."), (ar, "ar", "يقرأ التلاميذ الكتاب في المدرسة."), (zh, "zh", "学生在学校读书。")), 20):
            add_book(self.root, i, n)
            self.language(i, code, words)
        self.assertEqual(self.errors(), [])
        out = self.site()
        page = lambda i: (out / library.expected_path(i) / "ch-01/index.html").read_text(encoding="utf-8")
        self.assertIn('<article class="sheet" lang="fr">', page(fr))
        self.assertIn('<article class="sheet" lang="ar" dir="rtl">', page(ar))
        self.assertIn('<article class="sheet" lang="en">', page(A))
        self.assertIn("<dd>Arabic</dd>", (out / library.expected_path(ar) / "index.html").read_text(encoding="utf-8"))
        words = lambda f: json.loads((out / "search/w" / f).read_text(encoding="utf-8"))
        self.assertIn("eleves", words("el.json"))
        self.assertIn("المدرسة", words("u0627.json"))
        self.assertIn("学", words("u5b66.json"))

    def test_a_number_that_the_book_itself_skips(self):
        f = add_book(self.root, "mathematics-std-05-em-pb-2025", 12, chapters=((1, 2), (4, 6)))
        self.assertTrue(any("missing: 3" in e for e in self.errors()))
        edit(f, lambda d: d["quality"].update(numbers_not_used=[{"printed": "3", "reason": "The book goes from page 2 to page 4. The text runs on."}]))
        self.assertEqual(self.errors(), [])
        edit(f, lambda d: d["quality"].update(numbers_not_used=[{"printed": "3", "reason": "no"}]))
        self.assertTrue(self.errors())
        edit(f, lambda d: d["quality"].update(numbers_not_used=[{"printed": n, "reason": "The book goes from page 2 to page 4. The text runs on."} for n in ("2", "3")]))
        self.assertTrue(self.errors())

    def test_upload_guide_names_one_number_of_files(self):
        new = self.copy("new")
        add_book(new, "mathematics-std-05-em-pb-2025", 12)
        update.make(self.root, new, "2027-01-mathematics", "Adds Mathematics", self.tmp / "u.zip", "2027-01-02")
        with zipfile.ZipFile(self.tmp / "u.zip") as z:
            n = sum(x.startswith("UPLOAD-THESE/") for x in z.namelist())
            how = z.read("HOW-TO-UPLOAD.txt").decode()
        self.assertEqual({int(x) for x in re.findall(r"(\d+) files?\b", how)}, {n})
        self.assertIn(f"{n - 1} new or changed, and the record of this update", how)

    def test_more_than_one_website(self):
        with mock.patch.object(delivery, "ROOT", self.root), mock.patch.object(delivery, "main_address", lambda f: SITE):
            shelf = delivery.new_shelf(self.tmp / "shelf", "Athanas Inspires AI Textbook Library, second shelf")
        self.assertFalse((shelf / "updates").exists())
        r, books = validate.run(shelf)
        self.assertEqual((r.errors, books), ([], []))
        out = self.site(shelf, "second")
        self.assertIn(f'<a href="{SITE}">', (out / "index.html").read_text(encoding="utf-8"))
        self.assertIn("No books yet.", (out / "index.html").read_text(encoding="utf-8"))
        # the first website names the second one; every address that it had before stays
        before = {p.relative_to(self.tmp / "one").as_posix() for p in self.site(name="one").rglob("*") if p.is_file()}
        lib = json.loads((self.root / "library.json").read_text(encoding="utf-8"))
        lib["shelves"] = [{"name": "Second shelf", "holds": "Mathematics, all standards", "url": "https://owner.github.io/shelf-2"}]
        (self.root / "library.json").write_text(json.dumps(lib), encoding="utf-8")
        self.assertEqual(self.errors(), [])
        out = self.site(name="two")
        self.assertEqual({p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}, before)
        read = lambda p: (out / p).read_text(encoding="utf-8")
        self.assertIn('<a href="https://owner.github.io/shelf-2/">Second shelf</a>: Mathematics, all standards', read("index.html"))
        self.assertEqual(json.loads(read("index.json"))["other_shelves"][0]["index"], "https://owner.github.io/shelf-2/index.json")
        self.assertIn("https://owner.github.io/shelf-2/index.json", read("llms.txt"))
        self.assertIn("Other books of the same library, Second shelf", read("index.html"))

    def test_a_book_of_another_publisher_shows_its_own_permission(self):
        f = add_book(self.root, "geography-environment-std-06-em-ref-atlas-2024", 13)
        for p in f.glob("*.md"):
            p.write_text(p.read_text(encoding="utf-8").replace("not TIE text", "not the publisher’s text"), encoding="utf-8", newline="\n")

        def fix(d):
            d["identity"]["publisher"] = "Example Maps Ltd"
            d["rights"]["permission"] = "Shared with the written permission of Example Maps Ltd of 3 May 2027."
            for p in d["parts"]:
                raw = (f / p["files"]["markdown"]["name"]).read_bytes()
                p["files"]["markdown"].update(bytes=len(raw), sha256=sha(raw))
        edit(f, fix)
        edit(self.root / "content" / library.expected_path(A), lambda d: d["identity"].update(publisher="Tanzania Institute of Education"))
        self.assertEqual(self.errors(), [])
        out = self.site()
        read = lambda i, p="": (out / library.expected_path(i) / p / "index.html").read_text(encoding="utf-8")
        for page in (read("geography-environment-std-06-em-ref-atlas-2024"), read("geography-environment-std-06-em-ref-atlas-2024", "ch-01")):
            self.assertIn("written permission of Example Maps Ltd", page)
            self.assertNotIn("permission of the Tanzania Institute of Education", page)
            self.assertIn("are not the publisher’s text.", page)
        self.assertIn("permission of the Tanzania Institute of Education", read(A))
        self.assertIn("are not TIE text.", read(A))

    def test_no_subject_or_standard_is_written_into_the_code(self):
        for p in [*(library.ROOT / "tools").glob("*.py"), *(library.ROOT / "tools/onboarding").glob("*.py"), *(library.ROOT / "site").glob("*.js"), *(library.ROOT / ".github/workflows").glob("*.yml")]:
            code = p.read_text(encoding="utf-8")
            if p.suffix == ".py":                           # without comments and explanations
                code = "\n".join(x.string for x in tokenize.generate_tokens(io.StringIO(code).readline) if x.type != tokenize.COMMENT and not x.string.startswith('"""'))
            else:
                code = re.sub(r"(?m)^\s*(#|//).*$", "", re.sub(r"/\*.*?\*/", "", code, flags=re.S))
            self.assertGreater(len(code), 200 if p.name != "__init__.py" else 0, p.name)
            self.assertIsNone(re.search(r"science|sayansi|std-0[34]|standard (three|four)", code, re.I), p.name)


if __name__ == "__main__":
    unittest.main()
