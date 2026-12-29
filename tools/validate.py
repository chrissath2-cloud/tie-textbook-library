"""Check the whole library before it is published.

  python tools/validate.py                      check the files in this folder
  python tools/validate.py --baseline DIR       also compare with what is published now
  python tools/validate.py --baseline-git       the same, taking the last published version from git

The command ends with an error when something is wrong, which stops publishing.
"""
import argparse
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from library import (ID_RE, LIBRARY_VERSION, PAGE_MARK, PUBLIC_STATUSES, ROOT, Book, discover, expected_path, fingerprint_of, isbn13_ok,
                     kind_key, pdf_page_count, read_json, schema_errors, sha256, split_front_matter, version_tuple)
from withdrawals import Register, book_of, key, published_registers, record_errors

ALLOWED_TOP = {".git", ".gitattributes", ".github", ".gitignore", "content", "docs", "ledger", "schemas", "site",
               "tools", "updates", "library.json", "taxonomy.json", "README.md", "START-HERE.md", "LICENSE-NOTICE.md",
               "_site", "_release"}
OWNER_FILES = {"library.json", "ledger/withdrawals.json"}    # START-HERE.md tells the owner to edit these by hand
BAD_NAME = re.compile(r"private|confidential|password|\.env$|\.(docx?|xlsx?|pptx?|psd|zip|rar|7z|pem|key)$", re.I)
LIBRARY_MARK = ("Added by the library, not TIE text", "Added by the library, not the publisher’s text", "Imeongezwa na maktaba, si maandishi ya TET", "Imeongezwa na maktaba, si maandishi ya mchapishaji")


class Report:
    def __init__(self):
        self.errors, self.warnings, self.passed = [], [], []

    def error(self, where, text):
        self.errors.append(f"{where}: {text}")

    def warn(self, where, text):
        self.warnings.append(f"{where}: {text}")

    def ok(self, text):
        self.passed.append(text)


def check_part(book, part, r):
    where = part["id"]
    folder = book.folder
    # files: present, right size, right checksum
    data = {}
    for kind, f in part["files"].items():
        p = folder / f["name"]
        if not p.is_file():
            r.error(where, f"the file {f['name']} is missing. Upload it again.")
            continue
        raw = p.read_bytes()
        data[kind] = raw
        if sha256(raw) != f["sha256"]:
            r.error(where, f"{f['name']} is not the file that was checked (its checksum is different).")
        elif len(raw) != f["bytes"]:
            r.error(where, f"{f['name']} has the wrong size in book.json.")
        if not f["name"].startswith(part["id"] + "."):
            r.error(where, f"{f['name']} does not start with the part identifier.")
    pages = part["pages"]
    if [p["pdf"] for p in pages] != list(range(1, len(pages) + 1)):
        r.error(where, "PDF page numbers do not run 1, 2, 3 …")
    if part["kind"] != "front" and [pages[0]["printed"], pages[-1]["printed"]] != part["printed_pages"]:
        r.error(where, "printed_pages does not match the page list")
    if "pdf" in data:
        raw = data["pdf"]
        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-1024:]:
            r.error(where, "the PDF is damaged or incomplete")
        else:
            n = pdf_page_count(raw)
            if n != len(pages):
                r.error(where, f"the PDF has {n} pages but book.json lists {len(pages)}")
            if part["id"].encode() not in raw:
                r.error(where, "the PDF does not carry this part's identifier (wrong PDF for this chapter?)")
    if "markdown" in data:
        check_markdown(book, part, data["markdown"], r)


def check_markdown(book, part, raw, r):
    where = part["id"]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        r.error(where, "the Markdown file is not UTF-8 text")
        return
    if "\r" in text:
        r.error(where, "the Markdown file has Windows line endings; upload the delivered file unchanged")
    if "\ufffd" in text:
        r.error(where, "the Markdown file contains unreadable characters")
    meta, body = split_front_matter(text)
    for key, want in (("id", part["id"]), ("textbook_id", book.id), ("isbn", book.identity["isbn"]),
                      ("resource_version", book.version), ("status", part["status"]), ("language", book.identity["language"])):
        if meta.get(key) != want:
            r.error(where, f"“{key}” in the Markdown is “{meta.get(key)}”, expected “{want}”")
    if "citation" in meta and meta["citation"] != part["citation"]:
        r.error(where, "the citation in the Markdown and in book.json are not the same")
    marks = [(m["label"].split()[-1], int(m["pdf"])) for m in PAGE_MARK.finditer(body)]
    want = [(p["printed"].split()[-1], p["pdf"]) for p in part["pages"]]
    same = [a[1] for a in marks] == [b[1] for b in want] and all(
        a[0] == b[0] for a, b in zip(marks, want) if re.fullmatch(r"\d+|[ivx]+", b[0]))
    if not same:
        r.error(where, "the page marks in the Markdown do not match the page list")
    if not re.search(r"^# \S", body, re.M):
        r.error(where, "the Markdown has no title")
    shown = re.findall(r"!\[[^\]]*\]\(figures/([^)]+)\)", body)
    listed = [f["file"] for f in part["figures"]]
    if shown != listed:
        r.error(where, "the figures in the Markdown and in book.json are not the same")
    if sum(body.count(m) for m in LIBRARY_MARK) < len(listed):
        r.error(where, "a picture description is not marked as added by the library")
    if len(body) < 400:
        r.error(where, "the Markdown is almost empty")


def check_figures(book, r):
    pack = book.data.get("figures_pack")
    wanted = {f["file"]: f["sha256"] for p in book.parts for f in p["figures"]}
    if not pack:
        if wanted:
            r.error(book.id, "figures are listed but there is no figures pack")
        return
    if pack.get("cover"):
        wanted[pack["cover"]["file"]] = pack["cover"]["sha256"]
    p = book.folder / pack["name"]
    if not p.is_file():
        r.error(book.id, f"the file {pack['name']} is missing. Upload it again.")
        return
    raw = p.read_bytes()
    if sha256(raw) != pack["sha256"]:
        r.error(book.id, f"{pack['name']} is not the file that was checked (its checksum is different).")
        return
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        if sorted(names) != sorted(wanted) or len(names) != pack["files"]:
            r.error(book.id, "the figures pack does not hold exactly the listed figures")
            return
        for n in names:
            if "/" in n or "\\" in n:
                r.error(book.id, f"unexpected folder in the figures pack: {n}")
            b = z.read(n)
            if sha256(b) != wanted[n] or not b.startswith(b"\xff\xd8"):
                r.error(book.id, f"the figure {n} is damaged")


def check_book(book, ledger, r, register=None, tax=None):
    d, where = book.data, book.id
    register = register or Register()
    rec = register.book(book.id, book.version)
    if rec:
        back = rec.get("reinstated")
        r.error(where, f"was withdrawn on {rec['date']} and may not come back by restoring its files. " + (
            f"It may be public again only from version {back['version']}; this is version {book.version}." if back else
            "Remove its folder, or follow “Bringing a withdrawn book back” in docs/ADDING-CONTENT.md."))
    off = register.parts(book.id, book.version)
    for p in d["parts"]:
        if p["id"] in off:
            r.error(p["id"], "was withdrawn and may not come back by restoring its files. Follow “Bringing a withdrawn book back” in docs/ADDING-CONTENT.md.")
    if expected_path(book.id) != book.rel:
        r.error(where, f"is in content/{book.rel} but belongs in content/{expected_path(book.id)}")
    i = d["identity"]
    m = ID_RE.match(book.id)
    if m:
        for key, val in (("subject", m["subject"]), ("medium", m["medium"]), ("level", m["level"]), ("resource_type", m["type"])):
            if key == "medium" and i["subject"] in (tax or {}).get("common_subjects", []):
                # one subject for all schools; only the addresses published before this rule keep em or km in their identifier
                if val != "both" and book.id not in tax.get("legacy_ids", []):
                    r.error(where, "this subject is common to all schools: the identifier must say “both”")
                val = "both"
            if i[key] != val:
                r.error(where, f"identity “{key}” is “{i[key]}” but the identifier says “{val}”")
        if m["year"] != "nd" and str(i["year"]) != m["year"]:
            r.error(where, "the year does not match the identifier")
    if d["status"] not in PUBLIC_STATUSES:
        r.error(where, f"has the status “{d['status']}”. This repository is public, so draft and incomplete "
                       "material must stay outside it. Remove this folder from the repository.")
    if d["complete"] is not True:
        r.error(where, "is not complete and cannot be published")
    if d["quality"]["open_issues"]:
        r.error(where, f"has {d['quality']['open_issues']} open quality issue(s)")
    if not (d["rights"]["public_hosting"] and d["rights"]["ai_readable"]):
        r.error(where, "the rights record does not allow public hosting and AI-readable copies")
    if i["isbn"] and not isbn13_ok(i["isbn"]):
        r.error(where, f"the ISBN {i['isbn']} is not valid")
    for c, name in [(d["citation"], where)] + [(p["citation"], p["id"]) for p in d["parts"]]:
        m = re.search(r"\b(?:version|toleo) (\d+\.\d+\.\d+)", c)
        if m and m[1] != d["version"]:
            r.error(name, f"the citation says version {m[1]} but the book is version {d['version']}")
    acc = d["quality"].get("accuracy_check")
    numbered = sum(q["printed"].isdigit() for p in d["parts"] if p["kind"] != "front" for q in p["pages"])
    if not acc:
        r.warn(where, "has no accuracy check on random pages. The onboarding protocol asks for one before a book is published.")
    elif len(acc["pages"]) < min(10, numbered):
        r.error(where, f"the accuracy check covers {len(acc['pages'])} pages, but at least {min(10, numbered)} are needed")
    if acc and acc["word_differences"] > 0.005 * acc["words"]:
        r.error(where, f"the accuracy check found {acc['word_differences']} differences in {acc['words']} words, which is more than 0.5%")
    if d["history"][0]["version"] != d["version"]:
        r.error(where, "the newest line in “history” must be the current version")
    if d["status"] == "superseded" and not d.get("superseded_by"):
        r.error(where, "is superseded but does not say by which resource")
    entry = ledger.get(book.id)
    if not entry:
        r.error(where, "is not in ledger/identifiers.json")
    else:
        for key in ("isbn", "year", "edition"):
            if entry.get(key) != i[key]:
                r.error(where, f"{key} is “{i[key]}” but this identifier was registered with “{entry.get(key)}”. "
                               "A different edition needs its own identifier (for example ending in -e2).")
    # parts
    numbers = [p["number"] for p in d["parts"] if p["kind"] != "front"]
    removed = {int(m[1]) for i in off - {p["id"] for p in d["parts"]} for m in [re.search(r"-(?:ch|sec)-(\d+)$", i)] if m}
    if sorted(numbers + list(removed)) != list(range(1, len(numbers) + len(removed) + 1)) or numbers != sorted(numbers):
        r.error(where, f"chapters do not run 1, 2, 3 … ({numbers})")
    ids = [p["id"] for p in d["parts"]]
    if len(set(ids)) != len(ids):
        r.error(where, "two parts have the same identifier")
    printed = [int(q["printed"]) for p in d["parts"] if p["kind"] != "front" for q in p["pages"] if q["printed"].isdigit()]
    # a gap is accepted only where a withdrawn chapter was
    may_jump, last = set(), None
    for p in (p for p in d["parts"] if p["kind"] != "front"):
        first = p["pages"][0]["printed"]
        if last is not None and p["number"] != last + 1 and set(range(last + 1, p["number"])) <= removed and first.isdigit():
            may_jump.add(int(first))
        last = p["number"]
    unused = {int(x["printed"]) for x in d["quality"].get("numbers_not_used", [])}      # numbers that the printed book itself skips
    if any(b != a + 1 and not (b > a and (b in may_jump or set(range(a + 1, b)) <= unused)) for a, b in zip(printed, printed[1:])) or unused & set(printed):
        gaps = sorted(set(range(min(printed), max(printed) + 1)) - set(printed) - unused)
        r.error(where, f"printed pages are missing, repeated or out of order {('(missing: ' + ', '.join(map(str, gaps)) + ')') if gaps else ''}")
    total = sum(len(p["pages"]) for p in d["parts"])
    if total != d["page_count"] or d["quality"]["pages_checked"] != d["page_count"]:
        r.error(where, f"{total} pages listed, {d['page_count']} expected, {d['quality']['pages_checked']} checked")
    for p in d["parts"]:
        if not p["id"].startswith(book.id + "-"):
            r.error(where, f"part {p['id']} does not belong to this book")
        if p["status"] != "verified":
            r.error(p["id"], f"has the status “{p['status']}”; only verified chapters may be in the public repository")
        check_part(book, p, r)
    check_figures(book, r)
    # nothing extra in the folder
    here = {f.name for f in book.folder.iterdir()}
    for n in sorted(here - set(book.listed_files) - {"book.json"}):
        r.error(where, f"the folder holds a file that book.json does not list: {n}")


def check_repository(root, r, going_back=False):
    root = Path(root)
    lib = read_json(root / "library.json")
    for key in ("id", "name", "owner", "description", "permission_statement", "independence_statement"):
        if not lib.get(key):
            r.error("library.json", f"“{key}” is empty")
    if lib.get("search_engines") not in ("hide", "show"):
        r.error("library.json", "“search_engines” must be “hide” or “show”")
    tax = read_json(root / "taxonomy.json")
    ledger = read_json(root / "ledger" / "identifiers.json")["identifiers"]
    schema = read_json(root / "schemas" / "book.schema.json")
    register = read_register(root, r)

    for p in sorted(root.iterdir()):
        if p.name not in ALLOWED_TOP and p.name != "__pycache__":
            r.error("repository", f"unexpected item at the top level: {p.name}")
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if not p.is_file() or rel.split("/")[0] in (".git", "_site", "_release") or "__pycache__" in rel:
            continue
        if BAD_NAME.search(p.name) and not (rel.startswith("content/") and p.name.endswith("-figures.zip")):
            r.error("repository", f"this file should not be in a public repository: {rel}")
        if p.stat().st_size > 95 * 1024 * 1024:
            r.error("repository", f"{rel} is larger than GitHub accepts (100 MB)")
        if rel.startswith("content/") and not re.fullmatch(r"[a-z0-9][a-z0-9.\-/]*", rel):
            r.error("repository", f"file name with characters that break links: {rel}")

    folders = set()
    good = []
    seen = {}
    for path in sorted((root / "content").rglob("book.json")):
        rel = path.parent.relative_to(root / "content").as_posix()
        folders.add(rel)
        try:
            data = read_json(path)
        except ValueError as e:
            r.error(f"content/{rel}/book.json", f"cannot be read ({e})")
            continue
        errs = schema_errors(data, schema)
        for e in errs[:20]:
            r.error(f"content/{rel}/book.json", e)
        if errs:
            continue
        if data["id"] in seen:
            r.error(data["id"], f"is used twice: in content/{seen[data['id']]} and content/{rel}")
            continue
        seen[data["id"]] = rel
        good.append(data["id"])
    for p in sorted((root / "content").rglob("*")):
        if p.is_file() and p.parent.relative_to(root / "content").as_posix() not in folders:
            r.error("content", f"{p.relative_to(root).as_posix()} is not inside a book folder")
    if r.errors and not good:
        return []
    books = []
    for path in sorted((root / "content").rglob("book.json")):
        try:
            if read_json(path)["id"] in good:
                books.append(Book(path.parent, root))
        except (ValueError, KeyError):
            pass
    for b in books:
        check_book(b, ledger, r, register, tax)
        if b.identity["subject"] not in tax["subjects"]:
            r.warn(b.id, f"the subject “{b.identity['subject']}” has no display name in taxonomy.json yet; the name in book.json is used")
        if b.identity["resource_type"] not in tax["resource_types"]:
            r.error(b.id, f"the resource type “{b.identity['resource_type']}” is not in taxonomy.json. Add its name there, or correct the identifier.")
        levels = tax.get("levels", {"std": {}, "pre-primary": {}})      # versions before 1.0.2 had no list of levels
        if b.identity["level"] not in levels and b.identity["level"].split("-")[0] not in levels:
            r.error(b.id, f"the level “{b.identity['level']}” is not in taxonomy.json. Add its name there, or correct the identifier.")

    # across books
    by_isbn, by_sha, current = {}, {}, {}
    for i, e in ledger.items():
        if not ID_RE.match(i):
            r.error("ledger", f"“{i}” is not a valid identifier")
        if e.get("isbn"):
            by_isbn.setdefault(e["isbn"], []).append(i)
    for isbn, ids in by_isbn.items():
        if len(ids) > 1:
            r.error("ledger", f"the ISBN {isbn} is registered for more than one identifier: {', '.join(ids)}")
    here = {b.id: b for b in books}
    known = set(here) | register.open_ids()
    # an earlier version is older than some records, so these three questions make no sense there
    for w in [] if going_back else register.records:
        i, part = book_of(w["id"])
        if i not in ledger:
            r.error("withdrawals", f"{w['id']} is not in ledger/identifiers.json")
        back = w.get("reinstated")
        if back and i not in register.open_ids() and w["id"] not in register.open_ids():
            b = here.get(i)
            if not b or (part and w["id"] not in {p["id"] for p in b.parts}):
                r.error("withdrawals", f"{w['id']} is recorded as brought back, but its files are not here")
        if part and i in here and version_tuple(here[i].version) < version_tuple(w["removed_in"]):
            r.error("withdrawals", f"{w['id']} left the book in version {w['removed_in']}, but the book here is the older version {here[i].version}")
    for b in books:
        for n, s in b.listed_files.items():
            if s in by_sha:
                r.error(b.id, f"{n} is the same file as {by_sha[s]}")
            by_sha[s] = n
        i = b.identity
        if b.status == "verified":
            current.setdefault(kind_key(b.id), []).append(b.id)
        for key in ("supersedes", "superseded_by"):
            if b.data.get(key) and b.data[key] not in known:
                r.error(b.id, f"“{key}” points to {b.data[key]}, which is not in the library")
    for ids in current.values():
        if len(ids) > 1:
            r.error(ids[0], f"{' and '.join(ids)} are both marked as the current edition. Mark the older one “superseded”.")
    return books


def read_register(root, r):
    """ledger/withdrawals.json. When it cannot be read, everything stops: a withdrawn book could slip through."""
    try:
        reg = Register.read(root)
    except (OSError, ValueError, KeyError, TypeError) as e:
        r.error("withdrawals", f"ledger/withdrawals.json cannot be read ({e})")
        return Register()
    bad = record_errors(reg.records)
    for e in bad:
        r.error("withdrawals", e)
    return Register() if bad else reg


def newest(records):
    """Fingerprints an update may start from: what is online now, and the highest version ever published."""
    if not records:
        return set()
    top = max(records, key=lambda x: version_tuple(x[0]))
    return {records[-1][1], top[1]}


def check_updates(root, books, history, base_updates, r):
    """An update package says which published state it was made for. Refuse it when that state has moved on.
    Packages that were part of any published version are finished and are not checked again."""
    folder = Path(root) / "updates"
    if not folder.is_dir():
        return
    waiting = sorted(((read_json(p), p) for p in folder.glob("*.json") if p.name not in base_updates), key=lambda x: (x[0]["date"], x[1].name))
    latest = {f["path"]: p.name for u, p in waiting for f in u["files"]}
    register = read_register(root, Report())
    left = tuple(f"content/{expected_path(i)}/" for i in register.open_ids() if expected_path(i))
    for u, p in waiting:
        for f in u["files"]:
            t = Path(root) / f["path"]
            if latest[f["path"]] != p.name or f["path"].startswith(left):
                continue                                    # a later package replaced it, or the book was withdrawn since
            if t.is_file() and f["path"] in OWNER_FILES:
                continue
            if not t.is_file():
                r.error(p.name, f"the upload is not complete: {f['path']} is missing")
            elif sha256(t.read_bytes()) != f["sha256"]:
                r.error(p.name, f"{f['path']} is not the file from this update package")
        if not history:
            continue
        for book_id, want in u["made_for"].items():
            if want not in newest(history.get(book_id, [])):
                r.error(p.name, f"this package was made for another version of {book_id}. Ask for a new package made from the current library.")


def check_records(register, registers, history, new, r):
    """Withdrawal records are permanent, and a resource comes back only through a new version with a reason."""
    mine = {key(w): w for w in register.records}
    known = {}
    for reg in registers:
        for w in reg.records:
            known[key(w)] = w
    for k, w in known.items():
        m = mine.get(k)
        if m is None:
            r.error("withdrawals", f"the record of {w['id']} ({w['date']}) was removed or changed. These records are permanent. "
                                   f"Put it back between the square brackets in ledger/withdrawals.json: {json.dumps(w, ensure_ascii=False)}")
        elif w.get("reinstated") and m.get("reinstated") != w["reinstated"]:
            r.error("withdrawals", f"the reinstatement of {w['id']} was changed after it was published")
        elif w.get("removed_in") != m.get("removed_in"):
            r.error("withdrawals", f"“removed_in” of {w['id']} was changed after it was published")
    for k, w in mine.items():
        back = w.get("reinstated")
        i = book_of(w["id"])[0]
        if back and not (known.get(k) or {}).get("reinstated"):
            past = [v for v, _ in history.get(i, [])]
            top = max(past, key=version_tuple) if past else None
            if top and version_tuple(back["version"]) <= version_tuple(top):
                r.error("withdrawals", f"{w['id']} can only come back with a version above {top}, the newest one that was ever published")
            else:
                r.warn(w["id"], f"was withdrawn on {w['date']} and will be public again from version {back['version']}. Reason: {back['reason']}")


def check_baseline(root, books, base, r, history=None, registers=None, ledgers=None):
    """Compare with what is published now. Nothing published may change or vanish unless that is declared."""
    base = Path(base)
    old = {b.id: b for b in discover(base)}
    new = {b.id: b for b in books}
    history = history or {i: [(o.version, o.fingerprint())] for i, o in old.items()}
    for i, n in new.items():
        past = history.get(i, [])
        if not past:
            continue
        top = max((v for v, _ in past), key=version_tuple)
        if n.fingerprint() not in {f for _, f in past}:
            if version_tuple(n.version) <= version_tuple(top):
                r.error(i, f"its files changed but the version did not go up (published {top}, here {n.version}).")
            if not any(h["version"] == top for h in n.history):
                r.error(i, f"“history” no longer mentions the published version {top}")
        elif version_tuple(n.version) < version_tuple(top):
            r.error(i, f"this is the older version {n.version}, but version {top} was already published. Upload the newest files again. "
                       "To go back on purpose, use “Publish the library” and type the earlier version, for example published/3.")
        elif i in old and version_tuple(old[i].version) < version_tuple(n.version):
            r.warn(i, f"version {n.version} was online before and the website went back to {old[i].version}. Publishing now puts {n.version} online again.")
    register = read_register(root, Report())
    gone = register.open_ids()
    if registers is None:
        registers = [Register.read(base)] if (base / "ledger" / "withdrawals.json").is_file() else []
    check_records(register, registers, history, new, r)
    old_ledger = {}
    for x in ledgers if ledgers is not None else [read_json(base / "ledger" / "identifiers.json")["identifiers"]]:
        old_ledger.update(x)
    ledger = read_json(Path(root) / "ledger" / "identifiers.json")["identifiers"]
    for i, e in old_ledger.items():
        if i not in ledger:
            r.error("ledger", f"{i} was removed. Identifiers are never removed or reused.")
        elif {k: ledger[i].get(k) for k in ("isbn", "year", "edition")} != {k: e.get(k) for k in ("isbn", "year", "edition")}:
            r.error("ledger", f"the record of {i} was changed. A different edition needs its own identifier.")
    changes = []
    for i in history:
        if i not in old and i not in new and i not in gone:
            r.error(i, "was published before but is missing here. If that is on purpose, add it to ledger/withdrawals.json.")
    for i, o in old.items():
        n = new.get(i)
        if n is None:
            if i in gone:
                changes.append(f"withdrawn: {i}")
            else:
                r.error(i, "is published now but is missing here. If that is on purpose, add it to ledger/withdrawals.json.")
            continue
        if n.fingerprint() == o.fingerprint():
            continue
        for p in {p["id"] for p in o.parts} - {p["id"] for p in n.parts} - gone:
            r.error(p, "is published now but is missing here. If that is on purpose, add it to ledger/withdrawals.json.")
        changes.append(f"changed: {i} {o.version} to {n.version}")
    changes += [f"new: {i} {new[i].version}" for i in new if i not in old]
    r.ok("Compared with the published version. " + ("; ".join(changes) if changes else "No book changed."))
    return history, {p.name for p in (base / "updates").glob("*.json")} if (base / "updates").is_dir() else set()


def published_history(root, tags):
    """Version and fingerprint of every book in every published version, oldest first."""
    git = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, check=True).stdout
    out = {}
    for tag in tags:
        for path in git("ls-tree", "-r", "--name-only", tag, "content").decode().splitlines():
            if path.endswith("/book.json"):
                raw = git("show", f"{tag}:{path}")
                data = json.loads(raw)
                out.setdefault(data["id"], []).append((data["version"], fingerprint_of(data, raw)))
    return out


def published_tags(root):
    out = subprocess.run(["git", "-C", str(root), "tag", "--list", "published/*"], capture_output=True, text=True, check=True).stdout.split()
    return sorted(out, key=lambda t: int(re.search(r"published/(\d+)", t)[1]))


def export_tag(root, tag, target):
    tar = subprocess.run(["git", "-C", str(root), "archive", tag, "content", "ledger"], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(target, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(target)
    up = subprocess.run(["git", "-C", str(root), "archive", tag, "updates"], capture_output=True)
    if up.returncode == 0:
        with tarfile.open(fileobj=io.BytesIO(up.stdout)) as t:
            t.extractall(target, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(target)


def published_ledgers(root, tags):
    """The identifiers registered in every published version."""
    out = []
    for t in tags:
        g = subprocess.run(["git", "-C", str(root), "show", f"{t}:ledger/identifiers.json"], capture_output=True)
        if g.returncode == 0:
            out.append(json.loads(g.stdout)["identifiers"])
    return out


def published_updates(root, tags):
    """Names of the update packages that were part of any published version."""
    names = set()
    for t in tags:
        g = subprocess.run(["git", "-C", str(root), "ls-tree", "--name-only", t, "updates/"], capture_output=True, text=True)
        names |= {Path(n).name for n in g.stdout.splitlines()}
    return names


def published_tools(root, tags):
    """The highest version of the tools that was ever published, or None."""
    found = []
    for t in tags:
        g = subprocess.run(["git", "-C", str(root), "show", f"{t}:tools/library.py"], capture_output=True, text=True)
        found += re.findall(r'^LIBRARY_VERSION = "(\d+\.\d+\.\d+)"', g.stdout, re.M)
    return max(found, key=version_tuple, default=None)


def check_tools(top, r):
    if top and version_tuple(LIBRARY_VERSION) < version_tuple(top):
        r.error("tools", f"these are the older library files of version {LIBRARY_VERSION}, but version {top} was already published. Upload the newest package again.")


def live_site_exists(url):
    """True, False (404) or an error. Used only when no published version is recorded in git."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/state.json", timeout=30) as f:
            return json.load(f).get("schema", "").startswith("ai-textbook-library/state")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise


def run(root=ROOT, baseline=None, baseline_git=False, live_url=None, going_back=False):
    r = Report()
    books = check_repository(root, r, going_back)
    history, base_updates, registers, ledgers = None, set(), None, None
    with tempfile.TemporaryDirectory() as tmp:
        if baseline_git:
            tags = published_tags(root)
            if tags:
                export_tag(root, tags[-1], tmp)
                baseline = tmp
                history = published_history(root, tags)
                registers = published_registers(root, tags)
                ledgers = published_ledgers(root, tags)
                check_tools(published_tools(root, tags), r)
                r.ok(f"Last published version: {tags[-1]}")
            elif live_url:
                try:
                    if live_site_exists(live_url):
                        r.error("publishing", "a library is already online at this address, but its record (the published/… tag) is missing. "
                                              "Nothing was published, to protect what is online.")
                    else:
                        r.ok("First publication: nothing is online yet.")
                except Exception as e:
                    r.error("publishing", f"could not check what is online now ({e}). Nothing was published. Try again later.")
            else:
                r.ok("No published version is recorded yet.")
        if baseline:
            history, base_updates = check_baseline(root, books, baseline, r, history, registers, ledgers)
            if registers is not None:
                base_updates |= published_updates(root, published_tags(root))
        check_updates(root, books, history, base_updates, r)
    for b in books:
        figs = sum(len(p["figures"]) for p in b.parts)
        r.ok(f"{b.id}: version {b.version}, {b.status}, {b.page_count} pages, {len([p for p in b.parts if p['kind'] != 'front'])} chapters, {figs} figures")
    for w in read_register(root, Report()).records:
        back = w.get("reinstated")
        r.ok(f"{w['id']}: withdrawn {w['date']}" + (f", back from version {back['version']}" if back else ". It stays off the website, the downloads and every earlier version"))
    return r, books


def main():
    a = argparse.ArgumentParser(description="Check the library before publishing.")
    a.add_argument("--root", default=str(ROOT))
    a.add_argument("--baseline")
    a.add_argument("--baseline-git", action="store_true")
    a.add_argument("--live-url")
    a.add_argument("--summary", help="also write the result to this file (Markdown)")
    o = a.parse_args()
    r, books = run(o.root, o.baseline, o.baseline_git, o.live_url)
    lines = []
    if r.errors:
        lines += [f"## Not ready: {len(r.errors)} problem(s) found", "", "Nothing was published. What is online now stays as it is.", ""]
        lines += [f"- ❌ {e}" for e in r.errors] + [""]
    else:
        lines += [f"## All checks passed: {len(books)} book(s) ready", ""]
    if r.warnings:
        lines += ["### Worth a look", ""] + [f"- ⚠️ {w}" for w in r.warnings] + [""]
    lines += ["### Details", ""] + [f"- {p}" for p in r.passed]
    text = "\n".join(lines) + "\n"
    print(text)
    if o.summary:
        with open(o.summary, "a", encoding="utf-8") as f:
            f.write(text)
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main())
