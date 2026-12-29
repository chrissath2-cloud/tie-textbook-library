"""Open the public website the way an AI tool does, and say what is really wrong when a link does not open.

  python tools/livecheck.py                                 uses the address of this repository (on GitHub), or --address
  python tools/livecheck.py --address https://NAME.github.io/REPOSITORY/

The check does not trust what the website says about itself. It takes the last published version from the names
published/1, published/2, ... in this repository, leaves out everything that was withdrawn since, builds the website
from it once more, and compares every page, text, index and file with the public one. That finds missing books and
chapters, an old website that was not replaced, and any changed word. Without published names (for example in an
extracted ZIP) it compares with the books in this folder. It only reads. It changes nothing.

Three different answers are kept apart:
  0  everything opened and is the same. When an AI tool cannot open a link, the limit is in that tool or its network.
  1  the website has a problem. The list says which address and what is wrong.
  2  the check could not be made from here, so it says nothing about the website.
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import random
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from library import LIBRARY_VERSION, PRINTED_PAGE, PUBLIC_STATUSES, ROOT, discover, expected_path, read_json, site_address, state
from withdrawals import Register, book_of, earlier

OUTSIDE = ("https://github.com/robots.txt", "https://raw.githubusercontent.com/github/gitignore/main/README.md")
AGENT = "Mozilla/5.0 (compatible; library-live-check/1.0)"
FILES = {"map": "Book map", "part": "Chapter part"}
KINDS = {"web_page": "Web page", "text": "Text", "markdown": "Markdown", "markdown_on_github": "Copy on GitHub", "pdf": "PDF"}


class Answer:
    """What came back for one address."""

    def __init__(self, url, status=0, kind="", body=b"", size=None, fault="", why="", tries=1, seconds=0.0, final=""):
        self.url, self.status, self.kind, self.body, self.size, self.final = url, status, kind, body, size, final or url
        self.fault, self.why, self.tries, self.seconds = fault, why, tries, seconds


def number(n, word):
    return f"1 {word}" if n == 1 else f"{n} {word}{'es' if word.endswith('s') else 's'}"


def explain(e):
    """An error -> (whose fault it can be, plain words). “here” means that the request never got as far as the website."""
    if isinstance(e, urllib.error.HTTPError):
        if e.code in (404, 410):
            return "site", f"{e.code}: the address does not exist"
        if e.code == 429:
            return "busy", "429: GitHub asks to slow down"
        if e.code >= 500:
            return "busy", f"{e.code}: GitHub had a problem at that moment"
        if "github" not in (e.headers.get("Server") or "").lower() and e.code in (401, 403, 407, 451):
            return "here", f"{e.code}: refused by something between this computer and GitHub"
        return "site", f"{e.code}: refused by GitHub"
    r = getattr(e, "reason", e)
    if "Tunnel connection failed" in str(r) or "Forbidden" in str(r):
        return "here", "the network of this computer does not allow the address"
    if isinstance(r, socket.gaierror):
        return "here", "the name of the website could not be looked up"
    if isinstance(r, ssl.SSLError):
        return "here", "no safe connection could be made"
    if isinstance(r, (socket.timeout, TimeoutError)):
        return "busy", "no answer in time"
    return "busy", f"the connection broke ({type(r).__name__})"


def open_once(url, only_size, timeout):
    q = urllib.request.Request(url, method="HEAD" if only_size else "GET", headers={"User-Agent": AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(q, timeout=timeout) as f:
        body = b"" if only_size else f.read()
        n = f.headers.get("Content-Length")
        return Answer(url, f.status, f.headers.get("Content-Type", ""), body, int(n) if only_size and n else None if only_size else len(body), final=f.geturl())


def fetch(url, only_size=False, tries=3, timeout=60, wait=3.0):
    t = time.time()
    for n in range(1, tries + 1):
        try:
            a = open_once(url, only_size, timeout)
            a.tries, a.seconds = n, time.time() - t
            return a
        except (OSError, ValueError) as e:                  # HTTPError and URLError are OSErrors
            fault, why = explain(e)
            last = Answer(url, getattr(e, "code", 0) or 0, fault=fault, why=why, tries=n, seconds=time.time() - t)
            if fault == "site":
                return last
            if n < tries:
                time.sleep(wait * n)
    return last


def printed_marks(text):
    """The printed pages of a text or Markdown file, in order. Cover pages have a name instead of a number and are left out."""
    return [m[1] for m in re.finditer(r"^\*\*" + PRINTED_PAGE + r"\*\*$", text, re.M)]


def page_marks(html):
    return [m[1] for m in re.finditer(r'<p class="mark"><a [^>]*>' + PRINTED_PAGE + "</a>", html)]


# ---------------------------------------------------------------- what should be online


class Plan:
    """The website as it should be: built again from the last published version."""

    def __init__(self, tree, name="", sha="", notes=()):
        self.tree, self.name, self.sha, self.notes, self.site = Path(tree), name, sha, list(notes), None
        self.register = Register.read(tree)
        self.books = {b.id: b for b in discover(tree) if b.status in PUBLIC_STATUSES and not self.register.book(b.id, b.version)}

    def build(self, out, base, repo, ref, date):
        """With the builder of that version, so that an older website is compared with an older website."""
        own = self.tree / "tools" / "build.py"
        cmd = [sys.executable, str(own if own.is_file() else Path(__file__).resolve().parent / "build.py"), "--root", str(self.tree), "--out", str(out), "--base-url", base, "--date", date]
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_REPOSITORY", "LIBRARY_REF")}
        r = subprocess.run(cmd + (["--repo", repo, "--ref", ref] if repo and ref else []), capture_output=True, text=True, env={**env, "PYTHONDONTWRITEBYTECODE": "1"})
        if r.returncode:
            raise SystemExit(f"The expected website could not be built for the comparison: {(r.stdout + r.stderr).strip()[-600:]}")
        self.site = Path(out)


def git(root, *a):
    r = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def published(root, work):
    """-> the Plan for the last published version of this repository, or for the folder itself when it has no published names"""
    root = Path(root)
    names = [n for n in git(root, "tag", "--list", "published/*").split() if re.fullmatch(r"published/\d+", n)] if (root / ".git").exists() else []
    if not names:
        return Plan(root)
    name = max(names, key=lambda n: int(n.split("/")[1]))
    earlier(root, name, Path(work) / "tree")                # the same step that going back uses; withdrawn books stay out
    plan = Plan(Path(work) / "tree", name, git(root, "rev-parse", f"{name}^{{commit}}"))
    here, there = {b.id: b.version for b in discover(root)}, {b.id: b.version for b in plan.books.values()}
    for i, v in here.items():
        if there.get(i) != v and not Register.read(root).book(i, v):
            plan.notes.append(f"{i} version {v} is in the repository but not published yet.")
    f = plan.tree / "tools" / "library.py"
    old = re.search(r'^LIBRARY_VERSION = "([^"]+)"', f.read_text(encoding="utf-8"), re.M) if f.is_file() else None
    if old and old[1] != LIBRARY_VERSION:
        plan.notes.append(f"Version {LIBRARY_VERSION} of the library is in the repository, but the website was last published with version {old[1]}.")
    return plan


def neutral(rel, body):
    """Take out the one thing that the comparison cannot know: which downloads GitHub Releases confirmed. They are tested on their own."""
    if rel.endswith("index.json") and b'"downloads"' in body:
        d = json.loads(body)
        d.pop("downloads", None)
        return json.dumps(d, ensure_ascii=False).encode()
    if rel.endswith(".html"):
        return re.sub(rb'<section><h2>[^<]*</h2><ul>(?:<li><a href="https://github\.com/[^"]+/releases/download/[^"]+">[^<]*</a></li>)+</ul><p>[^<]*</p></section>\n?', b"\n", body)
    return body


def by_page(text, html):
    """The text cut at its page marks -> [(printed page, words)]"""
    cut = re.split(r'<p class="mark"><a [^>]*>\[([^\]]+)\]</a>' if html else r"^\*\*\[([^|\]]+?) \| [^\]]+\]\*\*$", text, flags=re.M)
    return [("", cut[0])] + list(zip(cut[1::2], cut[2::2]))


def first_change(got, want, html):
    """Where two versions of a chapter begin to differ, in words that help the owner."""
    a, b = by_page(got, html), by_page(want, html)
    for (n, x), (_, y) in zip(a, b):
        if x != y:
            return f"has other words than the checked book on {n[0].lower() + n[1:]}" if n else "differs from the checked file before its first page"
    return "differs from the checked file"


def judge(kind, a, want, rel=""):
    """Compare one opened file with the file that should be there. -> list of problems"""
    if a.fault:
        return [a.why]
    good, out = want["file"], []
    mime = {"web_page": "text/html", "text": "text/plain", "markdown": "text/", "markdown_on_github": "text/", "pdf": "application/pdf"}.get(kind)
    if mime and not a.kind.startswith(mime):
        out.append(f"arrives as “{a.kind}”, not as {mime}")
    size = good.stat().st_size
    if not a.body or kind == "pdf" or rel.endswith((".jpg", ".woff2")):
        if a.size is not None and a.size != size:
            return out + [f"has {a.size:,} bytes instead of {size:,}"]
        if a.body and a.body != good.read_bytes():
            out.append("is not the file that was checked")
        return out
    if rel.endswith(".json"):
        try:
            json.loads(a.body)
        except ValueError:
            return out + ["is not readable JSON"]
    raw = good.read_bytes()
    if a.body == raw or neutral(rel, a.body) == neutral(rel, raw):
        return out
    text, was = a.body.decode("utf-8", "replace"), len(out)
    if kind in KINDS:
        got = page_marks(text) if kind == "web_page" else printed_marks(text)
        if got != want["marks"]:
            lost = [p for p in want["marks"] if p not in got]
            out.append(f"lacks the marks of printed pages {', '.join(lost[:8])}" if lost else "has page marks that do not match the record")
        if want["isbn"] and want["isbn"] not in text:
            out.append("does not show the ISBN")
        if kind != "web_page" and "\ufffd" in text:
            out.append("has damaged letters")
    if kind in ("markdown", "markdown_on_github"):
        out.append("is not the file that was checked")
    elif kind in KINDS and len(out) == was:
        out.append(first_change(neutral(rel, a.body).decode("utf-8", "replace"), neutral(rel, raw).decode("utf-8"), kind == "web_page"))
    elif kind not in KINDS:
        out.append("is not what the last published version contains")
    return out


def compare_books(live, plan):
    """state.json of the website against the books that should be online. -> list of problems"""
    want, out = state(plan.tree, set(plan.books))["books"], []
    title = lambda i: f"“{plan.books[i].identity['title']}” ({i})" if i in plan.books else i
    for i, b in want.items():
        if i not in live:
            out.append(f"{title(i)} should be online but is missing.")
        elif live[i].get("version") != b["version"]:
            out.append(f"{title(i)} is online in version {live[i].get('version')}, but version {b['version']} was published.")
        elif live[i].get("fingerprint") != b["fingerprint"] and plan.register.parts(i) == set():
            out.append(f"{title(i)} is online with other files than the published ones.")
    for i in live:
        if i not in want:
            out.append(f"{i} is online although it was withdrawn. Publish the library, so that it leaves the website." if plan.register.book(i) else f"{i} is online but does not belong to the published library.")
    return out


def run(address, books=60, full=False, tries=3, workers=6, wait=3.0, say=print, root=ROOT, repo=""):
    """-> (exit code, report as Markdown text)"""
    base = address.rstrip("/") + "/"
    get = lambda u, only_size=False: fetch(u, only_size, tries, wait=wait)
    lines, seen, wrong, here = [f"## Live check of {base}", ""], [], [], []
    first = get(base + "catalog.json")
    if first.fault:
        other = [fetch(u, False, 1, 20) for u in OUTSIDE]
        if first.fault == "here" or all(o.fault for o in other):
            lines += [f"**This computer could not reach the website:** {first.why}.", "",
                      "This is a limit of the network here. It says nothing about the website. Open the address in the browser of a phone or another computer to see whether it works."]
            return 2, "\n".join(lines)
        lines += [f"**The website did not open:** {first.why}.", "", "Other GitHub addresses open from here, so the problem is the website or its address. "
                  "Look at **Settings**, then **Pages**, and at the last run of **Publish the library**. If both are in order, wait ten minutes and run this check again."]
        return 1, "\n".join(lines)
    if first.final.endswith("/catalog.json") and first.final != base + "catalog.json":
        base = first.final[:-len("catalog.json")]           # GitHub leads the old address to the owner's own address
        lines += [f"The address leads to {base}", ""]
    try:
        resources = json.loads(first.body)["resources"]
        top, st = (json.loads(get(base + n).body or b"{}") for n in ("index.json", "state.json"))
        live = st.get("books", {})
        raw = [re.match(r"https://raw\.githubusercontent\.com/([^/]+/[^/]+)/([0-9a-f]{40})/", p.get("markdown_on_github", "")) for r in resources for p in r["parts"]]
    except (ValueError, KeyError, TypeError, AttributeError):
        return 1, "\n".join(lines + ["**The catalogue of the website is damaged.** Publish the library again."])
    raw = next((m for m in raw if m), None)
    online = raw[2] if raw else ""

    with tempfile.TemporaryDirectory() as work:
        try:
            plan = published(root, work)
        except SystemExit as e:
            return 2, "\n".join(lines + [f"**The last published version could not be prepared for the comparison.** {e}"])
        where = f"{plan.name} (commit {plan.sha[:7]})" if plan.name else "the books in this folder"
        lines += [f"Compared with {where}: {number(len(plan.books), 'book')}, {number(sum(p['kind'] != 'front' for b in plan.books.values() for p in b.parts), 'chapter')}.", ""]
        books_wrong = compare_books(live, plan)
        listed = {r.get("id"): {p.get("id") for p in r["parts"]} for r in resources}
        for i, b in plan.books.items():                     # the catalogue, chapter by chapter
            if i not in listed:
                books_wrong.append(f"The catalogue of the website does not list “{b.identity['title']}” ({i}).")
            else:
                books_wrong += [f"The catalogue of the website does not list “{p['title']}” ({p['id']})." for p in b.parts if p["id"] not in listed[i]]
        books_wrong += [f"The catalogue of the website lists {i}, which does not belong to the published library." for i in listed if i not in plan.books and i not in live]
        if plan.sha and online and online != plan.sha:      # an old website that was not replaced, or not yet
            other = [n for n in git(root, "tag", "--points-at", online).split() if n.startswith("published/")]
            books_wrong.insert(0, f"The website still shows {'the version ' + ' / '.join(other) if other else 'another version'} (commit {online[:7]}), not {plan.name}.")
        built = top.get("library_version", "before 1.0.2")
        if not plan.name and built != LIBRARY_VERSION:
            books_wrong.append(f"The website was built with another version of the library ({built}). This folder has version {LIBRARY_VERSION}. Publish it first, or run this check in a clone of the repository with its published/… names.")
        if books_wrong:
            lines += [f"**{number(len(books_wrong), 'problem')} on the website:**"] + [f"- {x}" for x in books_wrong] + plan_notes(plan)
            lines += ["", "If you published less than ten minutes ago, wait and run this check again. Otherwise publish the library again."]
            return 1, "\n".join(lines)
        date = top.get("published") if re.fullmatch(r"\d{4}-\d\d-\d\d", str(top.get("published"))) else datetime.date.today().isoformat()
        try:
            plan.build(Path(work) / "site", base, repo or (raw[1] if raw else ""), plan.sha or online, date)
        except SystemExit as e:
            return 2, "\n".join(lines + [f"**{e}**"])

        total, ids = len(plan.books), sorted(plan.books)
        if total > books:                                   # a very large library: every run opens the files of other books
            ids = sorted(random.sample(ids, books))
        rest = {f"{plan.books[i].rel}/" for i in set(plan.books) - set(ids)}
        files = {p.relative_to(plan.site).as_posix(): p for p in sorted(plan.site.rglob("*")) if p.is_file() and not p.name.startswith(".")}
        jobs, parts = [], {}
        for i in ids:
            b = plan.books[i]
            for p in read_json(plan.site / b.rel / "index.json")["parts"]:
                q = next(q for q in b.parts if q["id"] == p["id"])
                want = {"isbn": b.identity["isbn"], "marks": [x["printed"] for x in q["pages"] if re.fullmatch("[0-9]+|[ivxlc]+", x["printed"])]}
                for k in KINDS:
                    u = p.get(k, "")
                    rel = u[len(base):] + ("index.html" if u.endswith("/") else "") if u.startswith(base) else ""
                    if rel:
                        parts[rel] = (k, want, p["kind"])
                    elif u:                                 # a copy on GitHub, compared with the file in the published version
                        jobs.append((k, u, "", {**want, "file": b.folder / u.rsplit("/", 1)[1]}, p["kind"]))
        for rel, f in files.items():
            if rel.startswith(tuple(rest)):
                continue
            extra = "map" if rel.endswith("/map.txt") else "part" if re.search(r"-part-\d+\.txt$", rel) else "other"
            k, want, part = parts.get(rel, (extra, {}, ""))
            jobs.append((k, base + (rel[:-len("index.html")] if rel.endswith("index.html") else rel), rel, {**want, "file": f}, part))

        def test(job):
            kind, url, rel, want, part = job
            a = get(url, not full and (kind == "pdf" or rel.endswith((".jpg", ".pdf"))))
            bad = judge(kind, a, want, rel)
            if kind in FILES and not a.fault and not a.kind.startswith("text/plain"):
                bad.append(f"arrives as “{a.kind}”, not as text/plain")
            return kind, part, a, bad
        tested = {k: [] for k in [*KINDS, *FILES]}
        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            for kind, part, a, bad in pool.map(test, jobs):
                seen.append(a)
                if kind != "other":
                    tested[kind].append((part, a, bad))
                for w in bad:
                    (here if a.fault == "here" else wrong).append((a.url, w))
            # the ZIP and whole-book downloads that the website offers
            offered = {i: d for i in ids if (d := downloads(get(base + plan.books[i].rel + "/index.json")))}
            for a in pool.map(lambda u: get(u, True), [u for d in offered.values() for u in d]):
                seen.append(a)
                if a.fault:
                    (here if a.fault == "here" else wrong).append((a.url, a.why))
            for i, d in offered.items():
                for u in d:
                    if f"/releases/download/{i}-v{plan.books[i].version}/" not in u:
                        wrong.append((u, f"is not a download of {i} version {plan.books[i].version}"))
            # nothing of a withdrawn book may open
            for a in pool.map(lambda u: fetch(u, True, 1, wait=wait), gone_addresses(base, plan)):
                if not a.fault:
                    wrong.append((a.url, "opens although this book or chapter was withdrawn"))

    chapters = len({a.url for part, a, _ in tested["web_page"] if part != "front"})
    lines += [f"{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC. {len(ids)} of {number(total, 'book')}, {number(chapters, 'chapter')}, {len(seen) + 3} addresses opened.", "",
              "| Form | Opened and correct | Needed a second try | Problem |", "| --- | --- | --- | --- |"]
    for k, name in [*KINDS.items(), *FILES.items()]:
        if tested[k]:
            lines.append(f"| {name} | {sum(not b for _, _, b in tested[k])} of {len(tested[k])} | {sum(a.tries > 1 and not a.fault for _, a, _ in tested[k])} | {sum(bool(b) for _, _, b in tested[k])} |")
    again = [a for a in seen if a.tries > 1 and not a.fault]
    slow = max(seen, key=lambda a: a.seconds)
    lines += ["", f"Slowest answer: {slow.seconds:.1f} seconds."]
    if again:
        lines += ["", f"**{number(len(again), 'address')} opened only after another try.** The content is correct. Such short breaks come and go and need no repair:"] + [f"- {a.url}" for a in again[:20]]
    if here:
        lines += ["", f"**{number(len(here), 'request')} did not get out of the network of this computer.** That says nothing about the website:"] + [f"- {u}: {w}" for u, w in here[:20]]
    if total and len(offered) < len(ids):
        plan.notes.append(f"The website offers no ZIP for {', '.join(i for i in ids if i not in offered)}. The next publishing run tries again.")
    lines += plan_notes(plan)
    if wrong:
        lines += ["", f"**{number(len(wrong), 'problem')} on the website:**"] + [f"- {u} {w}" for u, w in wrong[:60]]
        lines += ["", "If you published less than ten minutes ago, wait and run this check again. Otherwise publish the library again."]
        return 1, "\n".join(lines)
    if here:
        return 2, "\n".join(lines)
    lines += ["", "**Everything opened and is correct.** If an AI tool still says that it cannot open a link, the limit is in that tool or its network, not in the website. See “When the AI cannot open a link” on the page “Use with AI”."]
    return 0, "\n".join(lines)


def plan_notes(plan):
    return ["", "Good to know:"] + [f"- {n}" for n in plan.notes] if plan.notes else []


def downloads(a):
    try:
        return list(json.loads(a.body).get("downloads", {}).values()) if not a.fault else []
    except (ValueError, AttributeError):
        return []


def gone_addresses(base, plan):
    """Addresses that a withdrawn book or chapter had. They must not open."""
    out = []
    for i in plan.register.open_ids():
        b, part = book_of(i)
        if not b or (part and b not in plan.books):
            continue
        d = f"{base}{expected_path(b)}/"
        out += [f"{d}{i}.{x}" for x in ("txt", "md", "pdf")] if part else [f"{d}{n}" for n in ("book.json", "index.json", "topics.json", f"{b}-ch-01.txt", f"{b}-ch-01.md", f"{b}-ch-01.pdf", f"{b}-front.pdf")]
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--address", default="")
    a.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    a.add_argument("--books", type=int, default=60, help="how many books to open completely when the library holds more; the lists of all books are always compared")
    a.add_argument("--full", action="store_true", help="download the whole PDFs and pictures and compare every byte")
    a.add_argument("--root", default=str(ROOT), help="the repository to compare with")
    a.add_argument("--summary", help="also add the report to this file")
    o = a.parse_args()
    fixed = o.address or read_json(Path(o.root) / "library.json").get("base_url")
    if not fixed and not o.repo:
        sys.exit("Give the address with --address, for example --address https://NAME.github.io/REPOSITORY/")
    code, report = run(site_address(fixed, o.repo), o.books, o.full, root=o.root, repo=o.repo)
    print(report)
    if o.summary:
        with open(o.summary, "a", encoding="utf-8") as f:
            f.write(report + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
