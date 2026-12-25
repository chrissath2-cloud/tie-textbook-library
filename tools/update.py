"""Make an update package that holds only what is new or changed.

  python tools/update.py state [FOLDER]
      show what a copy of the repository holds (books, versions, fingerprints)

  python tools/update.py make --old FOLDER --new FOLDER --name 2027-01-science-v --summary "Adds Science Standard Five" --out update.zip
      --old  a fresh copy of the repository (Code > Download ZIP on GitHub, then extract)
      --new  the same library with the new work added

The package is refused when the new library does not pass every check against the old one.
"""
import argparse
import datetime
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from library import ROOT, discover, sha256, state
from validate import run

SKIP = {".git", "_site", "_release", "__pycache__"}


def files(root):
    root = Path(root)
    return {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file() and not SKIP & set(p.relative_to(root).parts) and p.suffix != ".pyc"}


def make(old, new, name, summary, out, date=None):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,60}", name):
        raise SystemExit("--name may hold only small letters, digits and hyphens")
    a, b = files(old), files(new)
    r, _ = run(new, baseline=old)
    if r.errors:
        raise SystemExit("The update was not made. Fix these first:\n- " + "\n- ".join(r.errors))
    changed = sorted(p for p in b if p not in a or a[p].read_bytes() != b[p].read_bytes())
    removed = sorted(p for p in a if p not in b)
    if not changed and not removed:
        raise SystemExit("Nothing is new or changed.")
    was = {x.id: x for x in discover(old)}
    now = {x.id: x for x in discover(new)}
    made_for = {i: x.fingerprint() for i, x in was.items() if i not in now or now[i].fingerprint() != x.fingerprint()}
    manifest = {"schema": "ai-textbook-library/update/1", "name": name, "date": date or datetime.date.today().isoformat(), "summary": summary, "made_for": made_for,
                "adds": [i for i in now if i not in was], "changes": {i: [was[i].version, now[i].version] for i in now if i in was and now[i].fingerprint() != was[i].fingerprint()},
                "files": [{"path": p, "sha256": sha256(b[p].read_bytes()), "bytes": b[p].stat().st_size} for p in changed], "delete_by_hand": removed}
    text = json.dumps(manifest, ensure_ascii=False, indent=1) + "\n"
    how = [f"Update package: {name}", summary, "", "First extract this ZIP and open the folder UPLOAD-THESE. Then choose one way.", "",
           "WITH GITHUB DESKTOP",
           "1. Choose your repository. Press Fetch origin. If the button then says Pull origin, press it too.",
           "2. Open the menu Repository and choose Show in Explorer.",
           "3. Copy everything that is inside UPLOAD-THESE into the folder that opens. When Windows asks, choose Replace the files in the destination.",
           f"4. Go back to GitHub Desktop. The tab Changes shows {len(changed) + 1 + len(removed)} files{' after you deleted the files named below' if removed else ''}.",
           "5. Write a short message at the bottom left, press Commit to main, and then press Push origin.", "",
           "ON THE GITHUB WEBSITE",
           "1. Open your repository and choose Add file, then Upload files.",
           "2. Select everything inside UPLOAD-THESE and drag it onto the page. Keep the folders as they are.", "3. Write a short message and press Commit changes.", "",
           "AFTER BOTH WAYS",
           "1. On GitHub open Actions and wait until “Check the library” shows a green tick.", "2. In Actions choose “Publish the library” and press Run workflow. Leave the text box empty.",
           "3. When it has finished, wait ten minutes, choose “Check the live website” in Actions and press Run workflow.", ""]
    if removed:
        how += ["Also delete these files (on GitHub: open the file, then the ... menu, then Delete file):"] + ["  " + p for p in removed] + [""]
    count = len(changed) + 1                                # the package's own record is a file too
    how += [f"The folder UPLOAD-THESE holds {count} file{'s' if count != 1 else ''}: {len(changed)} new or changed, and the record of this update (updates/{name}.json). If the check shows a red cross, nothing changes on the website. Send the message from the check to whoever made this package."]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("HOW-TO-UPLOAD.txt", "\r\n".join(how))
        for p in changed:
            z.write(b[p], "UPLOAD-THESE/" + p)
        z.writestr(f"UPLOAD-THESE/updates/{name}.json", text)
    return manifest


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = a.add_subparsers(dest="do", required=True)
    q = s.add_parser("state")
    q.add_argument("folder", nargs="?", default=str(ROOT))
    m = s.add_parser("make")
    for x in ("old", "new", "name", "summary", "out"):
        m.add_argument("--" + x, required=True)
    o = a.parse_args()
    if o.do == "state":
        print(json.dumps(state(o.folder), indent=1))
        return
    man = make(o.old, o.new, o.name, o.summary, o.out)
    print(f"{o.out}: {len(man['files']) + 1} files to copy, with its own record. Adds {man['adds'] or 'no book'}; changes {man['changes'] or 'no book'}.")
    if len(man["files"]) + 1 > 100:
        print("More than 100 files: GitHub's upload page takes 100 at a time, so this needs GitHub Desktop or several uploads.")


if __name__ == "__main__":
    main()
