"""AI access files built from the books: full picture addresses, reviewed picture descriptions, chapter parts and one small map for each book.
Everything here is generated on every build, so a new book gets it without any extra step. Textbook source files are never changed."""
import json
import re
from pathlib import Path

PAGE = re.compile(r"^\*\*\[(?:Page|Ukurasa) ([^\s|\]]+)[^\]]*\]\*\*$", re.M)
IMAGE = re.compile(r"(!\[[^\]]*\]\()figures/([^)\s]+)(\))")
# characters, not tokens, so that no tokenizer is needed: about 3.76 characters make a token in English and 3.0 in Kiswahili
SPLIT_OVER = {"en": 22500, "sw": 18000}
PART_SIZE = {"en": 9500, "sw": 7600}
WORDS = {"en": {"added": "Added by the library", "picture": "Picture", "part": "Part", "pages": "printed pages", "topics": "Topics (page)", "cite": "Cite facts as (book, p. N) using the printed page. Parts marked “Added by the library” are not TIE text."},
         "sw": {"added": "Imeongezwa na maktaba", "picture": "Picha", "part": "Sehemu", "pages": "kurasa zilizochapishwa", "topics": "Mada (ukurasa)", "cite": "Rejelea kwa (kitabu, uk. N) ukitumia ukurasa uliochapishwa. Sehemu zenye alama “Imeongezwa na maktaba” si maandishi ya TET."}}


def lang(b):
    return "sw" if b.identity["language"] == "sw" else "en"


def descriptions(root, book_id):
    """Picture descriptions that a person has reviewed. Drafts and unsigned entries are never published."""
    f = Path(root) / "descriptions" / f"{book_id}.json"
    if not f.is_file():
        return {}
    d = json.loads(f.read_text(encoding="utf-8"))
    return {k: " ".join(v["text"].split()) for k, v in d.get("figures", {}).items()
            if v.get("status") == "reviewed" and v.get("reviewed_by") and v.get("text", "").strip()}


def text_body(body, book_url, described, language):
    """The chapter text as published: every picture with its full address, and its reviewed description under it."""
    out = []
    for line in body.split("\n"):
        found = IMAGE.findall(line)
        out.append(IMAGE.sub(lambda m: f"{m[1]}{book_url}figures/{m[2]}{m[3]}", line))
        for _, name, _ in found:
            if name in described:
                out += ["", f"> {WORDS[language]['added']}. {WORDS[language]['picture']}: {described[name]}"]
    return "\n".join(out)


def cut(body, language):
    """A long chapter cut at page marks -> [(first page, last page, text)]; [] when the chapter is short enough.
    Joined together the texts are exactly the chapter from its first page mark to its end."""
    marks = list(PAGE.finditer(body))
    if len(body) <= SPLIT_OVER[language] or len(marks) < 2:
        return []
    starts = [m.start() for m in marks] + [len(body)]
    pages = [(marks[i][1], body[starts[i]:starts[i + 1]]) for i in range(len(marks))]
    groups, group, size = [], [], 0
    for n, text in pages:
        # start a new part when this one is full, or nearly full and this page opens with a heading
        opens = re.match(r"[^\n]*\n\s*##+ ", text)
        if group and (size + len(text) > PART_SIZE[language] * 1.25 or size >= PART_SIZE[language] or (opens and size >= PART_SIZE[language] * 0.75)):
            groups.append(group)
            group, size = [], 0
        group.append((n, text))
        size += len(text)
    groups.append(group)
    if len(groups) < 2:
        return []
    out = [(g[0][0], g[-1][0], "".join(t for _, t in g)) for g in groups]
    if "".join(t for _, _, t in out) != body[marks[0].start():]:
        raise ValueError("the parts of a chapter do not join up to the chapter")
    return out


def part_files(site, b, p, body):
    """Write the parts of one long chapter. -> [{first, last, url}]"""
    l, w, out = lang(b), WORDS[lang(b)], []
    pieces = cut(body, l)
    for k, (first, last, text) in enumerate(pieces, 1):
        rel = f"{b.rel}/{p['id']}-part-{k}.txt"
        head = f"{b.identity['title']} (ISBN {site.isbn(b, l)})\n{site.part_label(p)}. {w['part']} {k}/{len(pieces)}, {w['pages']} {first}–{last}.\n{w['cite']}\n\n"
        site.write(rel, head + text)
        out.append({"first": first, "last": last, "url": site.url(rel)})
    return out


def brief(title, limit=35):
    """A long topic name is shortened in the map only; topics.json keeps it whole."""
    return title if len(title) <= limit else title[:limit].rsplit(" ", 1)[0] + "…"


MAP_LIMIT = 11000         # characters, about 4,000 tokens


def book_map(site, b):
    """The map with every topic; in a very large book the subtopics are left to topics.json so that it stays small."""
    full = map_text(site, b, 9)
    return full if len(full) <= MAP_LIMIT else map_text(site, b, 1)


def map_text(site, b, deepest):
    """One small text file that says where everything in a book is, with every address written in full."""
    l, w = lang(b), WORDS[lang(b)]
    lines = [f"{b.identity['title']} (ISBN {site.isbn(b, l)})", w["cite"]]
    for p in b.parts:
        if p["kind"] == "front":
            continue
        first, last = p["printed_pages"]
        lines += ["", f"## {site.part_label(p)} ({w['pages']} {first}–{last})"]
        pieces = site.split.get(p["id"])
        if pieces:
            lines += [f"{w['part']} {k}, {x['first']}–{x['last']}: {x['url']}" for k, x in enumerate(pieces, 1)]
        else:
            lines.append(site.links(b, p)["text"])
        deep = {(t["title"], t["page"]) for t in p["topics"] if (t.get("level") or 1) > deepest}
        topics = "; ".join(f"{brief(title)} ({page})" for kind, title, page in site.topic_rows(b, p)
                           if kind == "topic" and (title, page) not in deep and title.strip().lower() not in ("introduction", "utangulizi"))
        if topics:
            lines.append(f"{w['topics']}: {topics}")
    return "\n".join(lines) + "\n"
