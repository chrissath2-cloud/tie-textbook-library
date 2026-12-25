"""Shared code for the Athanas Inspires AI Textbook Library tools.

Only the Python standard library is used, so the tools run on GitHub and on any
computer with Python 3.9 or newer, with nothing to install.
"""
import hashlib
import json
import re
import zlib
from pathlib import Path

LIBRARY_VERSION = "1.0.2"          # version of the tools, pages and guides; books have their own versions
ROOT = Path(__file__).resolve().parent.parent
PUBLIC_STATUSES = ("verified", "superseded")
# {subject}-{level}-{medium}-{type}-{year}. Which subjects, levels, mediums and types exist is written in taxonomy.json, not here.
# A resource that is not the only one of its kind has a name after the type: science-std-04-em-ref-atlas-2024.
ID_RE = re.compile(
    r"^(?P<subject>[a-z]+(?:-[a-z]+)*?)-(?P<level>[a-z]{3,4}-\d{2}(?:-\d{2})?|pre-primary)-"
    r"(?P<medium>em|km|both)-(?P<type>[a-z]{2,4})(?:-(?P<name>[a-z][a-z0-9]*(?:-[a-z][a-z0-9]*)*?))?-(?P<year>\d{4}|nd)(?P<ed>-e[2-9])?$"
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def version_tuple(v):
    return tuple(int(x) for x in str(v).split("."))


def expected_path(book_id):
    """content folder for an identifier: science-std-04-em-pb-2024 -> science/em/std-04/pb-2024"""
    m = ID_RE.match(book_id)
    if not m:
        return None
    return f"{m['subject']}/{m['medium']}/{m['level']}/{m['type']}-{m['name'] + '-' if m['name'] else ''}{m['year']}{m['ed'] or ''}"


def kind_key(book_id):
    """What an identifier is an edition of: everything but the year. Two current editions of the same thing are not allowed."""
    return re.sub(r"-(\d{4}|nd)(-e\d)?$", "", book_id)


def listed_files(data):
    """name -> expected sha256 of every file that a book.json lists"""
    out = {}
    for part in data.get("parts", []):
        for f in part.get("files", {}).values():
            out[f["name"]] = f["sha256"]
    pack = data.get("figures_pack")
    if pack:
        out[pack["name"]] = pack["sha256"]
    return out


def fingerprint_of(data, raw):
    """One value that changes whenever anything in a book changes."""
    lines = [f"{n} {s}" for n, s in sorted(listed_files(data).items())]
    lines.append("book.json " + sha256(raw))
    return sha256("\n".join(lines).encode())


class Book:
    def __init__(self, folder, root):
        self.folder = Path(folder)
        self.rel = self.folder.relative_to(Path(root) / "content").as_posix()
        self.data = read_json(self.folder / "book.json")

    def __getattr__(self, name):
        try:
            return self.data[name]
        except KeyError:
            raise AttributeError(name)

    @property
    def listed_files(self):
        return listed_files(self.data)

    def fingerprint(self):
        return fingerprint_of(self.data, (self.folder / "book.json").read_bytes())


def discover(root=ROOT):
    """Every content/**/book.json, in a stable order. New folders are found by themselves."""
    base = Path(root) / "content"
    return [Book(p.parent, root) for p in sorted(base.rglob("book.json"))]


def state(root=ROOT, only=None):
    """What the library holds. Published as state.json and used to check later updates."""
    books = {
        b.id: {"path": b.rel, "version": b.version, "status": b.status, "fingerprint": b.fingerprint()}
        for b in discover(root) if only is None or b.id in only
    }
    text = "\n".join(f"{i} {v['fingerprint']}" for i, v in sorted(books.items()))
    return {"schema": "ai-textbook-library/state/1", "fingerprint": sha256(text.encode()), "books": books}


# ---------------------------------------------------------------- small checks


def isbn13_ok(isbn):
    d = re.sub(r"[^0-9]", "", isbn or "")
    return len(d) == 13 and sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(d)) % 10 == 0


def pdf_page_count(data):
    """Page count of a PDF, read without any extra package. None when it cannot be read."""
    counts = [int(x) for x in re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", data)]
    counts += [int(x) for x in re.findall(rb"/Count\s+(\d+)[^>]*?/Type\s*/Pages\b", data)]
    for m in re.finditer(rb"/Type\s*/ObjStm.*?stream\r?\n", data, re.S):
        try:
            raw = zlib.decompressobj().decompress(data[m.end():])
        except zlib.error:
            continue
        for obj in re.findall(rb"<<(?:(?!<<|>>).)*?/Type\s*/Pages\b(?:(?!<<|>>).)*?>>", raw, re.S):
            c = re.search(rb"/Count\s+(\d+)", obj)
            if c:
                counts.append(int(c[1]))
    return max(counts) if counts else None


def schema_errors(value, schema, root_schema=None, where="book.json"):
    """The part of JSON Schema that schemas/book.schema.json uses."""
    root_schema = root_schema or schema
    if "$ref" in schema:
        schema = root_schema["$defs"][schema["$ref"].split("/")[-1]]
    out = []
    kinds = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool, "null": type(None)}
    if "enum" in schema and value not in schema["enum"]:
        return [f"{where}: “{value}” is not one of {', '.join(map(str, schema['enum']))}"]
    if "type" in schema:
        want = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        ok = any(isinstance(value, kinds[t]) and not (t == "integer" and isinstance(value, bool)) for t in want)
        if not ok:
            return [f"{where}: expected {' or '.join(want)}"]
    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{where}: “{value}” does not have the right form")
        if len(value) < schema.get("minLength", 0):
            out.append(f"{where}: too short")
    if isinstance(value, int) and not isinstance(value, bool) and value < schema.get("minimum", value):
        out.append(f"{where}: must be at least {schema['minimum']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for k in schema.get("required", []):
            if k not in value:
                out.append(f"{where}: “{k}” is missing")
        for k, v in value.items():
            if k in props:
                out += schema_errors(v, props[k], root_schema, f"{where} › {k}")
            elif schema.get("additionalProperties") is False:
                out.append(f"{where}: “{k}” is not a known field")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", len(value)):
            out.append(f"{where}: wrong number of items")
        if "items" in schema:
            for i, v in enumerate(value):
                out += schema_errors(v, schema["items"], root_schema, f"{where} [{i + 1}]")
    return out


# Any printed-page mark, short or long, English or Kiswahili: [Page 16], [Ukurasa 16 | ukurasa wa PDF 1 | ...]. Also published in every index.json.
PRINTED_PAGE = r"\[(?:Page|Ukurasa) ([0-9]+|[ivxlc]+)(?: \|[^\]]*)?\]"


# How the library marks its own words: descriptions, notes and explanations. Books of other publishers than TIE have the general form.
NOT_PRINTED = r"not TIE text|not the publisher’s text|si maandishi ya TET|si maandishi ya mchapishaji"
TIE = re.compile(r"tanzania\s+institute\s+of\s+education|taasisi\s+ya\s+elimu\s+tanzania|\bTIE\b|\bTET\b", re.I)


def site_address(fixed, repo):
    """The public address: the fixed one from library.json, or the one GitHub Pages gives to a repository."""
    if fixed:
        base = fixed
    else:
        owner, name = repo.split("/")
        base = f"https://{owner.lower()}.github.io/" + ("" if name.lower() == f"{owner.lower()}.github.io" else f"{name}/")
    if base.startswith("http://") and not re.match(r"http://(localhost|127\.0\.0\.1)", base):
        base = "https://" + base[7:]
    return base.rstrip("/") + "/"


PAGE_MARK = re.compile(r"^\*\*\[(?P<label>[^|\]]+?) \| [^|\]]+? (?P<pdf>\d+) \| (?P<src>[^\]]+?)\]\*\*$", re.M)


def split_front_matter(md):
    """-> (dict of simple values, body)"""
    m = re.match(r"---\n(.*?)\n---\n", md, re.S)
    if not m:
        return {}, md
    meta = {}
    for line in m[1].split("\n"):
        k, _, v = line.partition(": ")
        try:
            meta[k] = json.loads(v)
        except ValueError:
            meta[k] = v
    return meta, md[m.end():]
