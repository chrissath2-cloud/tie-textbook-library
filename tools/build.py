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
import unicodedata
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from library import (ID_RE, LIBRARY_VERSION, NOT_PRINTED, PAGE_MARK, PRINTED_PAGE, PUBLIC_STATUSES, ROOT, TIE, discover, expected_path, kind_key, read_json, sha256, site_address,
                     split_front_matter, state)
import aiaccess
from withdrawals import NOTICE, Register, book_of, guard, without_parts

E = html.escape
T = {
    "en": {
        "home": "Home", "search": "Search", "for_ai": "Use with AI", "about": "About", "chapters": "Chapters", "front": "Front pages",
        "pages": "pages", "page": "Page", "read": "Read", "pdf": "PDF", "pdf_look": "PDF, the page pictures", "printed": "Printed pages", "no_isbn": "not stated in the book",
        "mark_means": "Page marks: {long} means printed page {n}. Cite the printed page, not the PDF page.", "md": "Markdown", "txt": "Text",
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
        "pages": "kurasa", "page": "Ukurasa", "read": "Soma", "pdf": "PDF", "pdf_look": "PDF, picha za kurasa", "printed": "Kurasa zilizochapishwa", "no_isbn": "haikutajwa kwenye kitabu",
        "mark_means": "Alama za kurasa: {long} maana yake ni ukurasa uliochapishwa {n}. Taja ukurasa uliochapishwa, si ukurasa wa PDF.", "md": "Markdown", "txt": "Maandishi",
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


BLOCKED = {
    "en": "A message such as “403”, “blocked” or “not allowed” usually comes from your own tool or its network, not from the library. Say so, and try the next link.",
    "sw": "Ujumbe kama “403”, “blocked” au “not allowed” kwa kawaida hutoka kwenye zana yako au mtandao wake, si kwenye maktaba. Sema hivyo, kisha jaribu kiungo kinachofuata.",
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


def span(part):
    """Printed pages of a chapter: 16–34, or 8 when it has only one page"""
    a, b = part["printed_pages"]
    return a if a == b else f"{a}–{b}"


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:60] or "s"


def render(body, base, sizes, t):
    """The library's Markdown (see docs/ADDING-CONTENT.md) to HTML. Numbers are shown exactly as printed."""
    out, toc, used = [], [], set()
    blocks = body.strip().split("\n\n")
    fence = re.compile(r"```\n(.*)\n```$", re.S)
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
        m = fence.match(b)
        if m:                                               # sums and other work whose columns matter, exactly as printed
            out.append(f'<pre class="sum">{E(m[1], quote=False)}</pre>')
            continue
        if re.match(r"\\[-#>|(0-9]", b):                      # a printed line that begins like a Markdown sign
            out.append(f"<p>{inline(b[1:])}</p>")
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
            if lv == 2 and open_page and re.search(NOT_PRINTED, text):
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
        self.marks = {}
        self.date = date or datetime.date.today().isoformat()
        self.lib = read_json(self.root / "library.json")
        self.tax = read_json(self.root / "taxonomy.json")
        self.more = [{"name": s["name"], "holds": s["holds"], "url": s["url"].rstrip("/") + "/"} for s in self.lib.get("shelves", [])]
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
        self.v = self.state["fingerprint"][:8] + sha256((self.root / "site" / "style.css").read_bytes() + (self.root / "site" / "app.js").read_bytes() + (self.root / "site" / "choose.js").read_bytes() + (self.root / "site" / "pick.js").read_bytes())[:4]

    # ------------------------------------------------ helpers
    split = {}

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
        """The name of a level, from taxonomy.json: std-04 -> Standard Four, Darasa la Nne"""
        m = re.match(r"([a-z]+)-(\d+)(?:-(\d+))?$", key)
        if not m:
            return self.name("levels", key, lang)
        n = self.tax["numbers"][lang]
        number = lambda x: n[int(x)] if int(x) < len(n) else str(int(x))
        return f"{self.name('levels', m[1], lang)} {number(m[2])}" + (f" {'to' if lang == 'en' else 'hadi'} {number(m[3])}" if m[3] else "")

    def stats(self, books):
        """What these books hold, counted from their records."""
        ch = [p for b in books for p in b.parts if p["kind"] != "front"]
        return {"books": len(books), "chapters": len(ch), "pages": sum(b.page_count for b in books), "figures": sum(len(p["figures"]) for b in books for p in b.parts)}

    def stats_line(self, books):
        word = lambda n, w: f"{n:,} {w if n != 1 else w[:-1]}"
        return ", ".join(word(n, w) for w, n in self.stats(books).items() if n)

    def language(self, b):
        """Name and writing direction of the language of a book, from taxonomy.json"""
        x = self.tax.get("languages", {}).get(b.identity["language"], {})
        return x.get("en", b.identity["language"]), x.get("direction", "ltr")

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
        out = {"web_page": self.part_url(b, p), "text": self.url(f"{b.rel}/{p['id']}.txt"), "markdown": self.url(f"{b.rel}/{f['markdown']['name']}")}
        g = self.blob(b, f["markdown"]["name"])
        if g:
            out["markdown_on_github"] = g
        out["pdf"] = self.url(f"{b.rel}/{f['pdf']['name']}")           # last on purpose: for looking, not for reading or citing
        return out

    def isbn(self, b, lang="en"):
        return b.identity["isbn"] or T[lang]["no_isbn"]

    def mark(self, b, p):
        """The first numbered page mark of a part, as the web page and as the text and Markdown files show it."""
        if p["id"] not in self.marks:
            body = (b.folder / p["files"]["markdown"]["name"]).read_text(encoding="utf-8")
            m = next((m for m in PAGE_MARK.finditer(body) if re.fullmatch(PRINTED_PAGE, f"[{m['label']}]")), None)
            self.marks[p["id"]] = (f"[{m['label']}]", m[0].strip("*"), m["label"].split()[-1]) if m else None
        return self.marks[p["id"]]

    def examples(self, books):
        """One page mark for each language, if possible one whose printed page and PDF page differ, so that nobody mixes them up."""
        out = {}
        for b in books:
            lang = b.identity["language"]
            for p in b.parts:
                m = self.mark(b, p) if p["kind"] != "front" and not (lang in out and out[lang][1]) else None
                if m:
                    clear = m[2] != str(p["pages"][0]["pdf"])
                    if clear or lang not in out:
                        out[lang] = (m, clear)
        return [m for m, _ in out.values()]

    def first_printed(self, p):
        """The printed number of PDF page 1, when every later page simply counts on from it. Otherwise None."""
        n = [x["printed"] for x in p["pages"]]
        ok = all(x.isdigit() for x in n) and all(int(x["printed"]) - x["pdf"] == int(n[0]) - 1 for x in p["pages"])
        return int(n[0]) if n and ok else None

    def mark_rule(self, b, p=None, sw=False):
        """How to read the page numbers in this part (or anywhere in this book), with its own marks as the example."""
        m, first = (self.mark(b, p), self.first_printed(p)) if p else (next(iter(self.examples([b])), None), None)
        out = []
        if m and sw:
            out.append(f"Namba za kurasa zilizochapishwa: kwenye ukurasa wa wavuti zinaonekana kama {m[0]}. Kwenye faili za maandishi na Markdown zinaonekana kama {m[1]}. "
                       "Katika aina zote mbili, namba ya ukurasa iliyochapishwa ni ile inayofuata mara moja baada ya neno “Ukurasa”. Taja namba hiyo, na usitaje kamwe namba nyingine mbili.")
        elif m:
            out.append(f"Printed page numbers: the web page shows them as {m[0]}. The text and Markdown files show them as {m[1]}. "
                       "In both forms, the printed page is the number straight after “Page”. Cite that number and never the other two.")
        if first is not None and sw:
            out.append(f"Kwenye PDF, hesabu kurasa: ukurasa wa PDF 1 ni ukurasa uliochapishwa {first}" + (f", ukurasa wa PDF 2 ni {first + 1}, na kuendelea." if len(p["pages"]) > 1 else "."))
        elif first is not None:
            out.append(f"In the PDF, count the pages instead: PDF page 1 is printed page {first}" + (f", PDF page 2 is {first + 1}, and so on." if len(p["pages"]) > 1 else "."))
        return "\n".join(out)

    def prompt(self, b, p=None):
        """The text behind “Copy AI prompt” for a chapter or a whole book."""
        sw = b.identity["language"] == "sw"
        whose = ("TET" if sw else "TIE") if TIE.search(b.identity["publisher"]) else ("mchapishaji" if sw else "the publisher’s")
        blocked = BLOCKED["sw" if sw else "en"]
        if p:
            L = self.links(b, p)
            names = {"text": "Maandishi", "markdown": "Markdown", "markdown_on_github": "Nakala ya faili ya Markdown kwenye GitHub", "pdf": "PDF, kwa ajili ya kuangalia picha na mpangilio wa ukurasa tu"} if sw else \
                    {"text": "Text", "markdown": "Markdown", "markdown_on_github": "Copy of the Markdown file on GitHub", "pdf": "PDF, only for looking at pictures and page layout"}
            alt = "\n".join(f"{n}. {names[k]}: {u}" for n, (k, u) in enumerate(((k, u) for k, u in L.items() if k != "web_page"), 1))
            pages = f"{span(p)}"
            if sw:
                return (f"Tumia sura hii ya kitabu cha kiada kuwa chanzo chako cha maudhui ya kitabu.\n\nKitabu: {b.identity['title']} (ISBN {self.isbn(b, 'sw')})\n{self.part_label(p)}, kurasa {pages}\n"
                        f"Fungua ukurasa huu: {L['web_page']}\n\nUkishindwa kuufungua, jaribu viungo hivi kwa mpangilio:\n{alt}\n{blocked}"
                        "\n\nKabla ya kujibu, taja kiungo ulichofungua. Rejelea kwa ufupi (uk. N); usinukuu zaidi ya kinachohitajika. Kama hakuna kiungo kilichofunguka, sema hivyo, usiendelee, na uniombe nikuambatishie faili ya maandishi. Usijibu kwa kumbukumbu.\n\n"
                        f"{self.mark_rule(b, p, True)}\nSehemu zenye alama “Imeongezwa na maktaba” si maandishi ya {whose}.\n\nOmbi langu: ")
            return (f"Use this textbook chapter as your source for the textbook content.\n\nBook: {b.identity['title']} (ISBN {self.isbn(b)})\n{self.part_label(p)}, printed pages {pages}\n"
                    f"Open this page: {L['web_page']}\n\nIf you cannot open it, try these links in order:\n{alt}\n{blocked}"
                    "\n\nBefore you answer, say which link you opened. Cite briefly (p. N); do not quote more than needed. If none of the links opens, say so, stop, and ask me to attach the text file. Do not answer from memory.\n\n"
                    f"{self.mark_rule(b, p)}\nParts marked “Added by the library” are not {whose} text.\n\nMy request: ")
        u = self.url(b.rel + "/")
        tree = f"https://github.com/{self.repo}/tree/{self.ref}/content/{b.rel}" if self.repo else ""
        if sw:
            return (f"Tumia kitabu hiki cha kiada kuwa chanzo chako cha maudhui ya kitabu.\n\nKitabu: {b.identity['title']} (ISBN {self.isbn(b, 'sw')})\n"
                    f"Fungua ramani yake kwanza (sura, kurasa, mada, viungo vya maandishi): {u}map.txt\nIkishindikana: {u}index.json\n"
                    + (f"Tovuti ikizuiwa, faili za sura ziko GitHub: {tree}\n" if tree else "") + blocked
                    + "\n\nFungua sehemu zinazohusu ombi langu tu. Taja viungo ulivyofungua; kama hakuna, sema hivyo na usiendelee. Usijibu kwa kumbukumbu.\n"
                    f"Taja ukurasa uliochapishwa (uk. N). {self.mark_rule(b, None, sw)}\nSehemu zenye alama “Imeongezwa na maktaba” si maandishi ya {whose}.\n\nOmbi langu: ")
        return (f"Use this textbook as your source for the textbook content.\n\nBook: {b.identity['title']} (ISBN {self.isbn(b)})\n"
                f"Open its map first (chapters, pages, topics, text links): {u}map.txt\nIf that fails: {u}index.json\n"
                + (f"If the website is blocked, the chapter files are on GitHub: {tree}\n" if tree else "") + blocked
                + "\n\nOpen only what my request needs. Say which links you opened; if none opens, say so and stop. Do not answer from memory.\n"
                f"Cite the printed page (p. N). {self.mark_rule(b, None, sw)}\nParts marked “Added by the library” are not {whose} text.\n\nMy request: ")

    # ------------------------------------------------ page frame
    def page(self, path, title, body, lang="en", desc="", crumbs=(), head="", cls="", js=True, permission=""):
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
<nav aria-label="Main"><a href="{s('search/')}">{t['search']}</a><a href="{s('ai/')}">{t['for_ai']}</a><a href="{s('choose/')}">{'Choose books' if lang == 'en' else 'Chagua vitabu'}</a><a href="{s('about/')}">{t['about']}</a></nav>
</div></header>
<main id="main" class="in">
{cr}
{body}
</main>
<footer><div class="in">
<p>{E(permission or self.lib['permission_statement'])}</p>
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
        """A short prompt for several books: one small list, then the map of the book needed, then only the chapter or part needed."""
        listing = self.url((path or "select/all/all-standards/") + "index.json")
        lines = ["Use the textbooks in this list as your only source for textbook content.", "", f"Library: {self.lib['name']}", f"Collection: {name} ({len(books)} books)",
                 f"List of the books, with the map address of each (JSON): {listing}"]
        if not path:
            lines += [f"Other books of the same library, {s['name']} ({s['holds']}): {s['url']}index.json" for s in self.more]
        if len(books) > 40:
            lines += ["Or open the section that fits:"] + sorted({self.url(path + b.rel[len(path):].split("/")[0] + "/") for b in books})
        lines += ["Open the list, then the map of the book that my request needs, then only the chapter or part needed. " + BLOCKED["en"],
                  "If nothing opens, say so, stop and ask me to paste the text. Do not answer from memory."]
        if self.repo:
            lines.append(f"The same files are also in https://github.com/{self.repo} in the folder content/.")
        marks = self.examples(books)
        rule = "Cite each fact briefly as (book, p. N), where N is the printed page number"
        if marks:
            rule += ": the number straight after “Page” or “Ukurasa” in " + "; ".join(f"{a} or {c}" for a, c, _ in marks)
        lines += [rule + ". Do not quote more than needed. Use the book's language. Parts marked “Added by the library” or “Imeongezwa na maktaba” are not TIE text. If you cannot see a picture, say so.",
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
            names = {"web_page": t["web_page"], "text": t["txt"], "pdf": t["pdf_look"], "markdown": t["md"], "markdown_on_github": t["github"]}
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
        ld = {"@context": "https://schema.org", "@type": ["LearningResource", "Chapter"], "name": title, "inLanguage": i["language"], "url": L["web_page"], "identifier": p["id"],
              "pageStart": p["printed_pages"][0], "pageEnd": p["printed_pages"][1], "version": b.version, "educationalLevel": i["level_name"],
              "isPartOf": {"@type": "Book", "name": i["title"], "isbn": i["isbn"], "url": base, "publisher": i["publisher"], "copyrightNotice": b.rights["notice"]},
              "encoding": [{"@type": "MediaObject", "encodingFormat": a, "contentUrl": c} for a, c in (("text/plain", L["text"]), ("text/markdown", L["markdown"]), ("application/pdf", L["pdf"]))]}
        head = (f'<link rel="alternate" type="text/plain" href="{L["text"]}">\n<link rel="alternate" type="text/markdown" href="{L["markdown"]}">\n'
                f'<link rel="alternate" type="application/pdf" href="{L["pdf"]}">\n<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<" + chr(92) + "/")}</script>\n')
        items = "".join(f'<li class="t{a}"><a href="#{h}">{inline(x)}</a></li>' for a, x, h in toc)
        pdf = p["files"]["pdf"]
        body_html = f"""<div class="chead">
<p class="ofbook"><a href="{base}">{E(i['title'])}</a></p>
<h1>{E(title)}</h1>
<p class="facts">{t['pages'].capitalize()} {E(span(p))}. {E(b.rights['notice'])}.</p>
{self.copy_block(b, p, t)}
<p class="files"><a href="{L['text']}">{t['txt']}</a> <a href="{L['markdown']}">{t['md']}</a> <a href="{L['pdf']}">{t['pdf_look']} ({size(pdf['bytes'])})</a></p>
</div>
{f'<details class="toc"><summary>{t["in_chapter"]}</summary><ul>{items}</ul></details>' if items else ''}
<article class="sheet" lang="{i['language']}"{' dir="rtl"' if self.language(b)[1] == 'rtl' else ''}>
{text}
</article>
<section class="cite"><h2>{t['cite']}</h2><p>{E(p['citation'])}</p></section>
<nav class="near" aria-label="{t['chapters']}">{near}</nav>"""
        rel = f"{b.rel}/{p['id'][len(b.id) + 1:]}/"
        self.page(rel, f"{title} | {i['title']}", body_html, lang, f"{i['title']}. {title}. {t['pages']} {span(p)}.", self.crumbs(b, lang, True), head, "chapter", permission=b.rights.get("permission", ""))
        # plain text copy: the same words, with the addresses on top
        mk = self.mark(b, p)
        shown = aiaccess.text_body(body.strip(), self.url(b.rel + "/"), aiaccess.descriptions(self.root, b.id), aiaccess.lang(b))
        lines = [f"{i['title']}", title, f"{t['printed']}: {span(p)}", f"ISBN {self.isbn(b, lang)}. {b.rights['notice']}.", f"{t['web_page']}: {L['web_page']}", f"{t['md']}: {L['markdown']}"]
        lines += [f"{t['github']}: {L['markdown_on_github']}"] if "markdown_on_github" in L else []
        lines += [f"{t['pdf_look']}: {L['pdf']}", f"{t['cite']}: {p['citation']}"] + ([t["mark_means"].format(long=mk[1], n=mk[2])] if mk else []) + ["", shown, ""]
        self.write(f"{b.rel}/{p['id']}.txt", "\n".join(lines))
        if p["kind"] != "front":
            pieces = aiaccess.part_files(self, b, p, shown)
            if pieces:
                self.split[p["id"]] = pieces

    def strip(self, b, t):
        """Chapters drawn in proportion to their printed pages."""
        ch = [p for p in b.parts if p["kind"] != "front"]
        out = []
        for p in ch:
            n = len(p["pages"])
            out.append(f'<li style="flex-grow:{n}"><a href="{self.part_url(b, p)}" title="{E(self.part_label(p))}, {t["pages"]} {span(p)}"><b>{p["number"]}</b><span>{p["printed_pages"][0]}</span></a></li>')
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
            pp = f"{span(p)}" if p["kind"] != "front" else ""
            pp = f'<p class="pp">{t["pages"].capitalize()} {pp}</p>' if pp else ""
            rows.append(f"""<li><div>
<h3><a href="{L['web_page']}">{E(self.part_label(p))}</a></h3>
{pp}
<p class="files"><a href="{L['web_page']}">{t['read']}</a> <a href="{L['text']}">{t['txt']}</a> <a href="{L['markdown']}">{t['md']}</a> <a href="{L['pdf']}">{t['pdf']} ({size(p['files']['pdf']['bytes'])})</a></p></div>
<p class="copy small"><button type="button" data-copy="{L['web_page']}" data-done="{t['copied_link']}">{t['copy_link']}</button> <button type="button" data-copy-from="prompt-{p['id']}" data-done="{t['copied_prompt']}">{t['copy_prompt']}</button> <span class="said" role="status"></span></p>
<textarea id="prompt-{p['id']}" hidden readonly>{E(self.prompt(b, p))}</textarea>
</li>""")
        a = i.get("approval")
        facts = [(t["publisher"], i["publisher"]), (t["publication"], i["publication"]), (t["edition"], i["edition"] or t["edition_none"]), (t["isbn"], i["isbn"]),
                 (t["approval"], f"{a['number']}, {a['date']}" if a else None), (t["language"], t["language_name"] if lang == i["language"] else self.language(b)[0]), (t["status"], t["status_" + b.status]), (t["version"], f"{b.version} ({b.processed})"), (t["id"], b.id)]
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
        ld = {"@context": "https://schema.org", "@type": "Book", "name": i["title"], "isbn": i["isbn"], "inLanguage": i["language"], "publisher": i["publisher"], "url": base, "copyrightNotice": b.rights["notice"],
              "hasPart": [{"@type": "Chapter", "name": self.part_label(p), "url": self.part_url(b, p)} for p in b.parts if p["kind"] != "front"]}
        head = f'<link rel="alternate" type="application/json" href="{base}index.json">\n<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'
        self.page(b.rel + "/", i["title"], body, lang, f"{i['title']}. {i['publisher']}. ISBN {i['isbn']}.", self.crumbs(b, lang), head, "book", permission=b.rights.get("permission", ""))
        self.topics_page(b, lang)

    def accuracy(self, b, t):
        """Two different things, kept apart: how often programs read alike, and how often the text is right."""
        a, m = b.quality.get("accuracy_check"), b.quality.get("machine_agreement")
        out = ""
        if a:
            n, w, d = len(a["pages"]), f"{a['words']:,}", a["word_differences"]
            pg = ", ".join(a["pages"])
            person = a.get("reviewer") == "person"
            if t is T["sw"]:
                out += (f"<h3>{t['accuracy']}</h3><p>Kurasa {n} zilizochaguliwa bila mpangilio (kurasa {pg}) zilichapwa upya na {'mtu' if person else 'mkaguzi mwingine wa AI'} aliyeona picha za kurasa tu, kisha zikalinganishwa neno kwa neno na maandishi ya maktaba. "
                        f"Tofauti: {d} katika maneno {w}. Namba, vipimo na maneno ya kukanusha vyote vililingana.</p>"
                        f"<p>{t['uncertain']}: kurasa nyingine hazikuchapwa upya, na hakuna mtu aliyekagua kitabu kizima. Kama neno ni muhimu, lilinganishe na PDF.</p>")
            else:
                out += (f"<h3>{t['accuracy']}</h3><p>{'A person' if person else 'A separate AI reviewer'}, who saw only the page pictures, typed {n} randomly chosen pages again (pages {pg}). The two texts were compared word by word. "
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
        named = lambda f: f"{f.get('label') or fig} {f['number']}" + (f": {f['caption']}" if f["caption"] else "")
        return rows + [("figure", named(f) if f["number"] else f["caption"], f["page"]) for f in p["figures"] if f["number"] or f["caption"]]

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
        self.page(f"{b.rel}/topics/", f"{t['topics']} | {i['title']}", "\n".join(out), lang, f"{t['topics']}. {i['title']}.", self.crumbs(b, lang, True), "", "topics", permission=b.rights.get("permission", ""))

    def how_to_use(self, books):
        """The same short instructions in every index.json, because an AI tool may open only one of them."""
        marks = self.examples(books)
        return {"read_in_this_order": ["web_page", "text", "markdown"] + (["markdown_on_github"] if self.repo else []),
                "pdf": "Page pictures, for looking at figures and layout. Text taken out of a PDF may lack the ISBN and the printed page numbers. pdf_page_1_is_printed_page tells you how to count.",
                "cite": "Give the textbook, the ISBN, the chapter and the printed page. Do not cite PDF page numbers.",
                "page_marks": {"short": [m[0] for m in marks], "long": [m[1] for m in marks], "pattern": PRINTED_PAGE,
                               "rule": "The printed page is the number straight after “Page” or “Ukurasa”. The other numbers in the long form are PDF pages."},
                "added_by_the_library": "Parts marked “Added by the library, not TIE text” or “Imeongezwa na maktaba, si maandishi ya TET” were not written by the publisher."}

    def tree(self, books):
        """Subjects, their mediums and their standards, each with its own page and its own smaller index."""
        out = []
        for s in sorted({b.identity["subject"] for b in books}):
            mine = [b for b in books if b.identity["subject"] == s]
            meds = []
            for m in sorted({b.identity["medium"] for b in mine}):
                of = [b for b in mine if b.identity["medium"] == m]
                stds = [{"id": lv, "name": self.level(lv, "en"), "name_sw": self.level(lv, "sw"), "url": self.url(f"{s}/{m}/{lv}/"), "index": self.url(f"{s}/{m}/{lv}/index.json"),
                         "books": [b.id for b in of if b.identity["level"] == lv]} for lv in sorted({b.identity["level"] for b in of})]
                meds.append({"id": m, "name": self.name("mediums", m, "en"), "name_sw": self.name("mediums", m, "sw"), "url": self.url(f"{s}/{m}/"), "index": self.url(f"{s}/{m}/index.json"), "standards": stds})
            out.append({"id": s, "name": self.name("subjects", s, "en", mine[0].identity["subject_name"]), "name_sw": self.name("subjects", s, "sw", mine[0].identity["subject_name"]),
                        "url": self.url(s + "/"), "index": self.url(s + "/index.json"), "mediums": meds})
        return out

    def book_record(self, b, full=False):
        i = b.identity
        ch = [p for p in b.parts if p["kind"] != "front"]
        d = {"id": b.id, "title": i["title"], "subject": i["subject"], "subject_name": self.name("subjects", i["subject"], "en", i["subject_name"]), "medium": i["medium"], "medium_name": self.name("mediums", i["medium"], "en"),
             "language": i["language"], "level": i["level"], "level_name": self.level(i["level"], "en"), "resource_type": i["resource_type"], "resource_type_name": i["resource_type_name"],
             "publisher": i["publisher"], "year": i["year"], "edition": i["edition"], "isbn": i["isbn"], "status": b.status, "version": b.version, "chapters": len(ch), "pages": b.page_count,
             "url": self.url(b.rel + "/"), "map": self.url(b.rel + "/map.txt"), "index": self.url(b.rel + "/index.json")}
        record = self.blob(b, "book.json")
        if record:
            d["record_on_github"] = record
        if full:
            d.update({"rights": b.rights["notice"], "citation": b.citation, "superseded_by": b.data.get("superseded_by"), "limitations": b.quality["limitations"], "topics": self.url(b.rel + "/topics.json"), "downloads": {k: v["url"] for k, v in self.assets.get(b.id, {}).items()}})
        d["parts"] = []
        for p in b.parts:
            q = {"id": p["id"], "kind": p["kind"], "number": p["number"], "label": p["label"], "title": p["title"], "printed_pages": p["printed_pages"], "pdf_pages": len(p["pages"]), "pdf_page_1_is_printed_page": p["pages"][0]["printed"], **self.links(b, p)}
            if full:
                q.update({"citation": p["citation"], "words": p.get("words"), "printed_to_pdf_page": {x["printed"]: x["pdf"] for x in p["pages"]}, "sha256": {k: f["sha256"] for k, f in p["files"].items()}, "bytes": {k: f["bytes"] for k, f in p["files"].items()}})
            d["parts"].append(q)
        return d

    def card(self, b, lang="en"):
        i, base = b.identity, self.url(b.rel + "/")
        cover = (b.data.get("figures_pack") or {}).get("cover")
        img = f'<img src="{base}figures/{cover["file"]}" width="{cover["width"]}" height="{cover["height"]}" alt="" loading="lazy">' if cover else ""
        n = len([p for p in b.parts if p["kind"] != "front"])
        old = f"<br>{T['en']['status_superseded']}" if b.status == "superseded" else ""
        return f'<a class="bookcard" href="{base}" lang="{i["language"]}">{img}<span><b>{E(i["title"])}</b><small>{E(i["publication"] or "")}<br>{n} {T[lang]["chapters"].lower() if n != 1 else "chapter"}, {b.page_count} {T[lang]["pages"]}{old}</small></span></a>'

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
<p class="stats">{f"In the library now: {self.stats_line(self.books)}." if self.books else "No books yet."}</p>
<form action="{self.url('search/')}" method="get" role="search"><label for="q">Find a topic, figure or word</label><div><input id="q" name="q" type="search" required placeholder="for example: malaria"><button type="submit" class="main">Search</button></div></form></div>
</div>
<section class="whole"><h2>Give an AI tool the whole library</h2>
{self.level_block("", "All books in the library", self.books)}
<p><a href="{self.url('choose/')}">Or choose only the medium, standards and subjects you need</a></p></section>
{self.shelf(self.books)}{self.shelves()}
<section class="steps"><h2>Use a chapter with an AI tool</h2><ol><li>Open the book and find the chapter.</li><li>Press <b>Copy AI prompt</b>.</li><li>Paste it into ChatGPT, Claude, Gemini or another AI tool and add your request at the end.</li></ol>
<p><a href="{self.url('ai/')}">More about using the library with AI, and what to do when a link does not open</a></p></section>"""
        self.page("", self.lib["name"], body, cls="home", head=f'<link rel="alternate" type="application/json" href="{self.url("index.json")}">\n<link rel="alternate" type="text/plain" href="{self.url("llms.txt")}">\n')

    def shelves(self):
        """Other websites of the same library, for the time when one website is full (library.json, "shelves")."""
        rows = "".join(f'<li><a href="{E(s["url"])}">{E(s["name"])}</a>: {E(s["holds"])}</li>' for s in self.more)
        return f'\n<section class="shelves"><h2>More books of this library</h2><ul class=all>{rows}</ul></section>' if rows else ""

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
            body = f"<h1>{E(', '.join(names))}</h1>\n<p class=facts>{self.stats_line(books)}</p>\n{self.level_block(path, ', '.join(names), books)}\n{self.shelf(books)}\n<section><h2>All chapters</h2><ul class=all>{listing}</ul></section>"
            self.page(path, f"{', '.join(names)} | {self.lib['name']}", body, crumbs=crumbs, desc=f"{', '.join(names)}: textbooks and chapters.", head=f'<link rel="alternate" type="application/json" href="{self.url(path + "index.json")}">\n')
            sub = sorted({p for p in seen if p.startswith(path) and p.count("/") == path.count("/") + 1})
            cur = {kind_key(b.id).split(f"-{ID_RE.match(b.id)['medium']}-", 1)[1]: b.id for b in books if b.status == "verified"} if len(q) == 3 else None
            self.write_json(path + "index.json", {"schema": "ai-textbook-library/index/1", "path": path, "names": names, "url": self.url(path), "counts": self.stats(books), "how_to_use": self.how_to_use(books), "sections": [self.url(p + "index.json") for p in sub], **({"current": cur} if cur else {}), "resources": [self.book_record(b) for b in books]})

    def moved_pages(self):
        """A book of a common subject that was first published under one medium keeps those list addresses too."""
        old = {}
        for b in self.books:
            i, was = b.identity, ID_RE.match(b.id)["medium"]
            if was != i["medium"]:
                s, lv = i["subject"], i["level"]
                for path, new in ((f"{s}/{was}/", f"{s}/{i['medium']}/"), (f"{s}/{was}/{lv}/", f"{s}/{i['medium']}/{lv}/")):
                    old.setdefault((path, new), []).append(b)
        for (path, new), books in sorted(old.items()):
            name = self.name("subjects", books[0].identity["subject"], "en")
            body = f'<h1>{E(name)}</h1>\n<p>This address is kept for old links. {E(name)} is one subject for all schools: <a href="{self.url(new)}">open the current list</a>.</p>\n{self.shelf(books)}'
            self.page(path, f"{name} | {self.lib['name']}", body, crumbs=[("Home", self.url())], head=f'<link rel="canonical" href="{self.url(new)}">\n')
            self.write_json(path + "index.json", {"schema": "ai-textbook-library/index/1", "path": path, "names": [name], "url": self.url(path), "moved_to": self.url(new + "index.json"), "resources": [self.book_record(b) for b in books]})

    def choose_pages(self):
        """A filtered part of the library for AI tools: fixed pages that any tool can open, and one page to choose from them.
        select/<medium>[-without-common]/<all-standards|std-NN>/[<subject>/]"""
        common = [s for s in self.tax.get("common_subjects", []) if any(b.identity["subject"] == s for b in self.books)]
        views = {"all": None, "english": "em", "kiswahili": "km"}
        view_names = {"all": "All books", "english": "English Medium", "kiswahili": "Kiswahili Medium"}
        order = list(self.tax["subjects"])
        keys = sorted({b.identity["subject"] for b in self.books}, key=lambda s: (order.index(s) if s in order else 99, s))
        first = {s: next(b for b in self.books if b.identity["subject"] == s) for s in keys}
        subjects = [{"id": s, "name": self.name("subjects", s, "en", first[s].identity["subject_name"])} for s in keys]
        levels = [{"id": lv, "name": self.level(lv, "en")} for lv in sorted({b.identity["level"] for b in self.books})]
        records = []
        for b in self.books:
            r = self.book_record(b)
            records.append({k: r[k] for k in ("id", "title", "subject", "subject_name", "medium", "medium_name", "language", "level", "level_name", "isbn", "status", "version", "chapters", "url", "index", "map")})
        rules = ("How to work: open the map of each book that my request needs, then only the chapter or part needed. " + BLOCKED["en"] + " If nothing opens, say so, stop and ask me to paste the text. "
                 "Do not answer from memory. Cite each fact briefly as (book, p. N) with the printed page number; do not quote more than needed. Use the book's language. "
                 "Parts marked “Added by the library” are not TIE text. If you cannot see a picture, say so.\n\nMy request: ")
        how = self.how_to_use(self.books)
        for view, medium in views.items():
            for with_common in (True, False):
                pool = [r for r in records if (with_common if r["subject"] in common else medium in (None, r["medium"]))]
                for lv in [None] + [x["id"] for x in levels]:
                    for s in [None] + keys:
                        found = [r for r in pool if lv in (None, r["level"]) and s in (None, r["subject"])]
                        if not found:
                            continue
                        path = f"select/{view}{'' if with_common else '-without-common'}/{lv or 'all-standards'}/" + (f"{s}/" if s else "")
                        said = f"{view_names[view]}; common subjects {'included' if with_common else 'not included'}; {self.level(lv, 'en') if lv else 'all standards'}; " + (next(x['name'] for x in subjects if x['id'] == s) if s else "all subjects")
                        self.write_json(path + "index.json", {"schema": "ai-textbook-library/selection/1", "name": self.lib["name"], "selection": said, "url": self.url(path), "count": len(found), "how_to_use": how, "resources": found})
                        rows = "".join(f'<li>{E(r["title"])} ({E(r["level_name"])}, {E(r["medium_name"])}{", ISBN " + E(r["isbn"]) if r["isbn"] else ""}): <a href="{r["url"]}">book</a>, <a href="{r["index"]}">chapters and text addresses (JSON)</a></li>' for r in found)
                        body = (f'<h1>Selected textbooks</h1>\n<p>{E(said)}. {len(found)} book{"s" if len(found) != 1 else ""}. Use only these books for this selection.</p>\n'
                                f'<p><a href="{self.url(path + "index.json")}">This list as JSON</a>. <a href="{self.url("choose/")}">Choose other books</a></p>\n<ul class=all>{rows}</ul>\n'
                                f'<section><h2>For AI tools</h2><p>{E(" ".join(rules.replace("My request:", "").split()))}</p></section>')
                        self.page(path, f"Selected textbooks: {said} | {self.lib['name']}", body, crumbs=[("Home", self.url()), ("Choose books for AI", self.url("choose/"))],
                                  head=f'<link rel="alternate" type="application/json" href="{self.url(path + "index.json")}">\n')

        data = json.dumps({"name": self.lib["name"], "base": self.base, "views": views, "viewNames": view_names, "common": common, "levels": levels, "subjects": subjects, "books": records, "rules": rules},
                          ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

        def box(kind, name, value, label, on=True):
            return f'<label><input type="{kind}" name="{name}" value="{value}"{" checked" if on else ""}> {E(label)}</label>'
        buttons = "".join(f'<button type="button"{cls} data-choose="{k}" data-copy="" data-done="{done}">{label}</button>' for k, label, done, cls in (
            ("link", "Copy AI Link", "AI link copied", ' class="main"'), ("prompt", "Copy AI Prompt", "AI prompt copied", ""), ("json", "Copy JSON Index", "JSON index copied", "")))
        ready = "".join(f'<li><a href="{self.url(f"select/{v}/all-standards/")}">{n}</a></li>' for v, n in view_names.items()
                        if any(v == "all" or r["medium"] == views[v] or r["subject"] in common for r in records))
        names = ", ".join(x["name"] for x in subjects if x["id"] in common)
        body = f"""<h1>Choose books for AI</h1>
<p>First choose the medium, standards and subjects. The <a href="{self.url()}">whole library</a> is still available.</p>
<form id="choose" data-root="{self.url()}" hidden>
<fieldset><legend>Medium</legend>{"".join(box("radio", "medium", v, n, v == "all") for v, n in view_names.items())}</fieldset>
<fieldset><legend>Common subjects</legend>{box("checkbox", "common", "yes", f"Include common subjects ({names})")}</fieldset>
<fieldset><legend>Standards</legend>{"".join(box("checkbox", "level", x["id"], x["name"]) for x in levels)}</fieldset>
<fieldset><legend>Subjects</legend>{"".join(box("checkbox", "subject", x["id"], x["name"]) for x in subjects)}</fieldset>
<section id="pick" hidden><h2>Copy the textbook text (works in any AI tool)</h2>
<p>Tick books, then chapters, topics or pages. The text itself is copied, so your AI tool does not need to open any website.</p>
<fieldset><legend>Books</legend><div id="pick-books"></div></fieldset>
<fieldset><legend>Task / Kazi</legend><select id="pick-task" aria-label="Task"></select>
<label>Details (number of questions, marks, time) <textarea id="pick-details" rows="3"></textarea></label>
<label>Output format you want (optional) <input type="text" id="pick-format" placeholder="e.g. Word table, Google Form, HTML page"></label></fieldset>
<p id="pick-size" role="status"></p>
<div class="copy"><button type="button" class="main" id="pick-copy" data-copy="" data-done="Copied. Paste it in your AI tool." disabled>Copy text for AI</button><button type="button" id="pick-save" disabled>Download .txt</button><span class="said" role="status"></span></div>
</section>
<h2>Links (only for AI tools that can open web pages)</h2>
<p>Ordinary chat often cannot open links. Use these with an AI that browses, or a browser assistant.</p>
<p id="count" role="status"></p>
<div class="copy">{buttons}<span class="said" role="status"></span></div>
<details class="prompt"><summary>See the links and the books</summary><textarea id="links" readonly rows="5" aria-label="Links to the selected books"></textarea><ul id="chosen"></ul></details>
</form>
<noscript><p>Without JavaScript, open one of these ready lists:</p><ul>{ready}</ul></noscript>
<script type="application/json" id="choose-data">{data}</script>
<script src="{self.url("assets/choose.js")}?v={self.v}" defer></script>
<script src="{self.url("assets/pick.js")}?v={self.v}" defer></script>"""
        self.page("choose/", f"Choose books for AI | {self.lib['name']}", body, crumbs=[("Home", self.url())])

    def latest(self):
        """An address that always leads to the current edition of a resource."""
        for b in self.books:
            if b.status != "verified":
                continue
            key = kind_key(b.id)
            u = self.url(b.rel + "/")
            li = "".join(f'<li><a href="{self.part_url(b, p)}">{E(self.part_label(p))}</a></li>' for p in b.parts)
            self.page(f"latest/{key}/", f"Current edition: {b.identity['title']}", f'<h1>{E(b.identity["title"])}</h1><p>This address always shows the current edition in the library. Right now that is <a href="{u}">{E(b.id)}</a>, version {b.version}.</p>{self.buttons("latest", self.url(f"latest/{key}/"), self.prompt(b), T["en"], T["en"]["copy_link"], T["en"]["copy_prompt"], "", self.url(f"latest/{key}/index.json"))}<ul>{li}</ul>', crumbs=[("Home", self.url())])
            self.write_json(f"latest/{key}/index.json", {"how_to_use": self.how_to_use([b]), **self.book_record(b, True)})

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
                body = re.split(rf"\n## [^\n]*(?:{NOT_PRINTED})[^\n]*\n", body)[0]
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
                    for w in search_words(clean):
                        words.setdefault(w, []).append(at[pg])
                for kind, title, pg in self.topic_rows(b, p):
                    if pg in at:
                        items.append([title, kind, at[pg]])
        self.write("search/index.json", json.dumps({"books": books, "parts": parts, "pages": pages, "items": items}, ensure_ascii=False, separators=(",", ":")))
        shards = {}
        for w, v in words.items():
            shards.setdefault(w[:2] if "a" <= w[0] <= "z" else f"u{ord(w[0]):04x}", {})[w] = v
        for k, v in shards.items():
            self.write(f"search/w/{k}.json", json.dumps(dict(sorted(v.items())), separators=(",", ":")))
        idx = "".join(f'<li><a href="{self.url(b.rel + "/topics/")}">{E(b.identity["title"])}</a></li>' for b in self.books)
        self.page("search/", f"Search | {self.lib['name']}", f"""<h1>Search</h1>
<form id="search" role="search" data-base="{self.url('search/')}"><label for="q">Find a topic, figure or word</label><div><input id="q" name="q" type="search" autocomplete="off"><button type="submit" class="main">Search</button></div></form>
<div id="results" aria-live="polite"></div>
<section><h2>Topic indexes</h2><p>Every topic, activity, figure, table and vocabulary word, with its printed page.</p><ul>{idx}</ul></section>""", crumbs=[("Home", self.url())], cls="searchpage")

    def ai_page(self):
        rows, many = "", len(self.books) > 60
        for b in self.books:
            u = self.url(b.rel + "/")
            if many:
                continue
            rows += f'<h3 lang="{b.identity["language"]}">{E(b.identity["title"])}</h3><p>ISBN {E(self.isbn(b))}</p><ul class=urls><li>Book: <a href="{u}">{u}</a></li><li>JSON index: <a href="{u}index.json">{u}index.json</a></li>'
            rows += "".join(f'<li>{E(self.part_label(p))}, printed pages {span(p)}: <a href="{self.part_url(b, p)}">{self.part_url(b, p)}</a></li>' for p in b.parts if p["kind"] != "front") + "</ul>"
        if many:
            rows = "<ul class=urls>" + "".join(f'<li>{E(s["name"])}, {E(m["name"])}, {E(l["name"])}: <a href="{l["url"]}">{l["url"]}</a></li>' for s in self.tree(self.books) for m in s["mediums"] for l in m["standards"]) + "</ul>"
        ex, marks = self.examples(self.books), ""
        if ex:
            m = ex[0]
            marks = f"""
<section id="page-marks"><h2>How page numbers are written</h2><dl class="factlist"><div><dt>On web pages</dt><dd><code>{E(m[0])}</code></dd></div><div><dt>In text and Markdown files</dt><dd><code>{E(m[1])}</code></dd></div></dl>
<p>Both mean printed page {m[2]}. The printed page is always the number straight after “Page” or “Ukurasa”. Cite that number. The other numbers say where the page is in the PDF files.</p></section>"""
        hub = f'<li>If the tool cannot open this website at all, use the “{T["en"]["github"]}” link. It leads to the same words at another address.</li>' if self.repo else ""
        body = f"""<h1>Use the library with AI</h1>
<section><h2>Quick way</h2><ol><li>Open a chapter.</li><li>Press <b>Copy AI prompt</b>.</li><li>Paste it into your AI tool and write your request at the end.</li></ol>
<p>The prompt asks the AI to say which link it opened and to quote the first sentence of the chapter. If it cannot do that, it has not read the chapter, and you should not rely on its answer.</p></section>
<section><h2>Which form to give an AI tool</h2><ol><li>The <b>web page</b> of the chapter. Almost every tool can read it.</li><li>The <b>text</b> file, when the web page does not open.</li><li>The <b>Markdown</b> file. It has the same words, but some tools do not accept this file type.</li></ol>
<p>The <b>PDF</b> shows the pages as they look in the book. Use it for pictures and layout. Do not use it for citations, because the text that a tool takes out of a PDF may lack the ISBN and the printed page numbers.</p></section>{marks}
<section id="not-opening"><h2>When the AI cannot open a link</h2>
<p>First open the link yourself in a browser. If it opens for you, the website works, and the limit is in the AI tool.</p>
<dl class="factlist">
<div><dt>403, blocked, not allowed, no internet access</dt><dd>The AI tool’s own network did not let the request out. It never reached this website.<br><b>What to do:</b> Turn on web search or browsing in the tool, or try the next link in the prompt.</dd></div>
<div><dt>The link is not verified, or is not a known public address</dt><dd>Some tools, such as ChatGPT, open by themselves only the exact addresses that they already know from the public web.<br><b>What to do:</b> Confirm the link if the tool asks you, or attach the text file.</dd></div>
<div><dt>It opened an older version</dt><dd>The tool kept a copy from an earlier visit.<br><b>What to do:</b> Ask it to open the link again, or attach the text file.</dd></div>
<div><dt>It read only a part</dt><dd>The tool shortens long pages.<br><b>What to do:</b> Ask for the rest, naming the printed pages that you need.</dd></div>
<div><dt>404, page not found</dt><dd>The address is mistyped, or the book was taken off.<br><b>What to do:</b> Copy the link again from this website.</dd></div></dl>
<ul>{hub}<li>If no link opens, download the text file of the chapter and attach it to your message. Attach the PDF too when you need the pictures.</li>
<li>Do not give it a ZIP file. Many AI tools cannot open ZIP links.</li></ul></section>
<section><h2>What is in every chapter</h2><ul><li>The text of the book in its original language, with the printed page number at the start of each page.</li>
<li>Every numbered figure, with its caption, the words printed in it, and a description marked “Added by the library, not TIE text”.</li>
<li>Tables, activities, experiments, exercises and vocabulary.</li>
<li>A citation that names the book, ISBN, chapter, pages and library version.</li></ul></section>
<section><h2>Addresses for tools</h2><ul class=urls><li>Complete index with every subject, medium, standard, book, chapter, ISBN, printed page range and address: <a href="{self.url('index.json')}">{self.url('index.json')}</a></li>
<li>Overview as text: <a href="{self.url('llms.txt')}">{self.url('llms.txt')}</a></li><li>Catalogue: <a href="{self.url('catalog.json')}">{self.url('catalog.json')}</a></li>
<li>Every subject, medium, standard and book has a smaller index.json at the end of its own address.</li></ul></section>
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
<section><h2>Addresses and versions</h2><p>The address of a book or chapter does not change. When files are corrected, the version number goes up and the change is written in the version history on the book page. Addresses that start with <a href="{self.url('latest/' + kind_key(self.books[0].id) + '/') if self.books else self.url()}">latest/</a> always show the current edition.</p><p>The website and its tools have a version of their own, now {LIBRARY_VERSION}.</p></section>
<section><h2>Typeface</h2><p>The site uses Andika by SIL International, a typeface made for new readers. It is shared under the <a href="{self.url('assets/fonts/OFL.txt')}">SIL Open Font License</a>.</p></section>"""
        self.page("about/", f"About | {self.lib['name']}", body, crumbs=[("Home", self.url())])

    def machine_files(self):
        # The complete index. The instructions and the subject tree come first, so a tool that reads only the beginning of a long file can still go on.
        self.write_json("index.json", {"schema": "ai-textbook-library/index/1", "name": self.lib["name"], "description": self.lib["description"], "url": self.url(), "library_version": LIBRARY_VERSION, "published": self.date,
                                       "counts": {"subjects": len({b.identity["subject"] for b in self.books}), **self.stats(self.books)},
                                       **({"other_shelves": [{**s, "index": s["url"] + "index.json"} for s in self.more]} if self.more else {}),
                                       "how_to_use": {**self.how_to_use(self.books), "large_library": "This file lists every book and chapter. Every subject, medium and standard below has a smaller index of its own. Open that one when this file is too long for your tool."},
                                       "subjects": self.tree(self.books), "rights": self.lib["permission_statement"],
                                       "sections": [self.url(s + "/index.json") for s in sorted({b.identity["subject"] for b in self.books})], "catalog": self.url("catalog.json"), "resources": [self.book_record(b) for b in self.books]})
        self.write_json("catalog.json", {"schema": "ai-textbook-library/catalog/1", "name": self.lib["name"], "url": self.url(), "published": self.date, "resources": [self.book_record(b) for b in self.books]})
        for b in self.books:
            record = self.book_record(b, True)
            for part in record["parts"]:
                if part["id"] in self.split:
                    part["text_parts"] = self.split[part["id"]]
            self.write(b.rel + "/map.txt", aiaccess.book_map(self, b))
            self.write_json(b.rel + "/index.json", {"schema": "ai-textbook-library/resource/1", "how_to_use": self.how_to_use([b]), **record})
            self.write_json(b.rel + "/topics.json", {"schema": "ai-textbook-library/topics/1", "id": b.id, "title": b.identity["title"], "parts": [
                {"id": p["id"], "title": self.part_label(p), "url": self.part_url(b, p), "items": [{"kind": k, "title": x, "page": g, "url": f"{self.part_url(b, p)}#p{g}", **({"level": levels[(x, g)]} if k == "topic" else {})} for levels in [{(t["title"], t["page"]): t.get("level") or 1 for t in p["topics"] if t["kind"] == "topic"}] for k, x, g in self.topic_rows(b, p)]} for p in b.parts if p["kind"] != "front"]})
        shown = self.examples(self.books)
        L = [f"# {self.lib['name']}", "", f"> {self.lib['description']}", "", self.lib["permission_statement"], "",
             "Each chapter has a web page, a text file and a Markdown file with the same words. Read one of them. Use the PDF only to look at pictures, because text taken out of a PDF may lack the ISBN and the printed page numbers.",
             "Printed page numbers have a short and a long form: " + "; ".join(f"{m[0]} or {m[1]}" for m in shown) + ". The printed page is the number straight after “Page” or “Ukurasa”." if shown else "",
             "Parts marked “Added by the library, not TIE text” or “Imeongezwa na maktaba, si maandishi ya TET” were not written by the publisher.",
             "Cite the textbook, ISBN, chapter and printed page. A ready citation is at the end of every chapter page.", "",
             f"- [Complete index, JSON: every subject, medium, standard, book and chapter]({self.url('index.json')})", f"- [Catalogue, JSON]({self.url('catalog.json')})", ""]
        if self.books:
            L += [f"To use few tokens: open [the short list of all books]({self.url('select/all/all-standards/index.json')}) or the list for one standard, then the map of one book (“map” in the list), then only the chapter or part that you need. The complete index and the catalogue below are very long.",
             "Lists by standard: " + ", ".join(f"[{self.level(lv, 'en')}]({self.url(f'select/all/{lv}/index.json')})" for lv in sorted({b.identity['level'] for b in self.books})) + ".",
             "Some AI tools cannot open web pages. For those, the teacher copies the text itself at " + self.url("choose/") + ".", ""]
        if self.more:
            L += ["This website is one shelf of the library. The other shelves:"] + [f"- [{s['name']}]({s['url']}): {s['holds']}. [Complete index, JSON]({s['url']}index.json)" for s in self.more] + [""]
        brief = len(self.books) > 20                    # keep this file short in a large library: one line for each book
        for b in self.books:
            if brief:
                L.append(f"- [{b.identity['title']}]({self.url(b.rel + '/')}): ISBN {self.isbn(b)}. [Index with every chapter]({self.url(b.rel + '/index.json')})")
                continue
            L += [f"## {b.identity['title']}", "", f"ISBN {self.isbn(b)}. {b.rights['notice']}. Language: {b.identity['language']}. Status: {b.status}. Version {b.version}.", "", f"- [Book page]({self.url(b.rel + '/')})", f"- [Index of this book, JSON]({self.url(b.rel + '/index.json')})"]
            for p in b.parts:
                q = self.links(b, p)
                hub = f", [Markdown on GitHub]({q['markdown_on_github']})" if "markdown_on_github" in q else ""
                L.append(f"- [{self.part_label(p)}]({q['web_page']}): pages {span(p)}. [Text]({q['text']}), [Markdown]({q['markdown']}){hub}, [PDF]({q['pdf']})")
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
        self.split = {}
        shutil.copytree(self.root / "site", self.out / "assets")
        for b in self.books:
            self.book_files(b)
            for n in range(len(b.parts)):
                self.chapter_page(b, n)
            self.book_page(b)
        self.level_pages()
        self.moved_pages()
        self.choose_pages()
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
    s = s.lower().replace("’", "").replace("‘", "")
    return re.sub("[\u0300-\u036f\u0640\u064b-\u0652]", "", unicodedata.normalize("NFD", s))


def search_words(s):
    """The words of a page for the search: Latin and Arabic words, and single Chinese characters. site/app.js cuts the question the same way."""
    return set(re.findall("[a-z]{3,}|[\u0600-\u06ff]{2,}|[\u4e00-\u9fff]", s))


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
    fixed = lib.get("base_url") or o.base_url
    if not fixed and not o.repo:
        sys.exit("Give the address with --base-url, for example --base-url http://localhost:8000/")
    base = site_address(fixed, o.repo)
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
    elif total > 800 * 1048576:
        print("Warning: the site is over 800 MB. GitHub Pages accepts 1 GB. Start the next shelf now: see “When the website is almost full” in docs/ONBOARDING-PROTOCOL.md.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
