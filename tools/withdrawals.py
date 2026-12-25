"""Resources that were taken off the library, and how they may come back.

ledger/withdrawals.json holds one record for each withdrawal. A record is never deleted. While it is open, the
resource stays out of the checks, the website, the downloads and every earlier version that is published again.

  python tools/withdrawals.py list
  python tools/withdrawals.py withdraw  --id ID --reason "..."                       take a book or chapter off
  python tools/withdrawals.py reinstate --id ID --reason "..." --version 1.1.0       allow it again from this version
  python tools/withdrawals.py go-back   --tag published/3 --out FOLDER               used by the publishing button
  python tools/withdrawals.py guard     --site _site                                 used by the publishing button
"""
import argparse
import datetime
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from library import ID_RE, ROOT, Book, discover, expected_path, read_json, sha256, version_tuple

PART_RE = re.compile(r"^(?P<book>.+)-(?P<part>ch-\d{2}|sec-\d{2}|front)$")
NOTICE = '<meta name="library-notice" content="withdrawn">'
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VERSION = re.compile(r"^\d+\.\d+\.\d+$")


def book_of(item):
    """'x-pb-2024-ch-03' -> ('x-pb-2024', 'ch-03');  'x-pb-2024' -> ('x-pb-2024', None)"""
    if ID_RE.match(item or ""):
        return item, None
    m = PART_RE.match(item or "")
    return (m["book"], m["part"]) if m and ID_RE.match(m["book"]) else (None, None)


def key(record):
    return record.get("id"), record.get("date"), record.get("reason")


class Register:
    """Answers one question: may this resource, in this version, be public?"""

    def __init__(self, records=()):
        self.records = [r for r in records]

    @classmethod
    def read(cls, root):
        p = Path(root) / "ledger" / "withdrawals.json"
        return cls(read_json(p)["withdrawals"])

    def merged(self, *others):
        """This register plus every record that only another register knows. Nothing is ever dropped."""
        mine = {key(r) for r in self.records}
        out = list(self.records)
        for o in others:
            for r in o.records:
                if key(r) not in mine:
                    mine.add(key(r))
                    out.append(r)
        return Register(out)

    @staticmethod
    def _open(record, version):
        back = record.get("reinstated")
        return not back or version is None or version_tuple(version) < version_tuple(back["version"])

    def book(self, book_id, version=None):
        """The record that keeps this version of the book off the library, or None.
        Without a version: a record that has not been closed at all."""
        for r in self.records:
            if r["id"] == book_id and (self._open(r, version) if version else not r.get("reinstated")):
                return r
        return None

    def parts(self, book_id, version=None):
        """Chapter identifiers of this book that must stay off in this version."""
        return {r["id"] for r in self.records
                if book_of(r["id"])[0] == book_id and r["id"] != book_id and (self._open(r, version) if version else not r.get("reinstated"))}

    def open_ids(self):
        return {r["id"] for r in self.records if not r.get("reinstated")}

    def download_blocked(self, book_id, version):
        """May the ZIP and the whole-book PDF of this version be public? A ZIP made before a chapter was
        taken out still holds that chapter."""
        if self.book(book_id, version):
            return True
        for r in self.records:
            b, part = book_of(r["id"])
            if b != book_id or not part:
                continue
            gone = version_tuple(version) < version_tuple(r["removed_in"])
            back = r.get("reinstated")
            if gone and not (back and version_tuple(version) >= version_tuple(back["version"])):
                return True
        return False


def record_errors(records):
    """Form of ledger/withdrawals.json"""
    out, seen = [], set()
    for n, r in enumerate(records, 1):
        where = f"record {n}"
        if not isinstance(r, dict):
            out.append(f"{where} is not a record")
            continue
        where = r.get("id") or where
        b, part = book_of(r.get("id"))
        if not b:
            out.append(f"{where}: “id” is not the identifier of a book or chapter")
        if not DATE.match(str(r.get("date", ""))):
            out.append(f"{where}: “date” must look like 2027-03-01")
        if len(str(r.get("reason") or "").strip()) < 3:
            out.append(f"{where}: “reason” is missing")
        if part and not VERSION.match(str(r.get("removed_in", ""))):
            out.append(f"{where}: “removed_in” must name the first version of the book without this chapter")
        for f in set(r) - {"id", "title", "date", "reason", "removed_in", "reinstated"}:
            out.append(f"{where}: “{f}” is not a known field")
        back = r.get("reinstated")
        if back is not None:
            if not isinstance(back, dict) or not DATE.match(str(back.get("date", ""))) or len(str(back.get("reason") or "").strip()) < 3 or not VERSION.match(str(back.get("version", ""))):
                out.append(f"{where}: “reinstated” needs a date, a reason and the version from which the resource may be public again")
            elif back["date"] < str(r.get("date", "")):
                out.append(f"{where}: it cannot come back before it was withdrawn")
        if key(r) in seen:
            out.append(f"{where}: the same record is written twice")
        seen.add(key(r))
    return out


# ---------------------------------------------------------------- changing a copy of the library


def without_parts(data, blocked):
    """book.json as it looks when some chapters are taken out"""
    d = json.loads(json.dumps(data))
    d["parts"] = [p for p in d["parts"] if p["id"] not in blocked]
    d["page_count"] = sum(len(p["pages"]) for p in d["parts"])
    d["quality"]["pages_checked"] = d["page_count"]
    if "figures_checked" in d["quality"]:
        d["quality"]["figures_checked"] = sum(len(p["figures"]) for p in d["parts"])
    return d


def write_book(folder, data):
    Path(folder, "book.json").write_bytes(json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")


def cut_parts(folder, blocked):
    """Take chapters out of a book folder: their files, their figures and their lines in book.json."""
    folder = Path(folder)
    old = read_json(folder / "book.json")
    d = without_parts(old, blocked)
    for p in old["parts"]:
        if p["id"] in blocked:
            for f in p["files"].values():
                (folder / f["name"]).unlink(missing_ok=True)
    pack = d.get("figures_pack")
    if pack:
        keep = {f["file"] for p in d["parts"] for f in p["figures"]} | ({pack["cover"]["file"]} if pack.get("cover") else set())
        buf = io.BytesIO()
        with zipfile.ZipFile(folder / pack["name"]) as a, zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as b:
            for i in a.infolist():
                if i.filename in keep:
                    b.writestr(i, a.read(i.filename))
        raw = buf.getvalue()
        (folder / pack["name"]).write_bytes(raw)
        pack.update(files=len(keep), bytes=len(raw), sha256=sha256(raw))
    write_book(folder, d)
    return d


def set_version(folder, version, summary, date=None):
    """Give a book a new version everywhere it is written: book.json, every Markdown file and every citation."""
    folder = Path(folder)
    d = read_json(folder / "book.json")
    old, date = d["version"], date or datetime.date.today().isoformat()
    new_cite = lambda s: re.sub(rf"\b(version|toleo) {re.escape(old)}(?=\.)", rf"\g<1> {version}", s)
    d.update(version=version, processed=date, citation=new_cite(d["citation"]))
    d["history"].insert(0, {"version": version, "date": date, "summary": summary})
    for p in d["parts"]:
        p["citation"] = new_cite(p["citation"])
        f = p["files"]["markdown"]
        head, mark, body = (folder / f["name"]).read_text(encoding="utf-8").partition("\n---\n")
        head = re.sub(r'^resource_version: .*$', f'resource_version: "{version}"', head, flags=re.M)
        head = re.sub(r'^processed: .*$', f'processed: "{date}"', head, flags=re.M)
        raw = (new_cite(head) + mark + body).encode("utf-8")
        (folder / f["name"]).write_bytes(raw)
        f.update(bytes=len(raw), sha256=sha256(raw))
    write_book(folder, d)
    return d


def prune(root, register):
    """Remove everything withdrawn from a copy of the library. -> (books taken out, {book: chapters taken out})"""
    root, gone, cut = Path(root), [], {}
    for b in discover(root):
        if register.book(b.id, b.version):
            shutil.rmtree(b.folder)
            gone.append(b.id)
            continue
        parts = register.parts(b.id, b.version) & {p["id"] for p in b.parts}
        if parts:
            cut_parts(b.folder, parts)
            cut[b.id] = sorted(parts)
    return gone, cut


def save(root, records):
    p = Path(root) / "ledger" / "withdrawals.json"
    d = read_json(p)
    d["withdrawals"] = records
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def withdraw(root, item, reason, date=None):
    root, date = Path(root), date or datetime.date.today().isoformat()
    b, part = book_of(item)
    here = {x.id: x for x in discover(root)}
    if b not in here:
        raise SystemExit(f"{b or item} is not in content/")
    book = here[b]
    rec = {"id": item, "title": book.identity["title"], "date": date, "reason": reason}
    if part:
        p = next((p for p in book.parts if p["id"] == item), None)
        if not p:
            raise SystemExit(f"{item} is not in this book")
        major, minor, _ = version_tuple(book.version)
        rec["title"] += f". {p['label']}: {p['title']}" if p["label"] else f". {p['title']}"
        rec["removed_in"] = f"{major}.{minor + 1}.0"
        cut_parts(book.folder, {item})
        set_version(book.folder, rec["removed_in"], f"Withdrawn: {p['label'] or p['title']}.", date)
    else:
        shutil.rmtree(book.folder)
    save(root, Register.read(root).records + [rec])
    return rec


def reinstate(root, item, reason, version, date=None):
    """Close the open record. The book, with its new version, must already be in content/."""
    recs = Register.read(root).records
    rec = next((r for r in recs if r["id"] == item and not r.get("reinstated")), None)
    if not rec:
        raise SystemExit(f"{item} is not withdrawn")
    if not VERSION.match(version):
        raise SystemExit("--version must look like 1.1.0")
    rec["reinstated"] = {"date": date or datetime.date.today().isoformat(), "reason": reason, "version": version}
    save(root, recs)
    return rec


# ---------------------------------------------------------------- publishing


def git(root, *a):
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, check=True).stdout


def published_registers(root, tags):
    """The withdrawal records of every published version."""
    out = []
    for t in tags:
        r = subprocess.run(["git", "-C", str(root), "show", f"{t}:ledger/withdrawals.json"], capture_output=True)
        if r.returncode == 0:
            out.append(Register(json.loads(r.stdout)["withdrawals"]))
    return out


def earlier(root, tag, out):
    """The files of a published version, without anything that was withdrawn since."""
    from validate import published_tags
    root, out = Path(root), Path(out)
    if not re.fullmatch(r"published/\d+", tag) or tag not in published_tags(root):
        raise SystemExit(f"{tag} does not exist. Look under Code > Tags for the names, for example published/3.")
    try:
        register = Register.read(root)
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(f"ledger/withdrawals.json cannot be read ({e}). Repair it first, so that nothing withdrawn comes back.")
    bad = record_errors(register.records)
    if bad:
        raise SystemExit("ledger/withdrawals.json has mistakes. Repair them first:\n- " + "\n- ".join(bad))
    register = register.merged(*published_registers(root, published_tags(root)))
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(git(root, "archive", tag))) as t:
        t.extractall(out, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(out)
    gone, cut = prune(out, register)
    save(out, register.records)
    return register, gone, cut


def go_back(root, tag, out):
    """Prepare an earlier published version for publishing again, without anything that was withdrawn since."""
    from validate import run
    register, gone, cut = earlier(root, tag, out)
    if not discover(out):
        raise SystemExit(f"Every book in {tag} was withdrawn later. Nothing was published.")
    r, books = run(out, going_back=True)
    if r.errors:
        raise SystemExit("The earlier version did not pass the checks. Nothing was published:\n- " + "\n- ".join(r.errors))
    lines = [f"## Going back to {tag}", "", *[f"- {b.id}: version {b.version}" for b in books]]
    lines += [f"- Left out, because it was withdrawn: {i}" for i in gone] + [f"- Left out of {b}, because it was withdrawn: {', '.join(p)}" for b, p in cut.items()]
    return register, gone, cut, "\n".join(lines) + "\n"


def guard(site, register, books=None):
    """Last look at a finished website: nothing withdrawn may be in it, whatever program built it."""
    site, bad = Path(site), []
    st = read_json(site / "state.json")["books"] if (site / "state.json").is_file() else {}
    names = [p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()]
    for item in {r["id"] for r in register.records}:
        b, part = book_of(item)
        version = st.get(b, {}).get("version")
        if part is None:
            if version and not register.book(b, version):
                continue                                    # properly reinstated
            if not version and not register.book(b):
                continue
        elif version and item not in register.parts(b, version):
            continue
        elif not version and not register.book(b):
            continue
        folder = expected_path(b) + "/" + (part + "/" if part else "")
        for n in names:
            inside = n.startswith(folder)
            named = re.search(rf"(^|/){re.escape(item)}(?![a-z0-9]|-e\d)", n)
            if inside and n == folder + "index.html" and NOTICE in (site / n).read_text(encoding="utf-8"):
                continue
            if inside or named:
                bad.append(n)
        for n in ("catalog.json", "index.json", "llms.txt", "sitemap.xml", "search/index.json", "state.json"):
            f = site / n
            if f.is_file() and re.search(rf"{re.escape(item)}(?![a-z0-9]|-e\d)|/{re.escape(folder)}", f.read_text(encoding="utf-8")):
                bad.append(f"{n} mentions {item}")
    return sorted(set(bad))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--root", default=str(ROOT))
    s = a.add_subparsers(dest="do", required=True)
    s.add_parser("list")
    for name in ("withdraw", "reinstate"):
        q = s.add_parser(name)
        q.add_argument("--id", required=True)
        q.add_argument("--reason", required=True)
        q.add_argument("--date")
        if name == "reinstate":
            q.add_argument("--version", required=True)
    q = s.add_parser("go-back")
    q.add_argument("--tag", required=True)
    q.add_argument("--out", required=True)
    q.add_argument("--summary")
    q.add_argument("--cut-list", help="write the identifiers of shortened books here")
    q = s.add_parser("guard")
    q.add_argument("--site", required=True)
    o = a.parse_args()
    if o.do == "list":
        for r in Register.read(o.root).records:
            back = r.get("reinstated")
            print(f"{r['id']}: withdrawn {r['date']} ({r['reason']})" + (f"; back from version {back['version']} on {back['date']}" if back else ""))
    elif o.do == "withdraw":
        print(json.dumps(withdraw(o.root, o.id, o.reason, o.date), ensure_ascii=False, indent=1))
    elif o.do == "reinstate":
        print(json.dumps(reinstate(o.root, o.id, o.reason, o.version, o.date), ensure_ascii=False, indent=1))
    elif o.do == "go-back":
        _, _, cut, text = go_back(o.root, o.tag, o.out)
        print(text)
        if o.summary:
            with open(o.summary, "a", encoding="utf-8") as f:
                f.write(text)
        if o.cut_list:
            Path(o.cut_list).write_text("\n".join(cut), encoding="utf-8")
    else:
        from validate import published_tags
        reg = Register.read(o.root)
        try:
            reg = reg.merged(*published_registers(o.root, published_tags(o.root)))
        except (OSError, subprocess.CalledProcessError):
            pass                                            # not a git folder: the ledger alone counts
        bad = guard(o.site, reg)
        if bad:
            raise SystemExit("Withdrawn material was found in the website. Nothing was published:\n- " + "\n- ".join(bad[:40]))
        print("Nothing withdrawn is in the website.")


if __name__ == "__main__":
    main()
