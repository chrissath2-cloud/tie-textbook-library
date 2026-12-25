"""Make the downloads: one ZIP and one whole-book PDF for each book, kept on GitHub Releases.

  python tools/package.py                 make them in _release/
  python tools/package.py --publish       also put new ones on GitHub Releases (used by the publishing button)
  python tools/package.py --hide-withdrawn  take the downloads of withdrawn books offline (used by the publishing button)

The site links to a download only after GitHub confirms that the file is there and public.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from library import PUBLIC_STATUSES, ROOT, discover
from withdrawals import Register, published_registers


def make(book, out):
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{book.id}-v{book.version}"
    z = out / f"{stem}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as f:
        for n in ["book.json"] + sorted(book.listed_files):
            info = zipfile.ZipInfo(f"{book.id}/{n}", (2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            f.writestr(info, (book.folder / n).read_bytes())
    files = {"zip": z}
    if shutil.which("qpdf"):
        whole = out / f"{stem}-whole-book.pdf"
        parts, last = [], []
        for p in book.parts:
            f, n = str(book.folder / p["files"]["pdf"]["name"]), len(p["pages"])
            if p["kind"] == "front" and n > 1 and p["pages"][-1]["printed"] == "back cover":
                parts += [f, f"1-{n - 1}"]
                last = [f, str(n)]
            else:
                parts += [f, "1-z"]
        parts += last
        r = subprocess.run(["qpdf", "--empty", "--pages", *parts, "--", str(whole)], capture_output=True, text=True)
        if r.returncode in (0, 3) and whole.is_file():
            files["whole"] = whole
        else:
            print(f"{book.id}: no whole-book PDF ({r.stderr.strip()[:200]})")
    return files


def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def full_register(root, ledger_root):
    """Withdrawals from the newest ledger, and from every published version in case a line was lost."""
    reg = Register.read(ledger_root)
    try:
        from validate import published_tags
        reg = reg.merged(*published_registers(ledger_root, published_tags(ledger_root)))
    except (OSError, subprocess.CalledProcessError):
        pass                                                # not a git folder
    return reg if Path(root) == Path(ledger_root) else reg.merged(Register.read(root))


def hide_withdrawn(register):
    """Turn every release that holds withdrawn material into a draft. Only the owner can see a draft."""
    r = gh("release", "list", "--limit", "1000", "--json", "tagName,isDraft")
    if r.returncode:
        raise SystemExit(f"::error::The list of downloads could not be read: {r.stderr.strip()[:300]}")
    failed = []
    for x in json.loads(r.stdout or "[]"):
        m = re.fullmatch(r"(.+)-v(\d+\.\d+\.\d+)", x["tagName"])
        if not m or x["isDraft"] or not register.download_blocked(m[1], m[2]):
            continue
        gh("release", "edit", x["tagName"], "--draft=true")
        v = gh("release", "view", x["tagName"], "--json", "isDraft")
        if v.returncode == 0 and json.loads(v.stdout).get("isDraft"):
            print(f"{x['tagName']}: taken offline, because it holds withdrawn material")
        else:
            failed.append(x["tagName"])
    if failed:
        raise SystemExit("::error::These downloads hold withdrawn material and are still public: " + ", ".join(failed) + ". Open Releases on GitHub and delete them by hand.")
    print("No public download holds withdrawn material.")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--root", default=str(ROOT))
    a.add_argument("--out", default=None)
    a.add_argument("--publish", action="store_true")
    a.add_argument("--target", default="")
    a.add_argument("--hide-withdrawn", action="store_true")
    a.add_argument("--ledger", default=None, help="folder of the newest library, when --root is an earlier version")
    a.add_argument("--skip-file", help="file with identifiers that get no downloads, one on each line")
    o = a.parse_args()
    register = full_register(o.root, o.ledger or o.root)
    if o.hide_withdrawn:
        hide_withdrawn(register)
        return
    skip = set(Path(o.skip_file).read_text(encoding="utf-8").split()) if o.skip_file and Path(o.skip_file).is_file() else set()
    out = Path(o.out) if o.out else Path(o.root) / "_release"
    found = {}
    for b in discover(o.root):
        if b.status not in PUBLIC_STATUSES:
            continue
        if b.id in skip or register.download_blocked(b.id, b.version) or register.parts(b.id, b.version) & {p["id"] for p in b.parts}:
            print(f"{b.id}: no download, because it holds or held withdrawn material")
            continue
        tag = f"{b.id}-v{b.version}"
        have = None
        if o.publish:
            r = gh("release", "view", tag, "--json", "assets,isDraft")
            have = None
            if r.returncode == 0:
                d = json.loads(r.stdout)
                if d.get("isDraft"):
                    print(f"{tag}: the release is a draft, so the website does not link to it")
                    continue
                have = d["assets"]
        if have is None:
            files = make(b, out)
            if not o.publish:
                print(f"{tag}: " + ", ".join(f"{p.name} ({p.stat().st_size:,} bytes)" for p in files.values()))
                continue
            r = gh("release", "create", tag, *[str(p) for p in files.values()], "--title", f"{b.identity['title']}, version {b.version}",
                   "--notes", f"{b.citation}\n\n{b.rights['notice']}. {b.history[0]['summary']}", "--latest=false", *(["--target", o.target] if o.target else []))
            if r.returncode:
                print(f"::warning::The downloads for {tag} could not be added: {r.stderr.strip()[:300]}")
                continue
            d = json.loads(gh("release", "view", tag, "--json", "assets,isDraft").stdout or '{"assets": [], "isDraft": true}')
            have = [] if d.get("isDraft") else d["assets"]
        ok = {}
        for x in have:
            if x.get("state", "uploaded") == "uploaded" and x.get("size"):
                ok["whole" if x["name"].endswith("-whole-book.pdf") else "zip"] = {"url": x["url"], "bytes": x["size"]}
        if ok:
            found[b.id] = ok
            print(f"{tag}: {len(ok)} download(s) online")
    out.mkdir(parents=True, exist_ok=True)
    (out / "assets.json").write_text(json.dumps(found, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
