"""From a ZIP to a list of books: safe unpacking, duplicates, and a first proposal of what each PDF is."""
import collections
import importlib.util
import io
import os
import re
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

from .base import OCR_LANGUAGE, ROOT, TIE, Stop, discover, git, read_json, sha256, tool, write_json

PACKAGES = {"pikepdf": "pikepdf", "PIL": "pillow", "numpy": "numpy", "cv2": "opencv-python-headless", "pypdfium2": "pypdfium2", "pdfplumber": "pdfplumber", "rapidocr_onnxruntime": "rapidocr-onnxruntime"}
LIMIT = 6 * 1024 ** 3


# ---------------------------------------------------------------- what this computer needs


def ocr_data(job_dir=None):
    """language code -> folder with its reading data"""
    out = {}
    if not tool("tesseract"):
        return out
    r = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True)
    m = re.search(r'"([^"]+)"', r.stdout + r.stderr)
    for x in (r.stdout + r.stderr).splitlines()[1:]:
        out[x.strip()] = m[1] if m else ""
    for d in [Path(job_dir) / "tessdata"] if job_dir else []:
        for f in d.glob("*.traineddata") if d.is_dir() else []:
            out[f.name.split(".")[0]] = str(d)
    return out


def setup(work, languages=("en", "sw"), install=False):
    """-> list of (what, state). With install, missing Python packages and reading data are fetched."""
    out, work = [], Path(work)
    missing = [p for m, p in PACKAGES.items() if not importlib.util.find_spec(m)]
    if missing and install:
        subprocess.run([os.sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", *missing], check=False)
        importlib.invalidate_caches()
        missing = [p for m, p in PACKAGES.items() if not importlib.util.find_spec(m)]
    out.append(("Python packages", "ready" if not missing else "missing: " + ", ".join(missing)))
    out.append(("Tesseract", "ready" if tool("tesseract") else "missing: install tesseract-ocr"))
    for lang in languages:
        code = OCR_LANGUAGE.get(lang, lang)
        if code not in ocr_data(work) and install and tool("npm"):
            fetch_data(code, work / "tessdata")
        out.append((f"Reading data for “{lang}” ({code})", "ready" if code in ocr_data(work) else "missing"))
    return out


def fetch_data(code, target):
    """The reading data of one language, from the npm package @tesseract.js-data/CODE"""
    import gzip
    target.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["npm", "pack", f"@tesseract.js-data/{code}", "--silent"], cwd=target, capture_output=True, text=True)
    for t in target.glob("*.tgz"):
        with tarfile.open(t) as z:
            m = max((m for m in z.getmembers() if m.name.endswith(".traineddata.gz")), key=lambda m: m.size, default=None)
            if m:
                (target / f"{code}.traineddata").write_bytes(gzip.decompress(z.extractfile(m).read()))
        t.unlink()
    return r.returncode == 0


# ---------------------------------------------------------------- unpacking


def unpack(path, target, taken, unused, depth=0):
    """PDF files of a ZIP under names of our own, so that no name in the ZIP can lead outside the folder."""
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise Stop(f"{getattr(path, 'name', path)} is not a complete ZIP file. Make it again and upload it once more.")
    with z:
        if sum(i.file_size for i in z.infolist()) > LIMIT:
            raise Stop("The ZIP holds more than 6 GB. Split it by standard.")
        for i in z.infolist():
            name = i.filename if i.flag_bits & 0x800 else i.filename.encode("cp437", "replace").decode("utf-8", "replace")
            p = PurePosixPath(name.replace("\\", "/"))
            if i.is_dir() or "__MACOSX" in p.parts or p.name.startswith("."):
                continue
            if i.flag_bits & 1:
                raise Stop("The ZIP has a password. Make a ZIP without a password.")
            if (i.external_attr >> 16) & 0o170000 == 0o120000:
                unused.append(f"{name} (a link, not a file)")
                continue
            if p.suffix.lower() == ".zip" and depth < 2:
                unpack(io.BytesIO(z.read(i)), target, taken, unused, depth + 1)
                continue
            raw = z.read(i) if p.suffix.lower() == ".pdf" else b""
            if b"%PDF-" not in raw[:1024]:
                unused.append(f"{name} ({'damaged PDF' if raw else 'not a PDF'})")
                continue
            s = sha256(raw)
            if s in {t["sha256"] for t in taken}:
                unused.append(f"{name} (the same file as {next(t['name'] for t in taken if t['sha256'] == s)})")
                continue
            f = f"{len(taken) + 1:02d}.pdf"
            target.mkdir(parents=True, exist_ok=True)
            (target / f).write_bytes(raw)
            taken.append({"file": f, "name": name, "sha256": s, "bytes": len(raw)})


def library_before(job):
    """The unchanged library, to compare with at the end: the last commit of the clone, or a copy of the folder."""
    before = job.dir / "library-before"
    if before.exists():
        shutil.rmtree(before)
    if (ROOT / ".git").exists():
        before.mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(git(ROOT, "archive", "HEAD", binary=True))) as t:
            t.extractall(before, filter="data")
        return git(ROOT, "rev-parse", "HEAD")
    shutil.copytree(ROOT, before, ignore=shutil.ignore_patterns(".git", "_site", "_release", "__pycache__"))
    return ""


def start(job, zips, say=print):
    import pikepdf
    if job.data is not None:
        raise Stop(f"{job.dir} is already in use. Run “onboard.py status” to go on, or choose another folder.")
    if (ROOT / ".git").exists() and git(ROOT, "status", "--porcelain"):
        raise Stop("The library folder has changes that are not committed. Start from a fresh copy of the repository.")
    taken, unused = [], []
    for z in zips:
        if not Path(z).is_file():
            raise Stop(f"{z} does not exist")
        unpack(z, job.dir / "originals", taken, unused)
    if not taken:
        raise Stop("No PDF was found. " + "; ".join(unused))
    here = {f["sha256"]: b for b in discover(ROOT) for f in b.source["files"] if f.get("sha256")}
    job.data = {"zips": [{"name": Path(z).name, "sha256": sha256(Path(z).read_bytes())} for z in zips], "unused": unused, "already_here": [], "commit": library_before(job)}
    n = 0
    for t in taken:
        f = job.dir / "originals" / t["file"]
        if t["sha256"] in here:
            b = here[t["sha256"]]
            job.data["already_here"].append(f"{t['name']} is already in the library as {b.id} version {b.version}")
            continue
        try:
            with pikepdf.open(f) as pdf:
                t["pages"] = len(pdf.pages)
        except pikepdf.PasswordError:
            unused.append(f"{t['name']} (needs a password)")
            continue
        except pikepdf.PdfError as e:
            unused.append(f"{t['name']} (cannot be opened: {e})")
            continue
        n += 1
        write_json(job.dir / "books" / str(n) / "sources.json", [t])
    job.save()
    for b in job.books():
        say(f"Looking at book {b.key}: {b.sources[0]['name']}, {b.sources[0]['pages']} pages")
        b.save("identity.json", propose(b))
    return job


# ---------------------------------------------------------------- what is this book?

STANDARD = {"en": ["one", "two", "three", "four", "five", "six", "seven"], "sw": ["kwanza", "pili", "tatu", "nne", "tano", "sita", "saba"]}
TYPE = [("tg", r"teacher.{0,2}s.{0,3}(?:guide|manual|handbook)|(?:kiongozi|mwongozo) (?:cha|wa) mwalimu"), ("pb", r"(?:pupil|student|learner).{0,2}s.{0,3}book|kitabu cha (?:mwanafunzi|kiada)"), ("syl", r"\bsyllabus\b|\bmuhtasari\b")]
COMMON = {"sw": {"ya", "wa", "na", "kwa", "ni", "katika", "za", "la", "cha", "vya"}, "en": {"the", "of", "and", "in", "to", "is", "a", "for", "are", "with"}, "fr": {"le", "la", "les", "des", "est", "et", "une", "dans", "vous", "je"}}


def isbns(text):
    """Every ISBN-13 with a correct check digit"""
    out = []
    for m in re.finditer(r"97[89](?:[ \-–]?[\dOoIl]){10}", text):
        d = re.sub(r"\D", "", m[0].translate(str.maketrans("OoIl", "0011")))
        if len(d) == 13 and sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(d)) % 10 == 0:
            out.append(re.sub(r"[ –]", "-", m[0]).translate(str.maketrans("OoIl", "0011")))
    return list(dict.fromkeys(out))


def level_in(text):
    t = text.lower()
    for k, pattern in (("en", r"standard[s]?\s+(\w+)(?:\s*(?:to|-|–|and)\s*(\w+))?"), ("sw", r"darasa\s+(?:la\s+)?(\w+)(?:\s*(?:hadi|-|–|na)\s*(?:la\s+)?(\w+))?")):
        roman = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7}
        n = lambda x: STANDARD[k].index(x) + 1 if x in STANDARD[k] else roman.get(x) or (int(x) if x and x.isdigit() and 0 < int(x) < 8 else None)
        hits = collections.Counter((n(m[1]), n(m[2]) if m[2] else None) for m in re.finditer(pattern, t) if n(m[1]))
        if hits:
            (a, b), _ = hits.most_common(1)[0]
            return f"std-{a:02d}" + (f"-{b:02d}" if b and b > a else "")
    return "pre-primary" if re.search(r"pre-?\s?primary|elimu ya awali|darasa la awali", t) else ""


def propose(book):
    """Fill in what the first and last pages show. It is a proposal: somebody has to look at the pages and confirm it."""
    from . import scan
    s = book.sources[0]
    look = [n for n in range(1, min(9, s["pages"] + 1))] + [n for n in range(max(9, s["pages"] - 1), s["pages"] + 1)]
    langs = [c for c in ("eng", "swa") if c in ocr_data(book.job.dir)]
    text = {}
    for n in look:
        im = scan.render(book, s["file"], n)
        text[n] = " ".join(w[0] for w in scan.tesseract(im, "+".join(langs), book.job.dir)) if langs else ""
    every, first = " ".join(text.values()), " ".join(text[n] for n in look[:4])
    seen = lambda fn: [n for n in look if fn(text[n])]
    count = {k: sum(w in v for w in re.findall(r"[a-zà-ÿ]+", every.lower())) for k, v in COMMON.items()}
    language = max(count, key=count.get) if any(count.values()) else "en"
    tax = read_json(ROOT / "taxonomy.json")
    subject = ""
    best = 0
    for key, names in tax["subjects"].items():
        for n in {names["en"], names["sw"]}:
            score = len(re.findall(rf"\b{re.escape(n.lower())}\b", first.lower())) * 10 + len(n) if n.lower() in first.lower() else 0
            if score > best:
                best, subject = score, key
    level = level_in(text[look[0]]) or level_in(first) or level_in(every)
    kind = next((k for k, p in TYPE if re.search(p, text[look[0]], re.I)), "") or next((k for k, p in TYPE if re.search(p, first, re.I)), "")
    num = isbns(every)
    years = collections.Counter(re.findall(r"(?:©|published|toleo|edition|reprint|institute of education|elimu tanzania)[^\n]{0,40}?\b(20[0-3]\d)\b", every, re.I))
    year = int(years.most_common(1)[0][0]) if years else None
    cert = re.search(r"(?:certificate|cheti)[^\n]{0,60}?\bNo\.?\s*:?\s*(\d{2,5})", every, re.I)
    name = tax["subjects"].get(subject, {"en": "", "sw": ""})
    notes = ["Look at the pages in the folder look/first and correct every line. Then set “confirmed” to true."]
    if subject in ("english", "kiswahili", "french", "arabic", "chinese"):
        notes.append("This is a language subject, so the language of the book does not show the medium of the school. Look for it on the cover or ask the owner.")
    if len(num) != 1:
        notes.append(f"ISBNs with a correct check digit: {', '.join(num) or 'none'}. Read it from the page.")
    for n in look:
        p = book.path("look", "first", f"{n:03d}.jpg")
        p.parent.mkdir(parents=True, exist_ok=True)
        scan.render(book, s["file"], n).save(p, quality=88)
    return {"confirmed": False, "notes": notes, "seen_on_pages": {"isbn": seen(lambda t: bool(isbns(t))), "standard": seen(lambda t: bool(level_in(t))), "certificate": seen(lambda t: bool(re.search("certificate|cheti", t, re.I)))},
            "title": "", "subject": subject, "subject_name": name.get("sw" if language == "sw" else "en", ""), "level": level, "medium": "both" if subject in tax.get("common_subjects", []) else {"en": "em", "sw": "km"}.get(language, "both"), "language": language, "type": kind, "name": None,
            "year": year, "edition": None, "edition_number": 1, "publication": None, "isbn": num[0] if num else None, "publisher": ("Taasisi ya Elimu Tanzania" if language == "sw" else "Tanzania Institute of Education") if TIE.search(every) else "",
            "copyright": "", "syllabus": None, "approval": {"number": cert[1], "date": "", "designation": ""} if cert else None, "cover_page": 1, "version": "1.0.0", "change": None, "parts": [], "limitations": []}


def relation(book):
    """How this book stands to the library: -> (kind, sentence, other identifier)"""
    from library import ID_RE, kind_key
    from withdrawals import Register
    i, bid = book.identity, book.id
    if not ID_RE.match(bid):
        raise Stop(f"identity.json does not give a valid identifier ({bid}). Check subject, level, medium, type and year.")
    ledger = read_json(ROOT / "ledger" / "identifiers.json")["identifiers"]
    if Register.read(ROOT).book(bid):
        return "stop", f"{bid} was withdrawn. Only the owner decides whether it comes back: see “Bringing a withdrawn book back” in docs/ADDING-CONTENT.md.", bid
    twin = next((k for k, v in ledger.items() if i["isbn"] and v.get("isbn") == i["isbn"] and k != bid), None)
    if twin:
        return "stop", f"The ISBN {i['isbn']} is already registered as {twin}. It is the same book: correct the identity, or process it as a new version of {twin}.", twin
    here = {b.id: b for b in discover(ROOT)}
    if bid in ledger:
        if ledger[bid].get("isbn") != i["isbn"] or ledger[bid].get("edition") != i["edition"]:
            return "stop", f"{bid} is registered with ISBN {ledger[bid].get('isbn')} and edition {ledger[bid].get('edition')}. This is another edition: set “edition_number” to the next free number.", bid
        return "version", f"{bid} is in the library with version {here[bid].version}. This becomes a new version of it." if bid in here else f"{bid} was registered before.", bid
    old = next((b for b in here.values() if b.status == "verified" and kind_key(b.id) == kind_key(bid)), None)
    if old:
        newer = (i["year"] or 0, int(i.get("edition_number") or 1)) >= (old.identity["year"] or 0, 1)
        return ("newer", f"A newer edition of {old.id}. The old one stays at its address and is marked as superseded.", old.id) if newer else ("older", f"An older edition than {old.id}. It is added as superseded.", old.id)
    return "new", f"New in the library: {bid}", None


def check_identity(book):
    """-> list of things that are missing or impossible"""
    i, tax = book.identity, read_json(ROOT / "taxonomy.json")
    out = [f"“{k}” is empty" for k in ("title", "subject", "subject_name", "level", "medium", "language", "type", "publisher", "copyright", "publication") if not i.get(k)]
    if not i.get("confirmed"):
        out.append("“confirmed” is still false. Compare every line with the pages in look/first first.")
    if i.get("isbn") and not isbns(i["isbn"]):
        out.append(f"the ISBN {i['isbn']} has a wrong check digit. Read it again on the page.")
    if i.get("type") and i["type"] not in tax["resource_types"] and not i.get("type_names"):
        out.append(f"the type “{i['type']}” is new. Add “type_names”: {{\"en\": …, \"sw\": …}}")
    if i.get("subject") and i["subject"] not in tax["subjects"] and not i.get("subject_names"):
        out.append(f"the subject “{i['subject']}” is new. Add “subject_names”: {{\"en\": …, \"sw\": …}}")
    if i.get("level") and i["level"] not in tax["levels"] and i["level"].split("-")[0] not in tax["levels"] and not i.get("level_names"):
        out.append(f"the level “{i['level']}” is new. Add “level_names”: {{\"en\": …, \"sw\": …}} for “{i['level'].split('-')[0]}”")
    if i.get("publisher") and not TIE.search(i["publisher"]) and len(i.get("permission") or "") < 20:
        out.append(f"“{i['publisher']}” is not the Tanzania Institute of Education. The permission of this library covers TIE only. Ask the owner whether a written permission exists, and write it into “permission” (from whom, date, what it allows). This sentence is shown on the pages of the book")
    if i.get("medium") not in tax["mediums"]:
        out.append("the medium must be em, km or both")
    if i.get("subject") in tax.get("common_subjects", []) and i.get("medium") != "both":
        out.append("this subject is common to all schools: the medium must be both")
    return out
