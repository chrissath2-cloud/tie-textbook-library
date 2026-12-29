"""Tests for the library tools, run on a small made-up library in a temporary folder.

  python -m unittest discover -s tools/tests
"""
import base64
import contextlib
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import build  # noqa: E402
import library  # noqa: E402
import package  # noqa: E402
import update  # noqa: E402
import validate  # noqa: E402
import withdrawals  # noqa: E402

REPO = HERE.parent.parent
JPEG = base64.b64decode("/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=")
sha = lambda b: hashlib.sha256(b).hexdigest()


def isbn(n):
    d = f"97899{n:07d}"
    c = (10 - sum(int(x) * (1 if i % 2 == 0 else 3) for i, x in enumerate(d)) % 10) % 10
    return f"{d[:3]}-{d[3:7]}-{d[7:10]}-{d[10:]}-{c}"


def pdf(part_id, pages):
    kids = " ".join(f"{i + 3} 0 R" for i in range(pages))
    body = f"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n2 0 obj << /Type /Pages /Count {pages} /Kids [{kids}] >> endobj\n"
    body += "".join(f"{i + 3} 0 obj << /Type /Page /Parent 2 0 R >> endobj\n" for i in range(pages))
    return (body + f"% {part_id}\ntrailer << /Root 1 0 R >>\n%%EOF\n").encode()


def add_book(root, bid, number=1, version="1.0.0", status="verified", title=None, words="", chapters=((1, 2), (3, 5)), history=None, **extra):
    """Write a complete small book and register it."""
    root = Path(root)
    m = library.ID_RE.match(bid)
    folder = root / "content" / library.expected_path(bid)
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    title = title or f"Book {bid}"
    num = isbn(number)
    parts, pack, figs = [], io.BytesIO(), 0
    with zipfile.ZipFile(pack, "w") as z:
        for n, (a, b) in enumerate(chapters, 1):
            pid = f"{bid}-ch-{n:02d}"
            fig = f"{pid}-fig-01.jpg"
            jpg = JPEG + f"{pid}{version}".encode()
            z.writestr(fig, jpg)
            figs += 1
            meta = {"id": pid, "textbook_id": bid, "isbn": num, "resource_version": version, "status": "verified", "language": "en"}
            md = "---\n" + "\n".join(f"{k}: {json.dumps(v)}" for k, v in meta.items()) + f"\n---\n\n# Chapter {n}: Topic {n}\n\n"
            for i, p in enumerate(range(a, b + 1)):
                md += f"**[Page {p} | PDF page {i + 1} | source PDF page {p}]**\n\n## Heading {p}\n\nWords on page {p} of the {bid} book. {words} {'Some more plain words to read. ' * 6}\n\n"
                if i == 0:
                    md += f"**Figure 1:** A picture\n\n![Figure 1: A picture](figures/{fig})\n\n> **[Added by the library, not TIE text]** Picture description: a test.\n\n"
            raw, doc = md.encode(), pdf(pid, b - a + 1)
            (folder / f"{pid}.md").write_bytes(raw)
            (folder / f"{pid}.pdf").write_bytes(doc)
            parts.append({"id": pid, "kind": "chapter", "number": n, "label": f"Chapter {n}", "title": f"Topic {n}", "status": "verified", "printed_pages": [str(a), str(b)],
                          "pages": [{"printed": str(p), "pdf": i + 1, "source": p} for i, p in enumerate(range(a, b + 1))], "words": 50, "citation": f"{title}, chapter {n}.",
                          "files": {"markdown": {"name": f"{pid}.md", "bytes": len(raw), "sha256": sha(raw)}, "pdf": {"name": f"{pid}.pdf", "bytes": len(doc), "sha256": sha(doc)}},
                          "topics": [{"kind": "topic", "level": 1, "title": f"Heading {a}", "page": str(a)}],
                          "figures": [{"number": "1", "caption": "A picture", "page": str(a), "file": fig, "sha256": sha(jpg), "width": 1, "height": 1, "printed_words": [], "description": "a test"}], "notes": []})
    pack = pack.getvalue()
    (folder / f"{bid}-figures.zip").write_bytes(pack)
    total = sum(b - a + 1 for a, b in chapters)
    year = None if m["year"] == "nd" else int(m["year"])
    data = {"schema": "ai-textbook-library/book/1", "id": bid, "status": status, "version": version, "processed": "2026-12-25",
            "identity": {"title": title, "subject": m["subject"], "subject_name": m["subject"].title(), "medium": m["medium"], "language": "en", "level": m["level"], "level_name": m["level"],
                         "resource_type": m["type"], "resource_type_name": "Pupil’s Book", "publisher": "Test publisher", "year": year, "publication": f"Published {year}", "edition": extra.pop("edition", None), "isbn": num},
            "rights": {"notice": "© Test publisher", "holder": "Test publisher", "public_hosting": True, "ai_readable": True}, "citation": f"Test publisher. {title}. ISBN {num}.",
            "source": {"files": [{"name": "x.pdf"}]}, "page_count": total, "complete": True, "figures_pack": {"name": f"{bid}-figures.zip", "files": figs, "bytes": len(pack), "sha256": sha(pack)},
            "parts": parts, "quality": {"pages_checked": total, "open_issues": 0, "limitations": []}, "supersedes": None, "superseded_by": None,
            "history": history or [{"version": version, "date": "2026-12-25", "summary": "First version."}]}
    data.update(extra)
    save(folder, data)
    led = json.loads((root / "ledger/identifiers.json").read_text())
    led["identifiers"].setdefault(bid, {"isbn": num, "year": year, "edition": data["identity"]["edition"], "added": "2026-12-25"})
    (root / "ledger/identifiers.json").write_text(json.dumps(led))
    return folder


def save(folder, data):
    (Path(folder) / "book.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def edit(folder, fn):
    d = json.loads((Path(folder) / "book.json").read_text(encoding="utf-8"))
    fn(d)
    save(folder, d)


A, B, C = "science-std-05-em-pb-2025", "science-std-05-km-pb-2025", "mathematics-std-05-em-pb-2025"
SITE = "https://example.org/library/"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.new("a")

    def new(self, name):
        root = self.tmp / name
        root.mkdir()
        for x in ("library.json", "taxonomy.json"):
            shutil.copy(REPO / x, root / x)
        lib = json.loads((root / "library.json").read_text(encoding="utf-8"))
        lib["base_url"] = ""
        (root / "library.json").write_text(json.dumps(lib), encoding="utf-8")
        for x in ("schemas", "site"):
            shutil.copytree(REPO / x, root / x)
        (root / "content").mkdir()
        (root / "ledger").mkdir()
        (root / "ledger/identifiers.json").write_text('{"identifiers": {}}')
        (root / "ledger/withdrawals.json").write_text('{"withdrawals": []}')
        add_book(root, A, 1)
        add_book(root, B, 2)
        return root

    def copy(self, name="b"):
        t = self.tmp / name
        shutil.copytree(self.root, t)
        return t

    def errors(self, root=None, **k):
        return validate.run(root or self.root, **k)[0].errors

    def assertProblem(self, words, root=None, **k):
        e = self.errors(root, **k)
        self.assertTrue(any(words in x for x in e), f"expected “{words}” in {e}")

    def site(self, root=None, base=SITE, **k):
        out = self.tmp / f"site{len(list(self.tmp.glob('site*')))}"
        s = build.Site(root or self.root, out, base, date="2026-12-25", **k)
        s.build()
        n, bad = build.check_links(out, base)
        self.assertEqual(bad, [])
        self.assertGreater(n, 50)
        return out


class Checks(Base):
    def test_good_library_passes(self):
        self.assertEqual(self.errors(), [])

    def test_missing_file_after_partial_upload(self):
        (self.root / "content/science/em/std-05/pb-2025" / f"{A}-ch-02.pdf").unlink()
        self.assertProblem("is missing. Upload it again.")

    def test_changed_file(self):
        p = self.root / "content/science/em/std-05/pb-2025" / f"{A}-ch-01.md"
        p.write_bytes(p.read_bytes() + b"x")
        self.assertProblem("is not the file that was checked")

    def test_damaged_figures_pack(self):
        p = self.root / "content/science/em/std-05/pb-2025" / f"{A}-figures.zip"
        p.write_bytes(p.read_bytes()[:-5])
        self.assertProblem("figures.zip is not the file that was checked")

    def test_draft_and_incomplete_are_refused(self):
        for s in ("draft", "incomplete"):
            f = add_book(self.root, A, 1, status=s)
            self.assertProblem("must stay outside it")
            self.assertFalse((self.site() / "science/em").exists())
        edit(f, lambda d: d.update(status="verified", complete=False))
        self.assertProblem("is not complete")

    def test_unverified_chapter_is_refused(self):
        edit(self.root / "content/science/em/std-05/pb-2025", lambda d: d["parts"][0].update(status="draft"))
        self.assertProblem("only verified chapters")

    def test_missing_page_is_found(self):
        add_book(self.root, A, 1, chapters=((1, 2), (4, 6)))
        self.assertProblem("(missing: 3)")

    def test_private_and_stray_files(self):
        (self.root / "content/science/em/std-05/pb-2025/notes.txt").write_text("x")
        self.assertProblem("does not list: notes.txt")
        (self.root / "PRIVATE-evidence.zip").write_bytes(b"x")
        self.assertProblem("should not be in a public repository")
        (self.root / "content/loose.pdf").write_bytes(b"x")
        self.assertProblem("is not inside a book folder")

    def test_rights_must_allow_hosting(self):
        edit(self.root / "content/science/em/std-05/pb-2025", lambda d: d["rights"].update(public_hosting=False))
        self.assertProblem("rights record does not allow")

    def test_wrong_isbn(self):
        edit(self.root / "content/science/em/std-05/pb-2025", lambda d: d["identity"].update(isbn="978-9900-000-01-9"))
        self.assertProblem("is not valid")

    def test_same_book_twice(self):
        src = self.root / "content/science/em/std-05/pb-2025"
        shutil.copytree(src, self.root / "content/science/em/std-05/pb-2025-e2")
        self.assertProblem("is used twice")

    def test_two_editions_in_one_year(self):
        # the same identifier cannot be given to another edition
        before = self.copy("before")
        add_book(self.root, A, 9, version="1.1.0", edition="Second edition")
        self.assertProblem("A different edition needs its own identifier")
        # with its own identifier it is accepted once the older one is marked as superseded
        shutil.rmtree(self.root)
        shutil.copytree(before, self.root)
        add_book(self.root, A + "-e2", 9, edition="Second edition", supersedes=A)
        self.assertProblem("both marked as the current edition")
        edit(self.root / "content/science/em/std-05/pb-2025", lambda d: d.update(status="superseded", superseded_by=A + "-e2", version="1.0.1", history=[{"version": "1.0.1", "date": "2026-12-26", "summary": "Superseded."}] + d["history"]))
        for n in (1, 2):  # the Markdown carries the version, so the files follow
            f = self.root / "content/science/em/std-05/pb-2025"
            p = f / f"{A}-ch-0{n}.md"
            raw = p.read_bytes().replace(b'"1.0.0"', b'"1.0.1"')
            p.write_bytes(raw)
            edit(f, lambda d: d["parts"][n - 1]["files"]["markdown"].update(sha256=sha(raw), bytes=len(raw)))
        self.assertEqual(self.errors(baseline=before), [])
        out = self.site()
        self.assertIn("A newer edition is available", (out / "science/em/std-05/pb-2025/index.html").read_text(encoding="utf-8"))
        cur = json.loads((out / "latest/science-std-05-em-pb/index.json").read_text(encoding="utf-8"))
        self.assertEqual(cur["id"], A + "-e2")

    def test_one_isbn_for_two_books(self):
        add_book(self.root, C, 1)
        self.assertProblem("registered for more than one identifier")

    def test_same_pdf_in_two_books(self):
        f = add_book(self.root, C, 3)
        other = self.root / "content/science/em/std-05/pb-2025" / f"{A}-ch-01.pdf"
        raw = other.read_bytes()
        (f / f"{C}-ch-01.pdf").write_bytes(raw)
        edit(f, lambda d: d["parts"][0]["files"]["pdf"].update(sha256=sha(raw), bytes=len(raw)))
        self.assertProblem("is the same file as")
        self.assertProblem("wrong PDF for this chapter")

    def test_page_marks_must_match(self):
        f = self.root / "content/science/em/std-05/pb-2025"
        p = f / f"{A}-ch-01.md"
        raw = p.read_bytes().replace(b"[Page 2 |", b"[Page 7 |")
        p.write_bytes(raw)
        edit(f, lambda d: d["parts"][0]["files"]["markdown"].update(sha256=sha(raw), bytes=len(raw)))
        self.assertProblem("page marks in the Markdown do not match")

    def test_unmarked_picture_description(self):
        f = self.root / "content/science/em/std-05/pb-2025"
        p = f / f"{A}-ch-01.md"
        raw = p.read_bytes().replace(b"**[Added by the library, not TIE text]** ", b"")
        p.write_bytes(raw)
        edit(f, lambda d: d["parts"][0]["files"]["markdown"].update(sha256=sha(raw), bytes=len(raw)))
        self.assertProblem("not marked as added by the library")


class Protection(Base):
    def test_change_without_new_version(self):
        old = self.copy("old")
        add_book(self.root, A, 1, words="A corrected word.")
        self.assertProblem("the version did not go up", baseline=old)
        add_book(self.root, A, 1, version="1.0.1", words="A corrected word.")
        self.assertProblem("no longer mentions the published version", baseline=old)
        add_book(self.root, A, 1, version="1.0.1", words="A corrected word.", history=[{"version": "1.0.1", "date": "2026-12-26", "summary": "Corrected a word."}, {"version": "1.0.0", "date": "2026-12-25", "summary": "First version."}])
        self.assertEqual(self.errors(baseline=old), [])

    def test_deleted_book(self):
        old = self.copy("old")
        shutil.rmtree(self.root / "content/science/km")
        self.assertProblem("is published now but is missing here", baseline=old)
        (self.root / "ledger/withdrawals.json").write_text(json.dumps({"withdrawals": [{"id": B, "date": "2027-01-01", "reason": "test"}]}))
        self.assertEqual(self.errors(baseline=old), [])

    def test_deleted_chapter(self):
        old = self.copy("old")
        add_book(self.root, A, 1, version="1.1.0", chapters=((1, 2),), history=[{"version": "1.1.0", "date": "2026-12-26", "summary": "Shorter."}, {"version": "1.0.0", "date": "2026-12-25", "summary": "First version."}])
        self.assertProblem("ch-02: is published now but is missing", baseline=old)

    def test_ledger_is_permanent(self):
        old = self.copy("old")
        led = json.loads((self.root / "ledger/identifiers.json").read_text())
        del led["identifiers"][B]
        (self.root / "ledger/identifiers.json").write_text(json.dumps(led))
        self.assertProblem("Identifiers are never removed", baseline=old)

    def test_first_publication_and_lost_record(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        with mock.patch.object(validate, "live_site_exists", return_value=False):
            self.assertEqual(self.errors(baseline_git=True, live_url=SITE), [])
        with mock.patch.object(validate, "live_site_exists", return_value=True):
            self.assertProblem("already online", baseline_git=True, live_url=SITE)
        with mock.patch.object(validate, "live_site_exists", side_effect=OSError("no answer")):
            self.assertProblem("could not check what is online", baseline_git=True, live_url=SITE)


class Updates(Base):
    def unpack(self, zip_path, target, only=None):
        with zipfile.ZipFile(zip_path) as z:
            for n in z.namelist():
                if n.startswith("UPLOAD-THESE/") and (only is None or only(n)):
                    p = Path(target) / n[len("UPLOAD-THESE/"):]
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(z.read(n))

    def test_new_subject_arrives_as_a_small_package(self):
        new = self.copy("new")
        add_book(new, C, 3)
        man = update.make(self.root, new, "2027-01-mathematics-v", "Adds Mathematics Standard Five", self.tmp / "u.zip")
        self.assertEqual(man["adds"], [C])
        self.assertTrue(all(f["path"].startswith(("content/mathematics/", "ledger/")) for f in man["files"]))
        old = self.copy("old")
        self.unpack(self.tmp / "u.zip", self.root)
        self.assertEqual(self.errors(baseline=old), [])
        out = self.site()
        home = (out / "index.html").read_text(encoding="utf-8")
        self.assertIn("mathematics/em/std-05/pb-2025/", home)
        self.assertIn("Mathematics", home)
        self.assertTrue((out / "mathematics/index.json").is_file())
        self.assertIn(C, (out / "catalog.json").read_text(encoding="utf-8"))
        for x in (A, B):  # books that did not change keep every byte
            rel = library.expected_path(x)
            for f in (old / "content" / rel).iterdir():
                self.assertEqual(f.read_bytes(), (self.root / "content" / rel / f.name).read_bytes())

    def test_unfinished_upload(self):
        new = self.copy("new")
        add_book(new, C, 3)
        update.make(self.root, new, "2027-01-maths", "Adds Mathematics", self.tmp / "u.zip")
        self.unpack(self.tmp / "u.zip", self.root, only=lambda n: not n.endswith("ch-02.pdf"))
        self.assertProblem("the upload is not complete")

    def test_package_made_for_an_older_library(self):
        old = self.copy("old")
        new = self.copy("new")
        h = [{"version": "1.0.0", "date": "2026-12-25", "summary": "First version."}]
        add_book(new, A, 1, version="1.2.0", words="From the late package.", history=[{"version": "1.2.0", "date": "2026-12-27", "summary": "Late change."}] + h)
        update.make(old, new, "late-package", "Changes book A", self.tmp / "u.zip")
        # meanwhile another correction was published
        add_book(self.root, A, 1, version="1.1.0", words="Another correction.", history=[{"version": "1.1.0", "date": "2026-12-26", "summary": "Another change."}] + h)
        online = self.copy("online")
        self.unpack(self.tmp / "u.zip", self.root)
        self.assertProblem("made for another version", baseline=online)

    def two_packages(self):
        """two packages, one after the other; both change the list of identifiers"""
        for n, bid in enumerate((C, C.replace("mathematics", "geography")), 1):
            new = self.copy(f"new{n}")
            add_book(new, bid, 3 + n)
            (new / "docs").mkdir(exist_ok=True)
            (new / "docs/NEWS.md").write_text(f"package {n}")
            update.make(self.root, new, f"2027-0{n}-package", "Adds a book", self.tmp / f"u{n}.zip", date=f"2027-0{n}-01")
            self.unpack(self.tmp / f"u{n}.zip", self.root)
            yield n

    def test_finished_packages_do_not_block_going_back_and_forward(self):
        git = lambda *a: subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.org", *a], check=True, capture_output=True)
        git("init", "-q")
        def publish(n):
            self.assertEqual(self.errors(baseline_git=True), [])
            git("add", "-A"); git("commit", "-qm", str(n)); git("tag", f"published/{n}")
        publish(1)
        for n in self.two_packages():
            publish(n + 1)
        (self.root / "docs/NEWS.md").write_text("changed by hand after the packages")
        publish(4)
        git("tag", "published/5", "published/1")            # the website went back to the first version
        self.assertEqual(self.errors(baseline_git=True), [])

    def test_finished_packages_do_not_block_a_new_repository(self):
        list(self.two_packages())
        self.assertEqual(self.errors(), [])
        withdrawals.withdraw(self.root, C, "Asked for by the publisher")   # changes a file that a package may hold too
        self.assertEqual(self.errors(), [])
        (self.root / "content" / library.expected_path(C.replace("mathematics", "geography")) / "book.json").unlink()
        self.assertProblem("the upload is not complete")

    def test_bad_work_cannot_become_a_package(self):
        new = self.copy("new")
        shutil.rmtree(new / "content/science/km")
        with self.assertRaises(SystemExit):
            update.make(self.root, new, "oops", "Deletes a book", self.tmp / "u.zip")


class Recovery(Base):
    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.org", *a], check=True, capture_output=True, text=True).stdout

    def commit(self, text, tag=None):
        self.git("add", "-A")
        self.git("commit", "-qm", text)
        if tag:
            self.git("tag", tag)

    def test_go_back_and_continue(self):
        h = [{"version": "1.0.0", "date": "2026-12-25", "summary": "First version."}]
        self.git("init", "-q")
        self.commit("first", "published/1")
        good = library.state(self.root)
        before = {p.relative_to(o).as_posix(): p.read_bytes() for o in [self.site()] for p in o.rglob("*") if p.is_file()}
        # a mistake is published
        add_book(self.root, A, 1, version="1.1.0", words="A mistake.", history=[{"version": "1.1.0", "date": "2026-12-26", "summary": "A mistake."}] + h)
        self.assertEqual(self.errors(baseline_git=True), [])
        self.commit("mistake", "published/2")
        # going back gives exactly the first website again
        old = self.tmp / "checkout"
        subprocess.run(["git", "clone", "-q", "--branch", "published/1", str(self.root), str(old)], check=True, capture_output=True)
        self.assertEqual(library.state(old), good)
        after = {p.relative_to(o).as_posix(): p.read_bytes() for o in [self.site(old)] for p in o.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.git("tag", "published/3", "published/1")
        # the version number of the mistake cannot be used again for other files
        add_book(self.root, A, 1, version="1.1.0", words="Correct now.", history=[{"version": "1.1.0", "date": "2026-12-27", "summary": "Corrected."}] + h)
        self.assertProblem("the version did not go up", baseline_git=True)
        add_book(self.root, A, 1, version="1.1.1", words="Correct now.", history=[{"version": "1.1.1", "date": "2026-12-27", "summary": "Corrected."}, {"version": "1.1.0", "date": "2026-12-26", "summary": "A mistake."}] + h)
        self.assertEqual(self.errors(baseline_git=True), [])

    def test_tags_are_ordered_by_number(self):
        self.git("init", "-q")
        self.commit("first")
        for n in (1, 2, 9, 10, 11):
            self.git("tag", f"published/{n}")
        self.assertEqual(validate.published_tags(self.root)[-1], "published/11")


class Website(Base):
    def test_text_is_in_the_page_without_javascript(self):
        out = self.site()
        t = (out / "science/em/std-05/pb-2025/ch-02/index.html").read_text(encoding="utf-8")
        plain = re.sub(r"<script.*?</script>|<[^>]+>", " ", t, flags=re.S)
        for w in ("Words on page 3", "Words on page 5", "[Page 4]", "Added by the library, not TIE text", "Use this textbook chapter as your source", SITE + "science/em/std-05/pb-2025/ch-02/"):
            self.assertIn(w, plain)
        self.assertIn(f"{A}-ch-02.pdf", t)

    def test_new_address_changes_every_link(self):
        base = "https://library.example.co.tz/"
        out = self.site(base=base)
        for f in out.rglob("*"):
            if f.suffix in (".html", ".json", ".txt", ".xml"):
                self.assertNotIn("example.org", f.read_text(encoding="utf-8"))
        self.assertIn(base, (out / "llms.txt").read_text(encoding="utf-8"))

    def test_only_confirmed_downloads_are_shown(self):
        page = "science/em/std-05/pb-2025/index.html"
        self.assertNotIn("Download the whole book", (self.site() / page).read_text(encoding="utf-8"))
        out = self.site(assets={A: {"zip": {"url": "https://github.com/o/r/releases/download/x/x.zip", "bytes": 5000}}})
        self.assertIn("releases/download/x/x.zip", (out / page).read_text(encoding="utf-8"))

    def test_awkward_characters_are_safe(self):
        add_book(self.root, C, 3, title='Maths & "Shapes" <b>1</b>', words="If 3 < 5 & 7 > 2 then <script>alert(1)</script> ____ stays.")
        self.assertEqual(self.errors(), [])
        out = self.site()
        t = (out / "mathematics/em/std-05/pb-2025/ch-01/index.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>alert", t)
        self.assertIn("&lt;script&gt;", t)
        self.assertIn("____", t)

    def test_teachers_guide_and_syllabus(self):
        add_book(self.root, "science-std-05-em-tg-2025", 4)
        add_book(self.root, "science-std-03-06-both-syl-2023", 5)
        self.assertEqual(self.errors(), [])
        out = self.site()
        self.assertTrue((out / "science/both/std-03-06/syl-2023/index.html").is_file())
        self.assertIn("Standard Three to Six", (out / "index.html").read_text(encoding="utf-8"))

    def test_search_engine_setting(self):
        self.assertIn('content="noindex"', (self.site() / "index.html").read_text(encoding="utf-8"))
        lib = json.loads((self.root / "library.json").read_text(encoding="utf-8"))
        lib["search_engines"] = "show"
        (self.root / "library.json").write_text(json.dumps(lib), encoding="utf-8")
        self.assertNotIn("noindex", (self.site() / "index.html").read_text(encoding="utf-8"))


H0 = [{"version": "1.0.0", "date": "2026-12-25", "summary": "First version."}]


def history(*versions):
    return [{"version": v, "date": "2026-12-26", "summary": f"Version {v}."} for v in versions] + H0


class GitBase(Base):
    """A library with a git history, as on GitHub."""

    git, commit = Recovery.git, Recovery.commit

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.commit("first", "published/1")

    def published(self, text, n):
        self.assertEqual(self.errors(baseline_git=True), [])
        self.commit(text, f"published/{n}")

    def restore(self, tag, *paths):
        self.git("checkout", "-q", tag, "--", *paths)

    def folder(self, bid):
        return self.root / "content" / library.expected_path(bid)

    def go_back(self, tag):
        out = self.tmp / f"back{len(list(self.tmp.glob('back*')))}"
        register, gone, cut, text = withdrawals.go_back(self.root, tag, out)
        return out, register, gone, cut


class Downgrade(GitBase):
    """IMP-01: an older version must not replace a newer one by accident."""

    def setUp(self):
        super().setUp()
        add_book(self.root, A, 1, version="1.1.0", words="Better.", history=history("1.1.0"))
        self.published("better", 2)

    def test_old_published_files_are_refused(self):
        self.restore("published/1", "content")
        self.assertEqual(self.version(), "1.0.0")
        self.assertProblem("this is the older version 1.0.0, but version 1.1.0 was already published", baseline_git=True)
        self.restore("published/2", "content")
        self.assertEqual(self.errors(baseline_git=True), [])

    def version(self):
        return json.loads((self.folder(A) / "book.json").read_text(encoding="utf-8"))["version"]

    def test_refused_even_when_a_later_version_did_not_touch_the_book(self):
        add_book(self.root, C, 3)
        self.published("another book", 3)
        self.restore("published/1", library.expected_path(A).join(("content/", "")))
        self.assertProblem("this is the older version", baseline_git=True)

    def test_going_back_on_purpose_still_works(self):
        out, _, gone, cut = self.go_back("published/1")
        self.assertEqual((gone, cut), ([], {}))
        self.assertEqual(json.loads((out / "content" / library.expected_path(A) / "book.json").read_text(encoding="utf-8"))["version"], "1.0.0")
        first = self.tmp / "first"
        subprocess.run(["git", "clone", "-q", "--branch", "published/1", str(self.root), str(first)], check=True, capture_output=True)
        a, b = self.site(first), self.site(out)
        self.assertEqual({p.relative_to(a).as_posix(): p.read_bytes() for p in a.rglob("*") if p.is_file()},
                         {p.relative_to(b).as_posix(): p.read_bytes() for p in b.rglob("*") if p.is_file()})

    def test_after_going_back_the_old_files_still_need_the_button(self):
        self.git("tag", "published/3", "published/1")
        self.restore("published/1", "content")
        self.assertProblem("this is the older version", baseline_git=True)
        self.restore("published/2", "content")
        r, _ = validate.run(self.root, baseline_git=True)
        self.assertEqual(r.errors, [])
        self.assertTrue(any("went back to 1.0.0" in w for w in r.warnings), r.warnings)

    def test_book_that_was_added_later_cannot_vanish_after_going_back(self):
        add_book(self.root, C, 3)
        self.published("new book", 3)
        self.git("tag", "published/4", "published/1")       # the website went back
        shutil.rmtree(self.folder(C))
        self.assertProblem(C + ": was published before but is missing here", baseline_git=True)

    def test_older_tools_are_refused(self):
        (self.root / "tools").mkdir(exist_ok=True)
        (self.root / "tools/library.py").write_text('LIBRARY_VERSION = "9.0.0"\n')
        self.commit("newer tools", "published/3")
        self.assertProblem("these are the older library files", baseline_git=True)

    def test_wrong_names_are_refused(self):
        for n in ("published/9", "main", "published/1; rm -r x", "../published/1"):
            with self.assertRaises(SystemExit):
                withdrawals.go_back(self.root, n, self.tmp / "no")

    def test_citation_carries_the_version(self):
        edit(self.folder(A), lambda d: d.update(citation="Test. Library, version 1.0.0."))
        self.assertProblem("the citation says version 1.0.0 but the book is version 1.1.0")


class Withdrawal(GitBase):
    """IMP-02: what was withdrawn stays off, whatever is restored."""

    def setUp(self):
        super().setUp()
        self.keep = self.tmp / "old-copy"
        shutil.copytree(self.folder(B), self.keep)
        self.rec = withdrawals.withdraw(self.root, B, "Asked for by the publisher", "2027-03-01")
        self.published("withdrawn", 2)

    def put_back(self, version=None):
        if version:
            add_book(self.root, B, 2, version=version, words="Allowed again.", history=history(version))
        else:
            shutil.copytree(self.keep, self.folder(B))

    def assertClean(self, out, item=B):
        """nothing of the book is in the website, apart from the notice at its address"""
        self.assertEqual(withdrawals.guard(out, withdrawals.Register([self.rec])), [])
        files = [p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()]
        self.assertEqual([f for f in files if item in f], [])
        for f in out.rglob("*"):
            if f.suffix in (".json", ".txt", ".xml", ".html"):
                self.assertNotIn(f"{item}-ch-01", f.read_text(encoding="utf-8"), f)
                self.assertNotIn(f"Words on page 1 of the {item} book", f.read_text(encoding="utf-8"), f)
        self.assertNotIn(item, (out / "catalog.json").read_text(encoding="utf-8"))

    def test_withdrawn_book_is_gone_and_its_address_says_so(self):
        out = self.site()
        self.assertClean(out)
        t = (out / library.expected_path(B) / "index.html").read_text(encoding="utf-8")
        self.assertIn("no longer in the library", t)
        self.assertIn("2027-03-01", t)
        self.assertNotIn("publisher", re.sub(r"<footer.*", "", t, flags=re.S).split("<h1>")[1])
        self.assertNotIn(library.expected_path(B), (out / "sitemap.xml").read_text(encoding="utf-8"))

    def test_restored_files_are_refused_and_never_built(self):
        self.put_back()
        self.assertProblem("may not come back by restoring its files", baseline_git=True)
        self.assertProblem("may not come back by restoring its files")
        self.assertClean(self.site())

    def test_higher_version_alone_is_not_enough(self):
        self.put_back("2.0.0")
        self.assertProblem("may not come back by restoring its files", baseline_git=True)
        self.assertClean(self.site())

    def test_record_cannot_be_removed_or_changed(self):
        led = self.root / "ledger/withdrawals.json"
        led.write_text('{"withdrawals": []}')
        self.put_back()
        self.assertProblem("These records are permanent", baseline_git=True)
        line = next(e for e in self.errors(baseline_git=True) if "permanent" in e).split("withdrawals.json: ")[1]
        self.assertEqual(json.loads(line), self.rec)        # the message holds the line to copy back
        led.write_text(json.dumps({"withdrawals": [dict(self.rec, reason="Another reason")]}))
        self.assertProblem("These records are permanent", baseline_git=True)

    def test_record_is_remembered_after_going_back(self):
        # the newest published name now points at a version without the record
        self.git("tag", "published/3", "published/1")
        (self.root / "ledger/withdrawals.json").write_text('{"withdrawals": []}')
        self.put_back()
        self.assertProblem("These records are permanent", baseline_git=True)

    def test_broken_ledger_stops_everything(self):
        (self.root / "ledger/withdrawals.json").write_text("{ broken")
        self.assertProblem("cannot be read")
        with self.assertRaises(SystemExit):
            withdrawals.go_back(self.root, "published/1", self.tmp / "no")

    def test_going_back_leaves_the_withdrawn_book_out(self):
        out, register, gone, cut = self.go_back("published/1")
        self.assertEqual(gone, [B])
        self.assertFalse((out / "content" / library.expected_path(B)).exists())
        self.assertClean(self.site(out))

    def test_going_back_to_a_time_before_the_withdrawn_book_existed(self):
        add_book(self.root, C, 3)
        self.published("new book", 3)
        withdrawals.withdraw(self.root, C, "Asked for by the publisher")
        self.published("new book withdrawn", 4)
        out, _, gone, _ = self.go_back("published/1")
        self.assertEqual(gone, [B])
        self.assertClean(self.site(out))

    def test_going_back_uses_the_record_even_when_the_ledger_lost_it(self):
        (self.root / "ledger/withdrawals.json").write_text('{"withdrawals": []}')
        _, _, gone, _ = self.go_back("published/1")
        self.assertEqual(gone, [B])

    def test_guard_finds_withdrawn_material_made_by_any_builder(self):
        # an older builder knows nothing about withdrawals
        old = self.tmp / "old"
        subprocess.run(["git", "clone", "-q", "--branch", "published/1", str(self.root), str(old)], check=True, capture_output=True)
        found = withdrawals.guard(self.site(old), withdrawals.Register([self.rec]))
        self.assertTrue(any(B in x for x in found) and len(found) > 5, found)

    def test_guard_finds_a_single_planted_file(self):
        reg = withdrawals.Register([self.rec])
        for name in (library.expected_path(B) + "/x.pdf", f"assets/{B}-ch-01.pdf", library.expected_path(B) + "/ch-01/index.html"):
            out = self.site()
            (out / name).parent.mkdir(parents=True, exist_ok=True)
            (out / name).write_text("x")
            self.assertEqual(withdrawals.guard(out, reg), [name])

    def test_reinstatement(self):
        with self.assertRaises(SystemExit):
            withdrawals.reinstate(self.root, A, "Never withdrawn", "1.1.0")
        rec = withdrawals.reinstate(self.root, B, "The publisher agreed again", "1.1.0", "2027-06-01")
        self.assertProblem("its files are not here", baseline_git=True)
        self.put_back()                                     # the old version stays blocked
        self.assertProblem("only from version 1.1.0", baseline_git=True)
        self.assertClean(self.site())
        self.put_back("1.1.0")
        r, _ = validate.run(self.root, baseline_git=True)
        self.assertEqual(r.errors, [])
        self.assertTrue(any("will be public again from version 1.1.0" in w for w in r.warnings))
        out = self.site()
        self.assertIn(B, (out / "catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(withdrawals.guard(out, withdrawals.Register([rec])), [])
        self.published("back", 3)
        # going back to the time before the withdrawal does not bring the old version back
        _, _, gone, _ = self.go_back("published/1")
        self.assertEqual(gone, [B])
        # the reinstatement cannot be rewritten later
        led = json.loads((self.root / "ledger/withdrawals.json").read_text(encoding="utf-8"))
        led["withdrawals"][0]["reinstated"]["version"] = "1.0.0"
        (self.root / "ledger/withdrawals.json").write_text(json.dumps(led))
        self.assertProblem("was changed after it was published", baseline_git=True)

    def test_reinstatement_needs_a_new_version(self):
        withdrawals.reinstate(self.root, B, "Trying the old version", "1.0.0", "2027-06-01")
        self.put_back()
        self.assertProblem("can only come back with a version above 1.0.0", baseline_git=True)

    def test_second_withdrawal(self):
        withdrawals.reinstate(self.root, B, "Agreed again", "1.1.0", "2027-06-01")
        self.put_back("1.1.0")
        self.published("back", 3)
        withdrawals.withdraw(self.root, B, "Withdrawn again", "2027-09-01")
        self.assertEqual(self.errors(baseline_git=True), [])
        self.put_back("1.1.0")
        self.assertProblem("was withdrawn on 2027-09-01", baseline_git=True)

    def test_deleted_reinstated_book_needs_a_new_record(self):
        withdrawals.reinstate(self.root, B, "Agreed again", "1.1.0", "2027-06-01")
        self.put_back("1.1.0")
        self.published("back", 3)
        shutil.rmtree(self.folder(B))
        self.assertProblem("is published now but is missing here", baseline_git=True)

    def test_newer_edition_may_point_to_a_withdrawn_one(self):
        add_book(self.root, B + "-e2", 7, edition="Second edition", supersedes=B)
        self.assertEqual(self.errors(baseline_git=True), [])

    def test_mistakes_in_the_record(self):
        for bad, words in ((dict(self.rec, date="1 March"), "must look like"), (dict(self.rec, reason=""), "“reason” is missing"), (dict(self.rec, id="x"), "is not the identifier"),
                           (dict(self.rec, extra=1), "is not a known field"), (dict(self.rec, reinstated=True), "needs a date, a reason and the version"),
                           (dict(self.rec, reinstated={"date": "2027-01-01", "reason": "Too early", "version": "1.1.0"}), "before it was withdrawn")):
            (self.root / "ledger/withdrawals.json").write_text(json.dumps({"withdrawals": [bad]}))
            self.assertProblem(words)


class WithdrawnChapter(GitBase):
    """A single chapter can be withdrawn too, also from the middle of a book."""

    def setUp(self):
        super().setUp()
        add_book(self.root, A, 1, version="1.0.1", chapters=((1, 2), (3, 5), (6, 7)), history=history("1.0.1"))
        self.commit("three chapters", "published/2")
        self.part = A + "-ch-02"
        self.rec = withdrawals.withdraw(self.root, self.part, "Rights of one picture", "2027-03-01")

    def test_middle_chapter_leaves_cleanly(self):
        self.assertEqual(self.rec["removed_in"], "1.1.0")
        self.published("chapter withdrawn", 3)
        out = self.site()
        self.assertEqual(withdrawals.guard(out, withdrawals.Register([self.rec])), [])
        base = out / library.expected_path(A)
        self.assertIn("no longer in the library", (base / "ch-02/index.html").read_text(encoding="utf-8"))
        self.assertTrue((base / "ch-03/index.html").is_file())
        self.assertEqual([p.name for p in base.rglob("*ch-02*") if p.is_file()], [])
        self.assertNotIn(self.part, (base / "book.json").read_text(encoding="utf-8"))

    def test_other_gaps_are_still_found(self):
        f = add_book(self.root, C, 3, chapters=((1, 2), (4, 5)))
        self.assertProblem("(missing: 3)")
        edit(f, lambda d: d["parts"].pop(0))
        self.assertProblem("chapters do not run 1, 2, 3")

    def test_restored_chapter_is_refused_and_never_built(self):
        self.published("chapter withdrawn", 3)
        add_book(self.root, A, 1, version="1.2.0", chapters=((1, 2), (3, 5), (6, 7)), history=history("1.2.0", "1.1.0", "1.0.1"))
        self.assertProblem(self.part + ": was withdrawn", baseline_git=True)
        out = self.site(assets={A: {"zip": {"url": "https://github.com/o/r/releases/download/x/x.zip", "bytes": 5000}}})
        self.assertEqual(withdrawals.guard(out, withdrawals.Register([self.rec])), [])
        self.assertNotIn("x.zip", (out / library.expected_path(A) / "index.html").read_text(encoding="utf-8"))

    def test_going_back_leaves_the_chapter_out(self):
        self.published("chapter withdrawn", 3)
        out, register, gone, cut = self.go_back("published/2")
        self.assertEqual((gone, cut), ([], {A: [self.part]}))
        self.assertEqual(withdrawals.guard(self.site(out), register), [])

    def test_older_book_file_is_refused(self):
        self.published("chapter withdrawn", 3)
        self.restore("published/2", "content/science/em")
        self.assertProblem("left the book in version 1.1.0", baseline_git=True)


class FakeGitHub:
    """Stands in for the gh program: releases are kept in memory."""

    def __init__(self, stuck=()):
        self.rel, self.stuck = {}, stuck

    def __call__(self, *a):
        ok = lambda out="": subprocess.CompletedProcess(a, 0, out, "")
        no = subprocess.CompletedProcess(a, 1, "", "error")
        if a[:2] == ("release", "list"):
            return ok(json.dumps([{"tagName": t, "isDraft": r["isDraft"]} for t, r in self.rel.items()]))
        tag = a[2]
        if a[:2] == ("release", "view"):
            return ok(json.dumps(self.rel[tag])) if tag in self.rel else no
        if a[:2] == ("release", "create"):
            files = [Path(x) for x in a[3:] if x.endswith((".zip", ".pdf")) and Path(x).is_file()]
            self.rel[tag] = {"isDraft": False, "assets": [{"name": f.name, "size": f.stat().st_size, "state": "uploaded", "url": f"https://github.com/o/r/releases/download/{tag}/{f.name}"} for f in files]}
            return ok()
        if a[:2] == ("release", "edit") and tag not in self.stuck:
            self.rel[tag]["isDraft"] = True
            return ok()
        return no

    def public(self):
        return sorted(t for t, r in self.rel.items() if not r["isDraft"])


class Downloads(GitBase):
    """IMP-02 for the ZIP and PDF downloads on GitHub Releases."""

    def run_package(self, fake, *args):
        out = self.tmp / "rel"
        with mock.patch.object(package, "gh", fake), mock.patch.object(sys, "argv", ["package.py", "--root", str(self.root), "--out", str(out), *args]), contextlib.redirect_stdout(io.StringIO()):
            package.main()
        return json.loads((out / "assets.json").read_text()) if (out / "assets.json").is_file() else {}

    def setUp(self):
        super().setUp()
        self.gh = FakeGitHub()
        self.assertEqual(sorted(self.run_package(self.gh, "--publish")), sorted([A, B]))

    def test_withdrawn_book(self):
        keep = self.tmp / "keep"
        shutil.copytree(self.folder(B), keep)
        withdrawals.withdraw(self.root, B, "Asked for by the publisher")
        self.run_package(self.gh, "--hide-withdrawn")
        self.assertEqual(self.gh.public(), [f"{A}-v1.0.0"])
        shutil.copytree(keep, self.folder(B))               # restored by accident
        self.assertEqual(list(self.run_package(self.gh, "--publish")), [A])
        self.gh.rel.pop(f"{B}-v1.0.0")
        self.assertEqual(list(self.run_package(self.gh, "--publish")), [A])
        self.assertEqual(self.gh.public(), [f"{A}-v1.0.0"])

    def test_reinstated_book_gets_only_its_new_download(self):
        withdrawals.withdraw(self.root, B, "Asked for by the publisher", "2027-03-01")
        self.run_package(self.gh, "--hide-withdrawn")
        withdrawals.reinstate(self.root, B, "Agreed again", "1.1.0", "2027-06-01")
        add_book(self.root, B, 2, version="1.1.0", history=history("1.1.0"))
        self.run_package(self.gh, "--hide-withdrawn")
        self.assertIn("v1.1.0", self.run_package(self.gh, "--publish")[B]["zip"]["url"])
        self.assertEqual(self.gh.public(), [f"{A}-v1.0.0", f"{B}-v1.1.0"])

    def test_old_zip_with_a_withdrawn_chapter(self):
        withdrawals.withdraw(self.root, A + "-ch-01", "Rights of one picture")
        self.run_package(self.gh, "--hide-withdrawn")
        self.assertEqual(self.gh.public(), [f"{B}-v1.0.0"])
        self.assertIn("v1.1.0", self.run_package(self.gh, "--publish")[A]["zip"]["url"])

    def test_going_back_offers_no_withdrawn_download(self):
        withdrawals.withdraw(self.root, B, "Asked for by the publisher")
        self.commit("withdrawn", "published/2")
        self.run_package(self.gh, "--hide-withdrawn")
        out, *_ = self.go_back("published/1")
        with mock.patch.object(package, "gh", self.gh), mock.patch.object(sys, "argv", ["package.py", "--publish", "--root", str(out), "--ledger", str(self.root), "--out", str(self.tmp / "rel2")]), contextlib.redirect_stdout(io.StringIO()):
            package.main()
        self.assertEqual(list(json.loads((self.tmp / "rel2/assets.json").read_text())), [A])
        self.assertEqual(self.gh.public(), [f"{A}-v1.0.0"])

    def test_draft_made_by_hand_is_not_linked(self):
        self.gh.rel[f"{A}-v1.0.0"]["isDraft"] = True
        self.assertEqual(list(self.run_package(self.gh, "--publish")), [B])

    def test_failure_is_reported(self):
        withdrawals.withdraw(self.root, B, "Asked for by the publisher")
        self.gh.stuck = (f"{B}-v1.0.0",)
        with self.assertRaises(SystemExit) as e:
            self.run_package(self.gh, "--hide-withdrawn")
        self.assertIn("still public", str(e.exception))


class AccessLevels(Base):
    """IMP-03: every level offers an AI link, an AI prompt and a machine-readable index."""

    LEVELS = {"": 2, "science/": 2, "science/em/": 1, "science/km/": 1, "science/em/std-05/": 1, "science/km/std-05/": 1}

    def copies(self, page):
        """what the buttons copy, read from the page itself"""
        plain = lambda s: s.replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&#x27;", "'").replace("&amp;", "&")
        links = [plain(x) for x in re.findall(r'<button[^>]* data-copy="([^"]+)"', page)]
        prompts = {k: plain(v) for k, v in re.findall(r'<textarea id="([^"]+)"[^>]*>(.*?)</textarea>', page, re.S)}
        asked = re.findall(r'data-copy-from="([^"]+)"', page)
        self.assertTrue(asked and all(a in prompts for a in asked))
        return links, [prompts[a] for a in asked]

    def test_every_level(self):
        out = self.site()
        for path, books in self.LEVELS.items():
            links, prompts = self.copies((out / path / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(links[:2], [SITE + path, SITE + path + "index.json"], path)
            index = json.loads((out / path / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(len(index["resources"]), books)
            p = prompts[0]
            # a short prompt: one list address, which leads to every book, its map and every chapter
            listing = SITE + (path or "select/all/all-standards/") + "index.json"
            self.assertIn(listing, p)
            self.assertLess(len(p), 1800)
            listed = {r["id"]: r for r in json.loads((out / listing[len(SITE):]).read_text(encoding="utf-8"))["resources"]}
            for r in index["resources"]:
                the_map = (out / listed[r["id"]]["map"][len(SITE):]).read_text(encoding="utf-8")
                full = json.loads((out / r["index"][len(SITE):]).read_text(encoding="utf-8"))
                for part in full["parts"]:
                    if part["kind"] != "front":
                        for u in [x["url"] for x in part.get("text_parts", [])] or [part["text"]]:
                            self.assertIn(u + "\n", the_map)
                    self.assertTrue(all((out / part[k][len(SITE):].rstrip("/")).exists() for k in ("web_page", "text", "pdf", "markdown")))
            self.assertIn("Do not answer from memory", p)
            self.assertIn("printed page number", p)
            for u in re.findall(r"https://example\.org/\S+", p):
                f = out / u[len(SITE):]
                self.assertTrue((f / "index.html").is_file() if u.endswith("/") else f.is_file(), u)

    def test_level_pages_do_not_mix_collections(self):
        out = self.site()
        _, prompts = self.copies((out / "science/em/index.html").read_text(encoding="utf-8"))
        self.assertIn(A.split("-")[0] + "/em/", prompts[0])
        self.assertNotIn("science/km/", prompts[0])

    def test_book_chapter_and_latest_keep_their_buttons(self):
        out = self.site()
        base = library.expected_path(A) + "/"
        for path in (base, base + "ch-01/", "latest/science-std-05-em-pb/"):
            links, prompts = self.copies((out / path / "index.html").read_text(encoding="utf-8"))
            self.assertEqual(links[0], SITE + path)
            self.assertTrue(prompts[0].strip().endswith("My request:"))

    def test_large_library_gets_a_short_prompt(self):
        s = build.Site(self.root, self.tmp / "x", SITE)
        s.books = s.books * 15
        p = s.level_prompt("", "All books", s.books)
        self.assertNotIn("/ch-01/", p)
        self.assertLess(len(p), 9000)
        s.books = s.books * 5
        p = s.level_prompt("", "All books", s.books)
        self.assertIn(SITE + "science/", p)
        self.assertLess(len(p), 4000)


class Accuracy(Base):
    """IMP-04: program agreement and measured accuracy are two different records."""

    CHECK = {"date": "2026-12-25", "method": "Typed again from the pictures.", "pages": [str(n) for n in range(1, 11)], "words": 1000, "word_differences": 2, "passed": True}

    def put(self, **k):
        edit(self.root / "content" / library.expected_path(A), lambda d: d["quality"].update(k))

    def test_shown_apart(self):
        self.put(accuracy_check=self.CHECK, machine_agreement={"words": 1000, "read_alike_by_two_programs": 986})
        self.assertEqual(self.errors(), [])
        t = (self.site() / library.expected_path(A) / "index.html").read_text(encoding="utf-8")
        self.assertIn("Differences: 2 in 1,000 words", t)
        self.assertIn("98.6%", t)
        self.assertIn("This is not a measure of accuracy", t)

    def test_small_sample_or_poor_result_is_refused(self):
        self.put(accuracy_check=dict(self.CHECK, pages=["1"]))
        self.assertProblem("the accuracy check covers")
        self.put(accuracy_check=dict(self.CHECK, word_differences=6))
        self.assertProblem("more than 0.5%")


if __name__ == "__main__":
    unittest.main()
