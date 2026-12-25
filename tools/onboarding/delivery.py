"""The last step: test the whole library with the new books, and make the update package, the private evidence and the report."""
import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from .base import ROOT, Stop, discover, expected_path, git, read_json, write_json

KEEP = ("identity.json", "sources.json", "pages.json", "text.txt", "draft.txt", "doubts.txt", "accepted.txt", "proof.json", "boxes.json", "boxes-used.json", "figures.json", "check.json", "steps.json", "audit-history.json")


def run(*a, cwd=ROOT):
    r = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, cwd=cwd, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return r.returncode, (r.stdout + r.stderr).strip()


def package(job, name, summary, out, repo="", date=None, say=print):
    """-> dict with the paths of the update ZIP, the evidence ZIP and the report"""
    import update
    from validate import run as validate
    date = date or datetime.date.today().isoformat()
    before, out = job.dir / "library-before", Path(out)
    done = [b for b in job.books() if b.load("steps.json", {}).get("make")]
    if not done:
        raise Stop("No book is finished yet. Run: onboard.py make --book N")
    waiting = [b for b in job.books() if b.key not in {x.key for x in done}]
    if (ROOT / ".git").exists() and git(ROOT, "rev-parse", "HEAD") != job.data["commit"]:
        raise Stop("The library folder has another commit than at the start. Work on one commit, so that the package fits what is online.")
    report, old, new = [], {b.id: b for b in discover(before)}, {b.id: b for b in discover(ROOT)}

    say("Checking every book")
    r, _ = validate(ROOT, baseline=before)
    if r.errors:
        raise Stop("The library does not pass its checks:\n- " + "\n- ".join(r.errors))
    report.append(f"Checks of the library: passed ({len(new)} books, {len(r.warnings)} notes)")
    mine = {b.id for b in done}
    touched = sorted(i for i in old if i not in mine and (i not in new or new[i].fingerprint() != old[i].fingerprint()))
    expected = {b.supersedes for i, b in new.items() if i in mine and b.data.get("supersedes")}
    if set(touched) - expected:
        raise Stop(f"Books changed that do not belong to this work: {', '.join(sorted(set(touched) - expected))}")
    same = [i for i in old if i not in touched and i not in mine]
    report.append(f"Books from before that stay unchanged, byte for byte: {len(same)}" + (f"; marked as superseded: {', '.join(touched)}" if touched else ""))

    say("Running the tests")
    code, text = run("-m", "unittest", "discover", "-s", "tools/tests")
    if code:
        raise Stop(f"The tests failed:\n{text[-1500:]}")
    report.append(f"Tests of the tools: {next((l for l in text.splitlines() if l.startswith('Ran ')), 'passed')}, all passed")

    say("Building the website twice, with the old and with the new library")
    base, sizes, listing = "http://localhost:8000/", {}, {}
    for what, folder in (("before", before), ("after", ROOT)):
        site = job.dir / "website" / what
        code, text = run(ROOT / "tools" / "build.py", "--root", folder, "--out", site, "--base-url", base, "--date", date)
        if code and discover(folder):
            raise Stop(f"The website could not be built ({what}):\n{text[-1500:]}")
        listing[what] = {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()}
        sizes[what] = sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
        report.append(f"Website {what}: {text.splitlines()[-1] if text else ''} ({sizes[what] / 1048576:.0f} MB)")
    gone = {p for p in listing["before"] - listing["after"] if not p.startswith("search/w/")}
    if gone:
        raise Stop(f"Addresses would disappear: {', '.join(sorted(gone)[:8])}")
    report.append(f"Addresses from before that still exist: all {len(listing['before'])}; new addresses: {len(listing['after'] - listing['before'])}")
    if sizes["after"] > 700 * 1048576:
        report.append("The website is over 700 MB. Start the next shelf before more books are added: see “When the website is almost full” in docs/ONBOARDING-PROTOCOL.md.")

    out.mkdir(parents=True, exist_ok=True)
    up = out / f"{name}_UPDATE_ONLY.zip"
    say("Making the update package and trying it on a copy of the old library")
    man = update.make(before, ROOT, name, summary, up, date)
    with tempfile.TemporaryDirectory() as tmp:
        trial = Path(tmp) / "library"
        shutil.copytree(before, trial)
        with zipfile.ZipFile(up) as z:
            for n in z.namelist():
                if n.startswith("UPLOAD-THESE/"):
                    p = trial / n[len("UPLOAD-THESE/"):]
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(z.read(n))
        a, b = update.files(trial), update.files(ROOT)
        a.pop(f"updates/{name}.json")
        wrong = [p for p in set(a) | set(b) if p not in a or p not in b or a[p].read_bytes() != b[p].read_bytes()]
        r, _ = validate(trial, baseline=before)
        if wrong or r.errors:
            raise Stop(f"The old library plus the package is not the new library: {', '.join(wrong[:5])} {'; '.join(r.errors[:3])}")
    report.append(f"Old library plus this package gives exactly the new library ({len(man['files']) + 1} files, {up.stat().st_size / 1048576:.1f} MB)")

    lines = [f"# {summary}", "", f"Made on {date}. Update package: {up.name}.", "", "## Books", ""]
    for b in done:
        d = new[b.id].data
        q = d["quality"]
        acc = q["accuracy_check"]
        ch = [p for p in d["parts"] if p["kind"] != "front"]
        lines += [f"### {d['identity']['title']}", "", f"- Identifier: {b.id}, version {d['version']}, ISBN {d['identity']['isbn'] or 'not stated'}", f"- {d['page_count']} pages, {len(ch)} chapters or sections, {q['figures_checked']} figures",
                  f"- Accuracy check: {acc['word_differences']} wrong words in {acc['words']:,} on {len(acc['pages'])} random pages (printed pages {', '.join(acc['pages'])}); {acc['numbers_units_negatives_differences']} wrong in {acc['numbers_units_negatives']} numbers, units and negatives"]
        lines += [f"- Limit: {x}" for x in q["limitations"]] + [f"- Library note, page {n['page']}: {n['note']}" for p in d["parts"] for n in p["notes"]][:40] + [""]
    if waiting:
        lines += ["## Not in this package", ""] + [f"- Book {b.key} ({b.load('identity.json', {}).get('title') or b.sources[0]['name']}): not finished. It stays private.{open_points(b)}" for b in waiting] + [""]
    for k, title in (("already_here", "Already in the library"), ("unused", "Files that were not used")):
        if job.data[k]:
            lines += [f"## {title}", ""] + [f"- {x}" for x in job.data[k]] + [""]
    lines += ["## Tests before delivery", ""] + [f"- {x}" for x in report] + ["", "These tests ran on a copy. The website changes only when the owner publishes. After that, “Check the live website” compares it with this library.", ""]
    rep = out / f"{name}_REPORT.md"
    rep.write_text("\n".join(lines), encoding="utf-8")
    ev = out / f"{name}_PRIVATE_EVIDENCE.zip"
    evidence(job, ev, rep)
    return dict(update=up, evidence=ev, report=rep, lines=report, files=len(man["files"]) + 1)


def open_points(book):
    """What an unfinished book still needs, above all its missing pages"""
    from . import scan
    d = book.load("pages.json")
    return "".join(f" {x}" for x in scan.missing_numbers(d["pages"], scan.numbers_not_used(book))) if d else ""


def evidence(job, target, *more):
    """What shows how the books were made. Not the originals and not the page pictures. This file is private."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(job.file, "job.json")
        for m in more:
            z.write(m, m.name)
        for b in job.books():
            for n in KEEP:
                if b.path(n).is_file():
                    z.write(b.path(n), f"books/{b.key}/{n}")
            for d in sorted(b.dir.glob("audit*")):
                for f in sorted(d.rglob("*")) if d.is_dir() else []:
                    if f.is_file() and f.suffix != ".png":
                        z.write(f, f"books/{b.key}/{f.relative_to(b.dir).as_posix()}")


def save(job, target):
    """Everything that took work, in one small file, for going on in another conversation"""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(job.dir.rglob("*")):
            rel = f.relative_to(job.dir).as_posix()
            if f.is_file() and rel.split("/")[0] not in ("originals", "library-before", "website", "tessdata") and "/look/" not in f"/{rel}" and "/build/" not in f"/{rel}":
                z.write(f, "work/" + rel)
        for b in job.books():                               # finished books are saved as they stand in the library folder
            if b.load("steps.json", {}).get("make"):
                folder = next(x.folder for x in discover(ROOT) if x.id == b.id)
                for f in sorted(folder.iterdir()):
                    z.write(f, f"finished/{f.relative_to(ROOT).as_posix()}")
    return target


def resume(job, progress, zips, say=print):
    """Go on with a saved state: the progress file, the same ZIP files as at the start, and a fresh copy of the library."""
    from . import intake, records
    if job.data is not None:
        raise Stop(f"{job.dir} is already in use. Choose an empty folder.")
    if not (ROOT / ".git").exists():
        raise Stop("Going on needs a clone of the repository (git clone), so that the old and the new library can be told apart.")
    job.dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(progress) as z:
        for n in z.namelist():
            if n.startswith("work/") and ".." not in Path(n).parts and not n.endswith("/"):
                p = job.dir / n[5:]
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(z.read(n))
        finished = [n for n in z.namelist() if n.startswith("finished/content/") and ".." not in Path(n).parts]
        for n in finished:
            p = ROOT / n[len("finished/"):]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(z.read(n))
    job.data = read_json(job.file)
    taken, unused = [], []
    fresh = job.dir / "originals-new"
    for f in zips:
        intake.unpack(f, fresh, taken, unused)
    have = {t["sha256"]: fresh / t["file"] for t in taken}
    (job.dir / "originals").mkdir(exist_ok=True)
    missing = []
    for b in job.books():
        for s in b.sources:
            if s["sha256"] in have:
                shutil.copy(have[s["sha256"]], job.dir / "originals" / s["file"])
            else:
                missing.append(s["name"])
    shutil.rmtree(fresh, ignore_errors=True)
    if missing:
        raise Stop(f"These originals are not in the ZIP files: {', '.join(missing)}. Give the same ZIP files as at the start.")
    job.data["commit"] = intake.library_before(job)
    for b in job.books():
        if b.load("steps.json", {}).get("make"):
            records.register(b, datetime.date.today().isoformat())
            records.names_in_taxonomy(b)
            old = read_json(ROOT / "content" / expected_path(b.id) / "book.json").get("supersedes")
            if old:
                records.supersede(old, b.id, datetime.date.today().isoformat())
        if b.path("audit", "key.json").is_file():
            b.path("audit", "typed").mkdir(exist_ok=True)
    write_json(job.file, job.data)
    say(f"Ready to go on with {len(job.books())} books.")
    return job


def new_shelf(target, name, main_name="All other books"):
    """An empty library with the same tools, for the time when the first website is full. -> Path"""
    target = Path(target)
    if target.exists() and any(target.iterdir()):
        raise Stop(f"{target} is not empty")
    shutil.copytree(ROOT, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git", "_site", "_release", "__pycache__", "content", "updates"))
    (target / "content").mkdir()
    lib = read_json(target / "library.json")
    from library import site_address
    here = lib.get("base_url") or main_address(site_address)
    lib.update(name=name, base_url="", shelves=[{"name": lib["name"], "holds": main_name, "url": here}] if here else [])
    write_json(target / "library.json", lib)
    old = here.rstrip("/").split("/")[-1]
    for f in [*target.glob("*.md"), *(target / "docs").glob("*.md")] if old and "." not in old else []:      # the guides name the new repository
        s = f.read_text(encoding="utf-8")
        f.write_text(s.replace(f"/{old}", f"/{target.name}").replace(f"`{old}`", f"`{target.name}`"), encoding="utf-8", newline="\n")
    ids = read_json(target / "ledger" / "identifiers.json")
    ids["identifiers"] = {}
    write_json(target / "ledger" / "identifiers.json", ids)
    reg = read_json(target / "ledger" / "withdrawals.json")
    reg["withdrawals"] = []
    write_json(target / "ledger" / "withdrawals.json", reg)
    return target


def main_address(site_address):
    if not (ROOT / ".git").exists():
        return ""
    m = re.search(r"github\.com[/:]([^/]+/[^/\s]+?)(?:\.git)?$", git(ROOT, "remote", "get-url", "origin"))
    return site_address("", m[1]) if m else ""

