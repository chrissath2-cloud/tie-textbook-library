"""Build the website from content/ into _site/.

  python tools/build.py --base-url http://localhost:8000/      preview on this computer
  (GitHub runs it with the real address when you publish)

Every page is plain HTML with the full text and full web addresses, so AI tools
do not need JavaScript to find or read anything.
"""
import argparse
import datetime
import html
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from library import LIBRARY_VERSION, PAGE_MARK, PUBLIC_STATUSES, ROOT, discover, expected_path, read_json, sha256, split_front_matter, state
from withdrawals import NOTICE, Register, book_of, guard, without_parts

E = html.escape
T = {
    "en": {
        "home": "Home", "search": "Search", "for_ai": "Use with AI", "about": "About", "chapters": "Chapters", "front": "Front pages",
        "pages": "pages", "page": "Page", "read": "Read", "pdf": "PDF", "md": "Markdown", "txt": "Text",
        "copy_link": "Copy AI link", "copy_prompt": "Copy AI prompt", "copied_link": "AI link copied", "copied_prompt": "AI prompt copied",
        "show_prompt": "See the AI prompt and all direct links", "prompt_help": "Paste this into ChatGPT, Claude, Gemini or another AI tool, then write your request at the end.",
        "topics": "Topics, activities and figures", "topics_link": "Topic index", "in_chapter": "In this chapter", "cite": "How to cite",
        "about_book": "About this resource", "publisher": "Publisher", "publication": "Publication", "edition": "Edition", "edition_none": "Not stated in the book",
        "isbn": "ISBN", "approval": "Certificate of approval", "language": "Language", "language_name": "English", "version": "Library version", "status": "Status",
        "status_verified": "Verified", "status_superseded": "Superseded by a newer edition", "id": "Identifier", "checked": "Checked",
        "limits": "Limits you should know", "download": "Download the whole book", "zip": "All chapters in one ZIP", "whole": "Whole book as one PDF",
        "download_note": "ZIP files are for people. AI tools often cannot open them, so give them a chapter link instead.",
        "prev": "Previous", "next": "Next", "contents": "All chapters", "newer": "A newer edition is available:", "history": "Version history",
        "direct": "Direct links", "web_page": "Web page", "json": "JSON record", "json_index": "JSON index", "copy_json": "Copy JSON index link", "copied_json": "JSON index link copied",
        "accuracy": "Accuracy check", "machine": "Agreement between reading programs", "uncertain": "What this does not show", "github": "Copy on GitHub", "fig_open": "Open the figure",
        "topic": "Topics", "task": "Activities and exercises", "figure": "Figures", "table": "Tables", "term": "Vocabulary", "topics_intro": "Page numbers are the ones printed in the book.",
        "book_prompt": "Copy AI prompt for this book", "book_link": "Copy AI link for this book", "strip": "Where each chapter sits in the book",
    },
    "sw": {
        "home": "Mwanzo", "search": "Tafuta", "for_ai": "Tumia na AI", "about": "Kuhusu", "chapters": "Sura", "front": "Kurasa za mwanzo",
        "pages": "kurasa", "page": "Ukurasa", "read": "Soma", "pdf": "PDF", "md": "Markdown", "txt": "Maandishi",
        "copy_link": "Nakili kiungo cha AI", "copy_prompt": "Nakili agizo la AI", "copied_link": "Kiungo cha AI kimenakiliwa", "copied_prompt": "Agizo la AI limenakiliwa",
        "show_prompt": "Ona agizo la AI na viungo vyote", "prompt_help": "Bandika agizo hili kwenye ChatGPT, Claude, Gemini au zana nyingine ya AI, kisha andika ombi lako mwishoni.",
        "topics": "Mada, kazi na vielelezo", "topics_link": "Orodha ya mada", "in_chapter": "Katika sura hii", "cite": "Namna ya kurejelea",
        "about_book": "Kuhusu kitabu hiki", "publisher": "Mchapishaji", "publication": "Uchapishaji", "edition": "Toleo", "edition_none": "Halikutajwa kwenye kitabu",
        "isbn": "ISBN", "approval": "Cheti cha ithibati", "language": "Lugha", "language_name": "Kiswahili", "version": "Toleo la maktaba", "status": "Hali",
        "status_verified": "Kimehakikiwa", "status_superseded": "Kuna toleo jipya zaidi", "id": "Kitambulisho", "checked": "Kilikaguliwa",
        "limits": "Mambo ya kuzingatia", "download": "Pakua kitabu kizima", "zip": "Sura zote kwenye ZIP moja", "whole": "Kitabu kizima kwenye PDF moja",
        "download_note": "Faili za ZIP ni kwa ajili ya watu. Mara nyingi AI haiwezi kuzifungua, kwa hiyo ipatie kiungo cha sura.",
        "prev": "Iliyotangulia", "next": "Inayofuata", "contents": "Sura zote", "newer": "Kuna toleo jipya zaidi:", "history": "Historia ya matoleo",
        "direct": "Viungo vya moja kwa moja", "web_page": "Ukurasa wa wavuti", "json": "Rekodi ya JSON", "json_index": "Orodha ya JSON", "copy_json": "Nakili kiungo cha orodha ya JSON", "copied_json": "Kiungo cha JSON kimenakiliwa",
        "accuracy": "Ukaguzi wa usahihi", "machine": "Makubaliano ya programu za kusoma", "uncertain": "Ukaguzi huu hauoneshi nini", "github": "Nakala kwenye GitHub", "fig_open": "Fungua kielelezo",
        "topic": "Mada", "task": "Kazi za kufanya na mazoezi", "figure": "Vielelezo", "table": "Majedwali", "term": "Msamiati", "topics_intro": "Namba za kurasa ni zile zilizochapishwa kwenye kitabu.",
        "book_prompt": "Nakili agizo la AI kwa kitabu hiki", "book_link": "Nakili kiungo cha AI cha kitabu hiki", "strip": "Nafasi ya kila sura kwenye kitabu",
    },
}


def size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, round(n / 1024))} KB"


def inline(s, figs=""):
    s = E(s, quote=False)
    s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img src="\2" alt="\1" loading="lazy">', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"(?<![\"=>])\bhttps?://[^\s<)]+[^\s<).,;:]", lambda m: f'<a href="{m[0]}">{m[0]}</a>', s)
    return s.replace("\\|", "|")


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:60] or "s"


def render(body, base, sizes, t):
    """The library's Markdown (see docs/ADDING-CONTENT.md) to HTML. Numbers are shown exactly as printed."""
    out, toc, used = [], [], set()
    blocks = body.strip().split("\n\n")
    i, open_page = 0, False
    while i < len(blocks):
        b = blocks[i].strip("\n")
        i += 1
        if not b:
            continue
        m = PAGE_MARK.match(b)
        if m:
            label = m["label"]
            pid = "p" + (label.split()[-1] if re.search(r"(\d+|\b[ivx]+)$", label) else slug(label))
            if open_page:
                out.append("</section>")
            open_page = True
            out.append(f'<section class="page" id="{pid}"><p class="mark"><a href="#{pid}">[{E(label)}]</a> <span>{E(t["pdf"])} {m["pdf"]}</span></p>')
            continue
        m = re.match(r"(#{1,4}) (.*)$", b)
        if m and "\n" not in b:
            lv, text = len(m[1]), m[2]
            if lv == 1:
                continue
            h = slug(text)
            n = 2
            while h in used:
                h, n = f"{slug(text)}-{n}", n + 1
            used.add(h)
            if lv == 2 and open_page and re.search(r"not TIE text|si maandishi ya TET", text):
                out.append("</section>")
                open_page = False
            if lv < 4:
                toc.append((lv, text, h))
            out.append(f'<h{lv} id="{h}">{inline(text)}</h{lv}>')
            continue
        if b.startswith("|"):
            rows = [[c.strip() for c in re.split(r"(?<!\\)\|", r.strip())[1:-1]] for r in b.split("\n")]
            head, rest = rows[0], rows[2:]
            cell = lambda c, tag: f'<{tag}{" class=blank" if c in ("[blank]", "[wazi]") else ""}>{inline(c)}</{tag}>'
            out.append('<div class="wide"><table><thead><tr>' + "".join(cell(c, "th") for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(cell(c, "td") for c in r) + "</tr>" for r in rest) + "</tbody></table></div>")
            continue
        m = re.match(r"!\[([^\]]*)\]\(figures/([^)]+)\)$", b)
        if m:
            w, h = sizes.get(m[2], (800, 500))
            out.append(f'<p class="fig"><a href="{base}figures/{m[2]}"><img src="{base}figures/{m[2]}" width="{w}" height="{h}" alt="{E(m[1])}" loading="lazy"></a></p>')
            continue
        if b.startswith("> "):
            out.append('<aside class="added">' + inline(re.sub(r"^> ?", "", b, flags=re.M)) + "</aside>")
            continue
        if b.startswith("- "):
            out.append("<ul>" + "".join(f"<li>{inline(x[2:])}</li>" for x in b.split("\n")) + "</ul>")
            continue
        if re.match(r"\d+\. ", b) or re.fullmatch(r"\d+\.", b):
            for x in b.split("\n"):
                m = re.match(r"(\d+\.) ?(.*)$", x)
                out.append(f'<p class="n"><b>{m[1]}</b> {inline(m[2])}</p>')
            continue
        m = re.match(r"\(([a-z]{1,4})\) (.*)$", b, re.S)
        if m:
            out.append(f'<p class="l"><b>({m[1]})</b> {inline(m[2])}</p>')
            continue
        out.append(f"<p>{inline(b)}</p>")
    if open_page:
        out.append("</section>")
    return "\n".join(out), toc


class Site:
    def __init__(self, root, out, base_url, repo="", ref="", assets=None, date=None):
        self.root, self.out = Path(root), Path(out)
        self.base = base_url.rstrip("/") + "/"
        self.repo, self.ref = repo, ref
        self.assets = assets or {}
        self.date = date or datetime.date.today().isoformat()
        self.lib = read_json(self.root / "library.json")
        self.tax = read_json(self.root / "taxonomy.json")
        self.register = Register.read(self.root)
        self.withheld, self.books = [], []
        for b in discover(self.root):
            if b.status not in PUBLIC_STATUSES:
                continue
            if self.register.book(b.id, b.version):         # withdrawn: never on the website, whatever is in content/
                self.withheld.append(b.id)
                continue
            off = self.register.parts(b.id, b.version) & {p["id"] for p in b.parts}
            if off:
                self.withheld += sorted(off)
                b.data = without_parts(b.data, off)
                self.assets.pop(b.id, None)                 # its ZIP and whole-book PDF still hold the withdrawn chapter
            self.books.append(b)
        self.urls = []
        self.state = state(self.root, {b.id for b in self.books})
        self.v = self.state["fingerprint"][:8] + sha256((self.root / "site" / "style.css").read_bytes() + (self.root / "site" / "app.js").read_bytes())[:4]

    # ------------------------------------------------ helpers
    def url(self, p=""):
        return self.base + p

    def write(self, p, text):
        f = self.out / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(text.encode("utf-8"))

    def write_json(self, p, obj):
        self.write(p, json.dumps(obj, ensure_ascii=False, indent=1) + "\n")

    def name(self, table, key, lang, fallback=None):
        return self.tax[table].get(key, {}).get(lang) or fallback or key.replace("-", " ").capitalize()

    def level(self, key, lang):
        m = re.match(r"std-(\d+)(?:-(\d+))?$", key)
        if not m:
            return "Pre-primary" if lang == "en" else "Elimu ya awali"
        n = self.tax["numbers"][lang]
        a = n[int(m[1])]
        if lang == "en":
            return f"Standard {a}" + (f" to {n[int(m[2])]}" if m[2] else "")
        return f"Darasa {a}" + (f" hadi {n[int(m[2])]}" if m[2] else "")

    def blob(self, b, name):
        if not self.repo:
            return ""
        return f"https://raw.githubusercontent.com/{self.repo}/{self.ref}/content/{b.rel}/{name}"

    def part_label(self, p):
        return f"{p['label']}: {p['title']}" if p["label"] else p["title"]

    def part_url(self, b, p):
        s = p["id"][len(b.id) + 1:]
        return self.url(f"{b.rel}/{s}/")

    def links(self, b, p):
        f = p["files"]
        out = {"web_page": self.part_url(b, p), "text": self.url(f"{b.rel}/{p['id']}.txt"), "pdf": self.url(f"{b.rel}/{f['pdf']['name']}"),
               "markdown": self.url(f"{b.rel}/{f['markdown']['name']}")}
        g = self.blob(b, f["markdown"]["name"])
        if g:
            out["markdown_on_github"] = g
        return out

    def prompt(self, b, p=None):
        sw = b.identity["language"] == "sw"
        if p:
            L = self.links(b, p)
            alt = [L["text"], L["pdf"], L["markdown"]] + ([L["markdown_on_github"]] if "markdown_on_github" in L else [])
            pages = f"{p['printed_pages'][0]}–{p['printed_pages'][1]}"
            if sw:
                return (f"Tumia sura hii ya kitabu cha kiada kuwa chanzo chako cha maudhui ya kitabu.\n\nKitabu: {b.identity['title']} (ISBN {b.identity['isbn']})\n{self.part_label(p)}, kurasa {pages}\n"
                        f"Fungua ukurasa huu: {L['web_page']}\n\nUkishindwa kuufungua, jaribu viungo hivi kwa mpangilio:\n" + "\n".join(alt)
                        + "\n\nKabla ya kujibu, taja kiungo ulichofungua na unukuu sentensi ya kwanza ya sura. Kama hakuna kiungo kilichofunguka, sema hivyo na usiendelee. Usijibu kwa kumbukumbu.\n"
                          "Taja namba ya ukurasa iliyochapishwa, inayoonekana kwenye alama za [Ukurasa N]. Sehemu zenye alama “Imeongezwa na maktaba” si maandishi ya TET.\n\nOmbi langu: ")
            return (f"Use this textbook chapter as your source for the textbook content.\n\nBook: {b.identity['title']} (ISBN {b.identity['isbn']})\n{self.part_label(p)}, printed pages {pages}\n"
                    f"Open this page: {L['web_page']}\n\nIf you cannot open it, try these links in order:\n" + "\n".join(alt)
                    + "\n\nBefore you answer, say which link you opened and quote the first sentence of the chapter. If none of the links opens, say so and stop. Do not answer from memory.\n"
                      "Give the printed page number shown in the [Page N] marks. Parts marked “Added by the library” are not TIE text.\n\nMy request: ")
        u = self.url(b.rel + "/")
        listing = "\n".join(f"{self.part_label(p)}: {self.part_url(b, p)}" for p in b.parts if p["kind"] != "front")
        if sw:
            return (f"Tumia kitabu hiki cha kiada kuwa chanzo chako cha maudhui ya kitabu.\n\nKitabu: {b.identity['title']} (ISBN {b.identity['isbn']})\nUkurasa wa kitabu: {u}\n\nSura:\n{listing}\n\n"
                    "Fungua sura zinazohusu ombi langu. Kabla ya kujibu, taja viungo ulivyofungua. Kama hakuna kilichofunguka, sema hivyo na usiendelee. Usijibu kwa kumbukumbu.\n"
                    "Taja sura na namba ya ukurasa iliyochapishwa, inayoonekana kwenye alama za [Ukurasa N].\n\nOmbi langu: ")
        return (f"Use this textbook as your source for the textbook content.\n\nBook: {b.identity['title']} (ISBN {b.identity['isbn']})\nBook page: {u}\n\nChapters:\n{listing}\n\n"
                "Open the chapters that my request needs. Before you answer, say which links you opened. If none opens, say so and stop. Do not answer from memory.\n"
                "Give the chapter and the printed page number shown in the [Page N] marks.\n\nMy request: ")

    # ------------------------------------------------ page frame
    def page(self, path, title, body, lang="en", desc="", crumbs=(), head="", cls="", js=True):
        t = T[lang]
        robots = '<meta name="robots" content="noindex">\n' if self.lib["search_engines"] == "hide" else ""
        cr = ""
        if crumbs:
            cr = '<nav class="crumbs" aria-label="Breadcrumb"><ol>' + "".join(f'<li><a href="{u}">{E(n)}</a></li>' for n, u in crumbs) + "</ol></nav>"
        s = self.url
        doc = f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc or self.lib['description'])}">
{robots}<link rel="canonical" href="{s(path)}">
<link rel="icon" href="{s('assets/icon.svg')}" type="image/svg+xml">
<link rel="preload" href="{s('assets/fonts/andika-400.woff2')}" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{s('assets/style.css')}?v={self.v}">
{head}</head>
<body class="{cls}">
<a class="skip" href="#main">{'Skip to the content' if lang == 'en' else 'Nenda kwenye maudhui'}</a>
<header class="top"><div class="in">
<a class="brand" href="{s()}">{E(self.lib['owner'])} <span>AI Textbook Library</span></a>
<nav aria-label="Main"><a href="{s('search/')}">{t['search']}</a><a href="{s('ai/')}">{t['for_ai']}</a><a href="{s('about/')}">{t['about']}</a></nav>
</div></header>
<main id="main" class="in">
{cr}
{body}
</main>
<footer><div class="in">
<p>{E(self.lib['permission_statement'])}</p>
<p>{E(self.lib['independence_statement'])}</p>
<p>Published {self.date}. <a href="{s('catalog.json')}">Catalogue (JSON)</a> <a href="{s('llms.txt')}">llms.txt</a></p>
</div></footer>
{f'<script src="{s("assets/app.js")}?v={self.v}" defer></script>' if js else ''}
</body>
</html>
"""
        self.write(path + "index.html" if path.endswith("/") or not path else path, doc)
        if path.endswith("/") or not path:
            self.urls.append(path)

    def buttons(self, key, url, prompt, t, link_text, prompt_text, rows, json_url=""):
        """Copy buttons, and the same information as plain text for people and tools without JavaScript."""
        extra = f'\n<button type="button" data-copy="{E(json_url)}" data-done="{t["copied_json"]}">{t["copy_json"]}</button>' if json_url else ""
        return f"""<div class="copy">
<button type="button" class="main" data-copy="{E(url)}" data-done="{t['copied_link']}">{link_text}</button>
<button type="button" data-copy-from="prompt-{key}" data-done="{t['copied_prompt']}">{prompt_text}</button>{extra}
<span class="said" role="status"></span>
</div>
<details class="prompt"><summary>{t['show_prompt']}</summary>
<p>{t['prompt_help']}</p>
<textarea id="prompt-{key}" readonly rows="14" aria-label="{t['copy_prompt']}">{E(prompt)}</textarea>
{rows}</details>"""

    def direct(self, pairs, t):
        return f"<h3>{t['direct']}</h3><ul class=urls>" + "".join(f'<li>{n}: <a href="{v}">{E(v)}</a></li>' for n, v in pairs) + "</ul>"

    def level_prompt(self, path, name, books):
        """A prompt for several books: where the index is, which books and chapters exist, and how to work with them."""
        chapters = sum(1 for b in books for p in b.parts if p["kind"] != "front")
        lines = ["Use the textbooks in this library as your source for the textbook content.", "", f"Library: {self.lib['name']}", f"Collection: {name}",
                 f"Open this page first: {self.url(path)}", f"The same list as JSON, with every address: {self.url(path + 'index.json')}"]
        if not path:
            lines.append(f"Short text overview: {self.url('llms.txt')}")
        lines += ["", "Books and chapters:" if chapters <= 40 else "Books:"]
        shown = books if len(books) <= 40 else []
        for b in shown:
            i = b.identity
            old = f", superseded by {b.data['superseded_by']}" if b.status == "superseded" else ""
            lines.append(f"\n{i['title']} (ISBN {i['isbn'] or 'not stated'}, {self.name('mediums', i['medium'], 'en')}, language {i['language']}{old})\nBook: {self.url(b.rel + '/')}")
            if chapters <= 40:
                lines += [f"{self.part_label(p)}, pages {p['printed_pages'][0]}–{p['printed_pages'][1]}: {self.part_url(b, p)}" for p in b.parts if p["kind"] != "front"]
        if not shown:
            subs = sorted({self.url(path + b.rel[len(path):].split("/")[0] + "/") for b in books})
            lines += [f"There are {len(books)} books. Choose the section that fits:"] + subs
        lines += ["", "How to work:",
                  "1. Choose the books and chapters that my request needs. Do not open the others.",
                  "2. Open each chapter page that you need. If a page does not open, open index.json in the folder of that book. It gives a text, PDF and Markdown address for every chapter.",
                  "3. Before you answer, list the links that you really opened, and quote the first sentence of each chapter. If none of them opens, say so and stop. Do not answer from memory.",
                  "4. For every fact, give the book, the chapter and the printed page number shown in the [Page N] or [Ukurasa N] marks. When you use more than one book, keep them apart and say where they differ.",
                  "5. Quote each book in its own language. Parts marked “Added by the library” or “Imeongezwa na maktaba” are not TIE text.",
                  "", "My request: "]
        return "\n".join(lines)

    def level_block(self, path, name, books):
        t = T["en"]
        pairs = [(t["web_page"], self.url(path)), (t["json_index"], self.url(path + "index.json"))]
        if not path:
            pairs += [("Catalogue, JSON", self.url("catalog.json")), ("Overview for AI tools", self.url("llms.txt"))]
        pairs += [(E(b.identity["title"]), self.url(b.rel + "/index.json")) for b in books[:40]]
        key = "level-" + (path.strip("/").replace("/", "-") or "library")
        return self.buttons(key, self.url(path), self.level_prompt(path, name, books), t, t["copy_link"], t["copy_prompt"], self.direct(pairs, t), self.url(path + "index.json"))

    def copy_block(self, b, p, t):
        u = self.part_url(b, p) if p else self.url(b.rel + "/")
        pr = self.prompt(b, p)
        k = p["id"] if p else b.id
        if p:
            L = self.links(b, p)
            names = {"web_page": t["web_page"], "text": t["txt"], "pdf": t["pdf"], "markdown": t["md"], "markdown_on_github": t["github"]}
            return self.buttons(k, u, pr, t, t["copy_link"], t["copy_prompt"], self.direct([(names[q], v) for q, v in L.items()], t))
        return self.buttons(k, u, pr, t, t["book_link"], t["book_prompt"], self.direct([(t["web_page"], u), (t["json_index"], u + "index.json"), (t["topics_link"], u + "topics.json")], t), u + "index.json")

    # ------------------------------------------------ pages
    def book_files(self, b):
        d = self.out / b.rel
        d.mkdir(parents=True, exist_ok=True)
        for p in b.parts:
            for f in p["files"].values():
                shutil.copyfile(b.folder / f["name"], d / f["name"])
        if any(p["id"] in self.withheld for p in read_json(b.folder / "book.json")["parts"]):
            self.write_json(f"{b.rel}/book.json", b.data)
        else:
            shutil.copyfile(b.folder / "book.json", d / "book.json")
        pack = b.data.get("figures_pack")
        if pack:
            (d / "figures").mkdir(exist_ok=True)
            mine = {f["file"] for p in b.parts for f in p["figures"]} | ({pack["cover"]["file"]} if pack.get("cover") else set())
            with zipfile.ZipFile(b.folder / pack["name"]) as z:
                for n in z.namelist():
                    if n in mine:
                        (d / "figures" / n).write_bytes(z.read(n))

    def crumbs(self, b, lang, book=False):
        i = b.identity
        a = [(T[lang]["home"], self.url()), (self.name("subjects", i["subject"], lang, i["subject_name"]), self.url(f"{i['subject']}/")),
             (self.name("mediums", i["medium"], lang), self.url(f"{i['subject']}/{i['medium']}/")),
             (self.level(i["level"], lang), self.url(f"{i['subject']}/{i['medium']}/{i['level']}/"))]
        if book:
            a.append((i["resource_type_name"], self.url(b.rel + "/")))
        return a

    def chapter_page(self, b, n):
        p, i = b.parts[n], b.identity
        lang = i["language"] if i["language"] in T else "en"
        t = T[lang]
        meta, body = split_front_matter((b.folder / p["files"]["markdown"]["name"]).read_text(encoding="utf-8"))
        sizes = {f["file"]: (f.get("width", 800), f.get("height", 500)) for f in p["figures"]}
        text, toc = render(body, self.url(b.rel + "/"), sizes, t)
        L = self.links(b, p)
        title = self.part_label(p)
        base = self.url(b.rel + "/")
        near = ""
        if n > 0:
            near += f'<a rel="prev" href="{self.part_url(b, b.parts[n - 1])}"><span>{t["prev"]}</span> {E(self.part_label(b.parts[n - 1]))}</a>'
        if n + 1 < len(b.parts):
            near += f'<a rel="next" href="{self.part_url(b, b.parts[n + 1])}"><span>{t["next"]}</span> {E(self.part_label(b.parts[n + 1]))}</a>'
        ld = {"@context": "https://schema.org", "@type": ["LearningResource", "Chapter"], "name": title, "inLanguage": lang, "url": L["web_page"], "identifier": p["id"],
              "pageStart": p["printed_pages"][0], "pageEnd": p["printed_pages"][1], "version": b.version, "educationalLevel": i["level_name"],
              "isPartOf": {"@type": "Book", "name": i["title"], "isbn": i["isbn"], "url": base, "publisher": i["publisher"], "copyrightNotice": b.rights["notice"]},
              "encoding": [{"@type": "MediaObject", "encodingFormat": a, "contentUrl": c} for a, c in (("application/pdf", L["pdf"]), ("text/markdown", L["markdown"]), ("text/plain", L["text"]))]}
        head = (f'<link rel="alternate" type="text/plain" href="{L["text"]}">\n<link rel="alternate" type="text/markdown" href="{L["markdown"]}">\n'
                f'<link rel="alternate" type="application/pdf" href="{L["pdf"]}">\n<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<" + chr(92) + "/")}</script>\n')
        items = "".join(f'<li class="t{a}"><a href="#{h}">{inline(x)}</a></li>' for a, x, h in toc)
        pdf = p["files"]["pdf"]
        body_html = f"""<div class="chead">
<p class="ofbook"><a href="{base}">{E(i['title'])}</a></p>
<h1>{E(title)}</h1>
<p class="facts">{t['pages'].capitalize()} {E(p['printed_pages'][0])}–{E(p['printed_pages'][1])}. {E(b.rights['notice'])}.</p>
{self.copy_block(b, p, t)}
<p class="files"><a href="{L['pdf']}">{t['pdf']} ({size(pdf['bytes'])})</a> <a href="{L['markdown']}">{t['md']}</a> <a href="{L['text']}">{t['txt']}</a></p>
</div>
{f'<details class="toc"><summary>{t["in_chapter"]}</summary><ul>{items}</ul></details>' if items else ''}
<article class="sheet" lang="{lang}">
{text}
</article>
<section class="cite"><h2>{t['cite']}</h2><p>{E(p['citation'])}</p></section>
<nav class="near" aria-label="{t['chapters']}">{near}</nav>"""
        rel = f"{b.rel}/{p['id'][len(b.id) + 1:]}/"
        self.page(rel, f"{title} | {i['title']}", body_html, lang, f"{i['title']}. {title}. {t['pages']} {p['printed_pages'][0]}–{p['printed_pages'][1]}.", self.crumbs(b, lang, True), head, "chapter")
        # plain text copy: the same words, with the addresses on top
        lines = [f"{i['title']}", title, f"ISBN {i['isbn']}. {b.rights['notice']}.", f"{t['web_page']}: {L['web_page']}", f"PDF: {L['pdf']}", f"{t['cite']}: {p['citation']}", "", body.strip(), ""]
        self.write(f"{b.rel}/{p['id']}.txt", "\n".join(lines))

    def strip(self, b, t):
        """Chapters drawn in proportion to their printed pages."""
        ch = [p for p in b.parts if p["kind"] != "front"]
        out = []
        for p in ch:
            n = len(p["pages"])
            out.append(f'<li style="flex-grow:{n}"><a href="{self.part_url(b, p)}" title="{E(self.part_label(p))}, {t["pages"]} {p["printed_pages"][0]}–{p["printed_pages"][1]}"><b>{p["number"]}</b><span>{p["printed_pages"][0]}</span></a></li>')
        return f'<ol class="strip" aria-label="{t["strip"]}">{"".join(out)}</ol>'

    def book_page(self, b):
        i = b.identity
        lang = i["language"] if i["language"] in T else "en"
        t = T[lang]
        base = self.url(b.rel + "/")
        cover = (b.data.get("figures_pack") or {}).get("cover")
        img = f'<img class="cover" src="{base}figures/{cover["file"]}" width="{cover["width"]}" height="{cover["height"]}" alt="{E(i["title"])}">' if cover else ""
        rows = []
        for p in b.parts:
            L = self.links(b, p)
            pp = f"{p['printed_pages'][0]}–{p['printed_pages'][1]}" if p["kind"] != "front" else ""
            pp = f'<p class="pp">{t["pages"].capitalize()} {pp}</p>' if pp else ""
            rows.append(f"""<li><div>
<h3><a href="{L['web_page']}">{E(self.part_label(p))}</a></h3>
{pp}
<p class="files"><a href="{L['web_page']}">{t['read']}</a> <a href="{L['pdf']}">{t['pdf']} ({size(p['files']['pdf']['bytes'])})</a> <a href="{L['markdown']}">{t['md']}</a> <a href="{L['text']}">{t['txt']}</a></p></div>
<p class="copy small"><button type="button" data-copy="{L['web_page']}" data-done="{t['copied_link']}">{t['copy_link']}</button> <button type="button" data-copy-from="prompt-{p['id']}" data-done="{t['copied_prompt']}">{t['copy_prompt']}</button> <span class="said" role="status"></span></p>
<textarea id="prompt-{p['id']}" hidden readonly>{E(self.prompt(b, p))}</textarea>
</li>""")
        a = i.get("approval")
        facts = [(t["publisher"], i["publisher"]), (t["publication"], i["publication"]), (t["edition"], i["edition"] or t["edition_none"]), (t["isbn"], i["isbn"]),
                 (t["approval"], f"{a['number']}, {a['date']}" if a else None), (t["language"], t["language_name"]), (t["status"], t["status_" + b.status]), (t["version"], f"{b.version} ({b.processed})"), (t["id"], b.id)]
        facts = "".join(f"<div><dt>{k}</dt><dd>{E(str(v))}</dd></div>" for k, v in facts if v)
        get = ""
        have = self.assets.get(b.id, {})
        if have:
            li = "".join(f'<li><a href="{have[k]["url"]}">{t[k]} ({size(have[k]["bytes"])})</a></li>' for k in ("whole", "zip") if k in have)
            get = f"<section><h2>{t['download']}</h2><ul>{li}</ul><p>{t['download_note']}</p></section>"
        newer = ""
        if b.status == "superseded" and b.data.get("superseded_by"):
            nb = next((x for x in self.books if x.id == b.data["superseded_by"]), None)
            if nb:
                newer = f'<p class="newer">{t["newer"]} <a href="{self.url(nb.rel + "/")}">{E(nb.identity["title"])}, {E(nb.identity["publication"] or "")}</a></p>'
        lim = "".join(f"<li>{E(x)}</li>" for x in b.quality["limitations"])
        hist = "".join(f"<li>{h['version']}, {h['date']}: {E(h['summary'])}</li>" for h in b.history)
        body = f"""{newer}<div class="bookhead">{img}<div>
<h1>{E(i['title'])}</h1>
<p class="facts">{E(b.rights['notice'])}. {b.page_count} {t['pages']}.</p>
{self.copy_block(b, None, t)}
</div></div>
<section><h2>{t['chapters']}</h2>
{self.strip(b, t)}
<ol class="chapters">{''.join(rows)}</ol>
<p><a href="{base}topics/">{t['topics_link']}: {t['topics'].lower()}</a></p></section>
{get}
<section><h2>{t['about_book']}</h2><dl class="factlist">{facts}</dl>
<h3>{t['cite']}</h3><p>{E(b.citation)}</p>
{self.accuracy(b, t)}<h3>{t['limits']}</h3><ul>{lim}</ul>
<h3>{t['history']}</h3><ul>{hist}</ul>
<p class="files"><a href="{base}index.json">{t['json']}</a> <a href="{base}book.json">book.json</a></p></section>"""
        ld = {"@context": "https://schema.org", "@type": "Book", "name": i["title"], "isbn": i["isbn"], "inLanguage": lang, "publisher": i["publisher"], "url": base, "copyrightNotice": b.rights["notice"],
              "hasPart": [{"@type": "Chapter", "name": self.part_label(p), "url": self.part_url(b, p)} for p in b.parts if p["kind"] != "front"]}
        head = f'<link rel="alternate" type="application/json" href="{base}index.json">\n<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'
        self.page(b.rel + "/", i["title"], body, lang, f"{i['title']}. {i['publisher']}. ISBN {i['isbn']}.", self.crumbs(b, lang), head, "book")
        self.topics_page(b, lang)

    def accuracy(self, b, t):
        """Two different things, kept apart: how often programs read alike, and how often the text is right."""
        a, m = b.quality.get("accuracy_check"), b.quality.get("machine_agreement")
        out = ""
        if a:
            n, w, d = len(a["pages"]), f"{a['words']:,}", a["word_differences"]
            pg = ", ".join(a["pages"])
            if t is T["sw"]:
                out += (f"<h3>{t['accuracy']}</h3><p>Kurasa {n} zilizochaguliwa bila mpangilio (kurasa {pg}) zilichapwa upya na mkaguzi mwingine wa AI aliyeona picha za kurasa tu, kisha zikalinganishwa neno kwa neno na maandishi ya maktaba. "
                        f"Tofauti: {d} katika maneno {w}. Namba, vipimo na maneno ya kukanusha vyote vililingana.</p>"
                        f"<p>{t['uncertain']}: kurasa nyingine hazikuchapwa upya, na hakuna mtu aliyekagua kitabu kizima. Kama neno ni muhimu, lilinganishe na PDF.</p>")
            else:
                out += (f"<h3>{t['accuracy']}</h3><p>A separate AI reviewer, who saw only the page pictures, typed {n} randomly chosen pages again (pages {pg}). The two texts were compared word by word. "
                        f"Differences: {d} in {w} words. All numbers, units and negatives agreed.</p>"
                        f"<p>{t['uncertain']}: the other pages were not typed a second time, and no person has checked the whole book. When a word matters, compare it with the PDF.</p>")
        if m:
            pc = f"{100 * m['read_alike_by_two_programs'] / m['words']:.1f}%"
            out += (f"<p>{t['machine']}: {pc}. " + ("Hiki si kipimo cha usahihi, kwa sababu programu mbili zinaweza kukosea kwa namna moja." if t is T["sw"] else "This is not a measure of accuracy, because two programs can make the same mistake.") + "</p>")
        return out

    def topic_rows(self, b, p):
        """every indexed item of a part: (kind, title, page)"""
        rows = [(x["kind"], x["title"], x["page"]) for x in p["topics"]]
        fig = "Figure" if b.identity["language"] == "en" else "Kielelezo namba"
        return rows + [("figure", f"{fig} {f['number']}: {f['caption']}", f["page"]) for f in p["figures"]]

    def topics_page(self, b, lang):
        t, i = T[lang], b.identity
        out = [f"<h1>{t['topics']}</h1><p class=facts>{E(i['title'])}. {t['topics_intro']}</p>"]
        for p in b.parts:
            if p["kind"] == "front":
                continue
            rows = self.topic_rows(b, p)
            out.append(f'<section><h2><a href="{self.part_url(b, p)}">{E(self.part_label(p))}</a></h2>')
            for kind in ("topic", "task", "figure", "table", "term"):
                got = [r for r in rows if r[0] == kind]
                if got:
                    out.append(f"<h3>{t[kind]}</h3><ul class=index>" + "".join(f'<li><a href="{self.part_url(b, p)}#p{g}">{E(x)}</a> <span>{g}</span></li>' for _, x, g in got) + "</ul>")
            out.append("</section>")
        self.page(f"{b.rel}/topics/", f"{t['topics']} | {i['title']}", "\n".join(out), lang, f"{t['topics']}. {i['title']}.", self.crumbs(b, lang, True), "", "topics")

    def book_record(self, b, full=False):
        i = b.identity
        d = {"id": b.id, "title": i["title"], "subject": i["subject"], "medium": i["medium"], "language": i["language"], "level": i["level"], "resource_type": i["resource_type"],
             "publisher": i["publisher"], "year": i["year"], "edition": i["edition"], "isbn": i["isbn"], "status": b.status, "version": b.version, "url": self.url(b.rel + "/"), "index": self.url(b.rel + "/index.json")}
        if full:
            d.update({"rights": b.rights["notice"], "citation": b.citation, "superseded_by": b.data.get("superseded_by"), "limitations": b.quality["limitations"], "topics": self.url(b.rel + "/topics.json"), "downloads": {k: v["url"] for k, v in self.assets.get(b.id, {}).items()}})
        d["parts"] = []
        for p in b.parts:
            q = {"id": p["id"], "kind": p["kind"], "number": p["number"], "title": p["title"], "printed_pages": p["printed_pages"], **self.links(b, p)}
            if full:
                q.update({"citation": p["citation"], "words": p.get("words"), "sha256": {k: f["sha256"] for k, f in p["files"].items()}, "bytes": {k: f["bytes"] for k, f in p["files"].items()}})
            d["parts"].append(q)
        return d

    def card(self, b, lang="en"):
        i, base = b.identity, self.url(b.rel + "/")
        cover = (b.data.get("figures_pack") or {}).get("cover")
        img = f'<img src="{base}figures/{cover["file"]}" width="{cover["width"]}" height="{cover["height"]}" alt="" loading="lazy">' if cover else ""
        n = len([p for p in b.parts if p["kind"] != "front"])
        old = f"<br>{T['en']['status_superseded']}" if b.status == "superseded" else ""
        return f'<a class="bookcard" href="{base}" lang="{i["language"]}">{img}<span><b>{E(i["title"])}</b><small>{E(i["publication"] or "")}<br>{n} {T[lang]["chapters"].lower()}, {b.page_count} {T[lang]["pages"]}{old}</small></span></a>'

    def shelf(self, books, heading=2):
        """One table for each subject: standards down, mediums across. Empty rows and columns do not appear."""
        out = []
        for s in sorted({b.identity["subject"] for b in books}, key=lambda s: list(self.tax["subjects"]).index(s) if s in self.tax["subjects"] else 99):
            mine = [b for b in books if b.identity["subject"] == s]
            meds = [m for m in self.tax["mediums"] if any(b.identity["medium"] == m for b in mine)]
            levels = sorted({b.identity["level"] for b in mine})
            en, sw = self.name("subjects", s, "en", mine[0].identity["subject_name"]), self.name("subjects", s, "sw")
            name = en if en == sw or s not in self.tax["subjects"] else f"{en} / {sw}"
            rows = ""
            for lv in levels:
                cells = "".join('<td>' + "".join(self.card(b) for b in sorted((b for b in mine if b.identity["level"] == lv and b.identity["medium"] == m), key=lambda b: (b.status != "verified", b.identity["resource_type"], -(b.identity["year"] or 0)))) + "</td>" for m in meds)
                rows += f'<tr><th scope="row">{self.level(lv, "en")}</th>{cells}</tr>'
            out.append(f'<section class="shelf"><h{heading}><a href="{self.url(s + "/")}">{E(name)}</a></h{heading}><table><thead><tr><td></td>'
                       + "".join(f'<th scope="col">{self.name("mediums", m, "en")}</th>' for m in meds) + f"</tr></thead><tbody>{rows}</tbody></table></section>")
        return "\n".join(out)

    def label(self, books):
        """The exercise-book label: what the library holds right now, worked out from content/."""
        subj = [(self.name("subjects", s, "en", s), self.url(s + "/")) for s in self.tax["subjects"] if any(b.identity["subject"] == s for b in books)]
        subj += [(b.identity["subject_name"], self.url(b.identity["subject"] + "/")) for b in books if b.identity["subject"] not in self.tax["subjects"]]
        lv = sorted({b.identity["level"] for b in books})
        md = [m for m in self.tax["mediums"] if any(b.identity["medium"] == m for b in books)]
        a = ", ".join(f'<a href="{u}">{E(n)}</a>' for n, u in dict.fromkeys(subj))
        b_ = ", ".join(E(self.level(x, "en").replace("Standard ", "")) for x in lv)
        c = ", ".join(E(self.name("mediums", m, "en").replace(" medium", "")) for m in md)
        return f'<dl class="label"><div><dt>Subject</dt><dd>{a}</dd></div><div><dt>Standard</dt><dd>{b_}</dd></div><div><dt>Medium</dt><dd>{c}</dd></div></dl>'

    def home(self):
        body = f"""<div class="hero">
<div><h1>{E(self.lib['owner'])}<br>AI Textbook Library</h1>
{self.label(self.books)}</div>
<div class="lead"><p>{E(self.lib['description'])}</p>
<form action="{self.url('search/')}" method="get" role="search"><label for="q">Find a topic, figure or word</label><div><input id="q" name="q" type="search" required placeholder="for example: malaria"><button type="submit" class="main">Search</button></div></form></div>
</div>
<section class="whole"><h2>Give an AI tool the whole library</h2>
{self.level_block("", "All books in the library", self.books)}</section>
{self.shelf(self.books)}
<section class="steps"><h2>Use a chapter with an AI tool</h2><ol><li>Open the book and find the chapter.</li><li>Press <b>Copy AI prompt</b>.</li><li>Paste it into ChatGPT, Claude, Gemini or another AI tool and add your request at the end.</li></ol>
<p><a href="{self.url('ai/')}">More about using the library with AI, and what to do when a link does not open</a></p></section>"""
        self.page("", self.lib["name"], body, cls="home", head=f'<link rel="alternate" type="application/json" href="{self.url("index.json")}">\n<link rel="alternate" type="text/plain" href="{self.url("llms.txt")}">\n')

    def level_pages(self):
        """index pages and index.json for subject, medium and standard"""
        seen = {}
        for b in self.books:
            i = b.identity
            for path in (f"{i['subject']}/", f"{i['subject']}/{i['medium']}/", f"{i['subject']}/{i['medium']}/{i['level']}/"):
                seen.setdefault(path, []).append(b)
        for path, books in sorted(seen.items()):
            q = path.strip("/").split("/")
            i = books[0].identity
            names = [self.name("subjects", q[0], "en", i["subject_name"])] + ([self.name("mediums", q[1], "en")] if len(q) > 1 else []) + ([self.level(q[2], "en")] if len(q) > 2 else [])
            crumbs = [("Home", self.url())] + [(names[k], self.url("/".join(q[:k + 1]) + "/")) for k in range(len(q) - 1)]
            listing = "".join(f'<li><a href="{self.url(b.rel + "/")}">{E(b.identity["title"])}</a>: ' + ", ".join(f'<a href="{self.part_url(b, p)}">{E(self.part_label(p))}</a>' for p in b.parts if p["kind"] != "front") + "</li>" for b in books)
            body = f"<h1>{E(', '.join(names))}</h1>\n{self.level_block(path, ', '.join(names), books)}\n{self.shelf(books)}\n<section><h2>All chapters</h2><ul class=all>{listing}</ul></section>"
            self.page(path, f"{', '.join(names)} | {self.lib['name']}", body, crumbs=crumbs, desc=f"{', '.join(names)}: textbooks and chapters.", head=f'<link rel="alternate" type="application/json" href="{self.url(path + "index.json")}">\n')
            sub = sorted({p for p in seen if p.startswith(path) and p.count("/") == path.count("/") + 1})
            cur = {b.identity["resource_type"]: b.id for b in books if b.status == "verified"} if len(q) == 3 else None
            self.write_json(path + "index.json", {"schema": "ai-textbook-library/index/1", "path": path, "names": names, "url": self.url(path), "sections": [self.url(p + "index.json") for p in sub], **({"current": cur} if cur else {}), "resources": [self.book_record(b) for b in books]})

    def latest(self):
        """An address that always leads to the current edition of a resource."""
        for b in self.books:
            if b.status != "verified":
                continue
            key = re.sub(r"-(\d{4}|nd)(-e\d)?$", "", b.id)
            u = self.url(b.rel + "/")
            li = "".join(f'<li><a href="{self.part_url(b, p)}">{E(self.part_label(p))}</a></li>' for p in b.parts)
            self.page(f"latest/{key}/", f"Current edition: {b.identity['title']}", f'<h1>{E(b.identity["title"])}</h1><p>This address always shows the current edition in the library. Right now that is <a href="{u}">{E(b.id)}</a>, version {b.version}.</p>{self.buttons("latest", self.url(f"latest/{key}/"), self.prompt(b), T["en"], T["en"]["copy_link"], T["en"]["copy_prompt"], "", self.url(f"latest/{key}/index.json"))}<ul>{li}</ul>', crumbs=[("Home", self.url())])
            self.write_json(f"latest/{key}/index.json", self.book_record(b, True))

    def notices(self):
        """The address of a withdrawn book or chapter says so. Nothing of the content is kept."""
        here = {b.id: b for b in self.books}
        for r in self.register.records:
            i, part = book_of(r["id"])
            b = here.get(i)
            if (not part and b) or (part and (not b or r["id"] in {p["id"] for p in b.parts})) or not i:
                continue
            path = f"{expected_path(i)}/" + (f"{part}/" if part else "")
            up = f'<a href="{self.url(b.rel + "/")}">Go to the book</a> or ' if b else ""
            self.page(path, "No longer in the library", f'<h1>This {"chapter" if part else "book"} is no longer in the library</h1><p>It was taken off on {E(r["date"])}. {up}<a href="{self.url()}">{"see" if up else "See"} what the library holds now</a>.</p>', head=NOTICE + "\n", js=False)
            self.urls.remove(path)

    def search(self):
        books, parts, pages, items, words = [], [], [], [], {}
        for b in self.books:
            bi = len(books)
            books.append([b.identity["title"], self.url(b.rel + "/")])
            for p in b.parts:
                if p["kind"] == "front":
                    continue
                pi = len(parts)
                parts.append([bi, self.part_label(p), self.part_url(b, p)])
                _, body = split_front_matter((b.folder / p["files"]["markdown"]["name"]).read_text(encoding="utf-8"))
                body = re.split(r"\n## [^\n]*(?:not TIE text|si maandishi ya TET)[^\n]*\n", body)[0]
                marks = list(PAGE_MARK.finditer(body))
                topic, at = "", {}
                for k, m in enumerate(marks):
                    text = body[m.end():marks[k + 1].start() if k + 1 < len(marks) else len(body)]
                    hs = re.findall(r"^#{2,3} (.*)$", text, re.M)
                    pg = m["label"].split()[-1]
                    at[pg] = len(pages)
                    pages.append([pi, pg, "; ".join(hs[:2]) or topic])
                    if hs:
                        topic = hs[-1]
                    clean = re.sub(r"!\[[^\]]*\]\([^)]*\)|^> .*$", " ", text, flags=re.M)
                    clean = unaccent(clean)
                    for w in set(re.findall(r"[a-z]{3,}", clean)):
                        words.setdefault(w, []).append(at[pg])
                for kind, title, pg in self.topic_rows(b, p):
                    if pg in at:
                        items.append([title, kind, at[pg]])
        self.write("search/index.json", json.dumps({"books": books, "parts": parts, "pages": pages, "items": items}, ensure_ascii=False, separators=(",", ":")))
        shards = {}
        for w, v in words.items():
            shards.setdefault(w[:2], {})[w] = v
        for k, v in shards.items():
            self.write(f"search/w/{k}.json", json.dumps(dict(sorted(v.items())), separators=(",", ":")))
        idx = "".join(f'<li><a href="{self.url(b.rel + "/topics/")}">{E(b.identity["title"])}</a></li>' for b in self.books)
        self.page("search/", f"Search | {self.lib['name']}", f"""<h1>Search</h1>
<form id="search" role="search" data-base="{self.url('search/')}"><label for="q">Find a topic, figure or word</label><div><input id="q" name="q" type="search" autocomplete="off"><button type="submit" class="main">Search</button></div></form>
<div id="results" aria-live="polite"></div>
<section><h2>Topic indexes</h2><p>Every topic, activity, figure, table and vocabulary word, with its printed page.</p><ul>{idx}</ul></section>""", crumbs=[("Home", self.url())], cls="searchpage")

    def ai_page(self):
        rows = ""
        for b in self.books:
            rows += f'<h3 lang="{b.identity["language"]}">{E(b.identity["title"])}</h3><ul class=urls><li>Book: <a href="{self.url(b.rel + "/")}">{self.url(b.rel + "/")}</a></li>'
            rows += "".join(f'<li>{E(self.part_label(p))}: <a href="{self.part_url(b, p)}">{self.part_url(b, p)}</a></li>' for p in b.parts if p["kind"] != "front") + "</ul>"
        ex = self.books[0] if self.books else None
        body = f"""<h1>Use the library with AI</h1>
<section><h2>Quick way</h2><ol><li>Open a chapter.</li><li>Press <b>Copy AI prompt</b>.</li><li>Paste it into your AI tool and write your request at the end.</li></ol>
<p>The prompt asks the AI to say which link it opened and to quote the first sentence of the chapter. If it cannot do that, it has not read the chapter, and you should not rely on its answer.</p></section>
<section><h2>When the AI cannot open a link</h2><ol>
<li>Give it the text link, then the PDF link. The prompt already lists them in that order.</li>
<li>If no link opens, download the chapter PDF and attach it to your message.</li>
<li>Do not give it a ZIP file. Many AI tools cannot open ZIP links.</li></ol></section>
<section><h2>What is in every chapter</h2><ul><li>The text of the book in its original language, with the printed page number at the start of each page.</li>
<li>Every numbered figure, with its caption, the words printed in it, and a description marked “Added by the library, not TIE text”.</li>
<li>Tables, activities, experiments, exercises and vocabulary.</li>
<li>A citation that names the book, ISBN, chapter, pages and library version.</li></ul></section>
<section><h2>Addresses for tools</h2><ul class=urls><li>Overview for AI tools: <a href="{self.url('llms.txt')}">{self.url('llms.txt')}</a></li><li>Catalogue: <a href="{self.url('catalog.json')}">{self.url('catalog.json')}</a></li>
<li>There is an index.json for every subject, medium, standard and book.</li></ul></section>
<section><h2>All books and chapters</h2>{rows}</section>"""
        self.page("ai/", f"Use the library with AI | {self.lib['name']}", body, crumbs=[("Home", self.url())])

    def about_page(self):
        contact = f"<p>Contact: {E(self.lib['contact'])}</p>" if self.lib.get("contact") else ""
        ref = f"<p>Permission reference: {E(self.lib['permission_reference'])}</p>" if self.lib.get("permission_reference") else ""
        body = f"""<h1>About this library</h1>
<section><h2>Rights</h2><p>{E(self.lib['permission_statement'])}</p>{ref}<p>The textbooks remain the copyright of their publisher. This permission was given to {E(self.lib['owner'])}. It does not give other people the right to republish the books.</p><p>{E(self.lib['independence_statement'])}</p>{contact}</section>
<section><h2>How the books were prepared</h2><p>The words come from the page images of the printed books. Each page was read several times by different programs, the readings were compared, and the differences were settled by looking at the page. That comparison shows only how far the programs agree. The accuracy itself is measured on a sample: a separate reviewer types random pages again from the pictures, without seeing the library’s text. The page of each book that was measured shows the result. Printed mistakes were not corrected. They are listed at the end of each chapter as library notes.</p>
<p>The pictures in the PDFs are the ones in the original files. The hidden text behind each page was replaced with the checked text, so searching and copying work.</p></section>
<section><h2>What the labels mean</h2><dl class="factlist"><div><dt>Verified</dt><dd>All pages are present and the checks have passed.</dd></div><div><dt>Superseded</dt><dd>A newer edition is in the library. The older one stays at its address so that old citations still work.</dd></div><div><dt>No longer in the library</dt><dd>The book or chapter was taken off. Its address shows a short notice and none of the content.</dd></div></dl><p>Drafts and incomplete books are not kept on this site.</p></section>
<section><h2>Addresses and versions</h2><p>The address of a book or chapter does not change. When files are corrected, the version number goes up and the change is written in the version history on the book page. Addresses that start with <a href="{self.url('latest/' + re.sub(r'-([0-9]{4}|nd)(-e[0-9])?$', '', self.books[0].id) + '/') if self.books else self.url()}">latest/</a> always show the current edition.</p><p>The website and its tools have a version of their own, now {LIBRARY_VERSION}.</p></section>
<section><h2>Typeface</h2><p>The site uses Andika by SIL International, a typeface made for new readers. It is shared under the <a href="{self.url('assets/fonts/OFL.txt')}">SIL Open Font License</a>.</p></section>"""
        self.page("about/", f"About | {self.lib['name']}", body, crumbs=[("Home", self.url())])

    def machine_files(self):
        self.write_json("index.json", {"schema": "ai-textbook-library/index/1", "name": self.lib["name"], "description": self.lib["description"], "url": self.url(), "rights": self.lib["permission_statement"], "published": self.date,
                                       "sections": [self.url(s + "/index.json") for s in sorted({b.identity["subject"] for b in self.books})], "catalog": self.url("catalog.json"), "resources": [{k: v for k, v in self.book_record(b).items() if k != "parts"} for b in self.books]})
        self.write_json("catalog.json", {"schema": "ai-textbook-library/catalog/1", "name": self.lib["name"], "url": self.url(), "published": self.date, "resources": [self.book_record(b) for b in self.books]})
        for b in self.books:
            self.write_json(b.rel + "/index.json", {"schema": "ai-textbook-library/resource/1", **self.book_record(b, True)})
            self.write_json(b.rel + "/topics.json", {"schema": "ai-textbook-library/topics/1", "id": b.id, "title": b.identity["title"], "parts": [
                {"id": p["id"], "title": self.part_label(p), "url": self.part_url(b, p), "items": [{"kind": k, "title": x, "page": g, "url": f"{self.part_url(b, p)}#p{g}"} for k, x, g in self.topic_rows(b, p)]} for p in b.parts if p["kind"] != "front"]})
        L = [f"# {self.lib['name']}", "", f"> {self.lib['description']}", "", self.lib["permission_statement"], "",
             "Each chapter page holds the full text as plain HTML. Printed page numbers appear as [Page N] or [Ukurasa N]. Parts marked “Added by the library, not TIE text” or “Imeongezwa na maktaba, si maandishi ya TET” were not written by the publisher.",
             "Cite the textbook, ISBN, chapter and printed page. A ready citation is at the end of every chapter page.", "", f"- [Catalogue, JSON]({self.url('catalog.json')})", ""]
        for b in self.books:
            L += [f"## {b.identity['title']}", "", f"ISBN {b.identity['isbn']}. {b.rights['notice']}. Language: {b.identity['language']}. Status: {b.status}. Version {b.version}.", "", f"- [Book page]({self.url(b.rel + '/')})"]
            for p in b.parts:
                q = self.links(b, p)
                L.append(f"- [{self.part_label(p)}]({q['web_page']}): pages {p['printed_pages'][0]}–{p['printed_pages'][1]}. [Text]({q['text']}), [PDF]({q['pdf']}), [Markdown]({q['markdown']})")
            L.append("")
        self.write("llms.txt", "\n".join(L))
        self.write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{E(self.url(u))}</loc></url>\n" for u in self.urls) + "</urlset>\n")
        self.write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {self.url('sitemap.xml')}\n")
        self.write_json("state.json", self.state)
        self.write(".nojekyll", "")

    def build(self):
        if self.out.exists():
            shutil.rmtree(self.out)
        self.out.mkdir(parents=True)
        shutil.copytree(self.root / "site", self.out / "assets")
        for b in self.books:
            self.book_files(b)
            for n in range(len(b.parts)):
                self.chapter_page(b, n)
            self.book_page(b)
        self.level_pages()
        self.latest()
        self.notices()
        self.home()
        self.search()
        self.ai_page()
        self.about_page()
        self.page("404.html", "Page not found", f'<h1>This page is not in the library</h1><p>The address may be mistyped, or the book was taken off the library.</p><p><a href="{self.url()}">Go to the library</a> or <a href="{self.url("search/")}">search for a topic</a>.</p>')
        self.machine_files()
        files = [p for p in self.out.rglob("*") if p.is_file()]
        return len(files), sum(p.stat().st_size for p in files)


def unaccent(s):
    return s.lower().replace("’", "").replace("‘", "")


def check_links(out, base):
    """Every address inside the site must lead to a file that exists, and every #page to a real page mark."""
    out, bad, ids, n = Path(out), [], {}, 0
    pages = list(out.rglob("*.html"))
    for f in pages:
        ids[f] = set(re.findall(r'\bid="([^"]+)"', f.read_text(encoding="utf-8")))

    def target(u):
        p = u[len(base):].split("#")[0].split("?")[0]
        f = out / p
        return f / "index.html" if (not p or p.endswith("/")) else f

    for f in list(out.rglob("*")):
        if f.suffix not in (".html", ".json", ".txt", ".xml") or not f.is_file():
            continue
        t = f.read_text(encoding="utf-8")
        found = re.findall(r'(?:href|src|action|data-copy|data-base)="([^"]+)"', t) if f.suffix == ".html" else re.findall(re.escape(base) + r'[^\s"<>)\\]*', t)
        for u in found:
            u = html.unescape(u)
            if u.startswith("#"):
                n += 1
                if u[1:] not in ids[f]:
                    bad.append(f"{f.relative_to(out)}: no place {u} on the page")
            elif u.startswith(base):
                n += 1
                g = target(u.rstrip(".,;"))
                if not g.is_file():
                    bad.append(f"{f.relative_to(out)}: {u}")
                elif "#" in u and g in ids and u.split("#")[1] not in ids[g]:
                    bad.append(f"{f.relative_to(out)}: {u} (no such place)")
            elif not u.startswith(("http://", "https://", "mailto:")):
                bad.append(f"{f.relative_to(out)}: relative or empty link {u!r}")
    return n, bad


def main():
    a = argparse.ArgumentParser(description="Build the website.")
    a.add_argument("--root", default=str(ROOT))
    a.add_argument("--out", default=None)
    a.add_argument("--base-url", default=None)
    a.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    a.add_argument("--ref", default=os.environ.get("LIBRARY_REF", ""))
    a.add_argument("--assets", help="JSON file with the downloads that are really online")
    a.add_argument("--date", default=None)
    o = a.parse_args()
    lib = read_json(Path(o.root) / "library.json")
    base = lib.get("base_url") or o.base_url
    if not base:
        if not o.repo:
            sys.exit("Give the address with --base-url, for example --base-url http://localhost:8000/")
        owner, name = o.repo.split("/")
        base = f"https://{owner.lower()}.github.io/" + ("" if name.lower() == f"{owner.lower()}.github.io" else f"{name}/")
    if base.startswith("http://") and not re.match(r"http://(localhost|127\.0\.0\.1)", base):
        base = "https://" + base[7:]
    base = base.rstrip("/") + "/"
    out = Path(o.out) if o.out else Path(o.root) / "_site"
    assets = read_json(o.assets) if o.assets and Path(o.assets).is_file() else {}
    s = Site(o.root, out, base, o.repo if o.ref else "", o.ref, assets, o.date)
    n, total = s.build()
    links, bad = check_links(out, base)
    left = guard(out, s.register)
    bad += [f"withdrawn material: {x}" for x in left]
    for x in s.withheld:
        print(f"Left out because it was withdrawn: {x}")
    print(f"Built {n} files, {size(total)}, for {base}")
    print(f"Checked {links} links inside the site: {len(bad)} broken")
    for b in bad[:40]:
        print("  " + b)
    if total > 950 * 1048576:
        bad.append("size")
        print("The site is larger than GitHub Pages accepts (1 GB).")
    elif total > 700 * 1048576:
        print("Note: the site is over 700 MB. GitHub Pages accepts 1 GB. Plan where new books will go.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
