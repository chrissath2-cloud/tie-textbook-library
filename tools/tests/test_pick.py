"""Copy text for AI, chapter parts, book maps, picture addresses and descriptions: checked against the real books and a new one."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import test_growth            # also puts tools/ on the path
import aiaccess
import library
from test_growth import SITE, add_book

NODE = shutil.which("node")
REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "site" / "pick.js"


def node(code, given):
    r = subprocess.run([NODE, "-e", "const a=require(process.argv[1]);const d=JSON.parse(require('fs').readFileSync(0,'utf8'));" + code, str(SCRIPT)],
                       input=json.dumps(given), capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def real_chapters():
    """Every chapter of every book in this repository, as its text file holds it."""
    for b in library.discover(REPO):
        for p in b.parts:
            if p["kind"] != "front":
                body = library.split_front_matter((b.folder / p["files"]["markdown"]["name"]).read_text(encoding="utf-8"))[1]
                yield b, p, aiaccess.text_body(body.strip(), SITE + b.rel + "/", {}, aiaccess.lang(b))


class RealBooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = list(real_chapters())

    @unittest.skipUnless(NODE, "node is not here")
    def test_every_page_of_every_book_is_copied_exactly(self):
        got = node("console.log(JSON.stringify(d.map(t=>a.pages(t))))", [t for _, _, t in self.all])
        for (b, p, text), pages in zip(self.all, got):
            marks = list(aiaccess.PAGE.finditer(text))
            self.assertEqual([x["n"] for x in pages], [m[1] for m in marks], p["id"])
            self.assertEqual([x["n"] for x in pages], [x["printed"] for x in p["pages"]], p["id"])
            end = re.search(r"^## (Library notes|Maelezo ya maktaba)[^\n]*$", text, re.M)
            body = text[:end.start()] if end else text
            want = [s.strip() for s in aiaccess.PAGE.split(body)[2::2]]
            self.assertEqual([x["text"] for x in pages], want, p["id"])
        self.assertGreaterEqual(len({b.id for b, _, _ in self.all}), 33)
        self.assertEqual({b.identity["language"] for b, _, _ in self.all}, {"en", "sw"})

    @unittest.skipUnless(NODE, "node is not here")
    def test_a_topic_brings_every_subtopic(self):
        jobs = []
        for _, p, _ in self.all:
            topics = [{"title": t["title"], "page": t["page"], "level": t.get("level") or 1} for t in p["topics"] if t["kind"] == "topic"]
            if topics:
                jobs.append([topics, [x["printed"] for x in p["pages"]]])
        got = node("console.log(JSON.stringify(d.map(j=>j[0].map((t,k)=>a.topicPages(j[0],k,j[1])))))", jobs)
        parents = 0
        for (topics, pages), chosen in zip(jobs, got):
            for k, t in enumerate(topics):
                below = k + 1
                while below < len(topics) and topics[below]["level"] > t["level"]:
                    below += 1
                parents += below > k + 1
                for u in topics[k:below]:
                    self.assertIn(str(u["page"]), chosen[k], (t["title"], u["title"]))
        self.assertGreater(parents, 0)

    @unittest.skipUnless(NODE, "node is not here")
    def test_nothing_is_left_out_without_a_warning(self):
        r = node(r"""
const b={title:'T',level_name:'S5',language:'en',chapters:[{label:'C',list:[{n:'4',text:'w'}],wanted:null}],missing:a.notFound(['4','90','91','95'],[['4','5']]),lost:['Lost topic']};
console.log(JSON.stringify({m:b.missing,w:a.warnings([b,{title:'E',chapters:[],missing:[],lost:[]}]),c:a.compose([b],'exam','','')}))""", None)
        self.assertEqual(r["m"], ["90", "91", "95"])
        self.assertIn("page(s) 90–91, 95 are not in its chapters and are NOT included", r["w"][0])
        self.assertIn("Lost topic", r["w"][1])
        self.assertIn("E: nothing is included", r["w"][2])
        self.assertIn("These pages were asked for but are not here", r["c"])

    def test_parts_join_up_to_their_chapter(self):
        split = 0
        for b, p, text in self.all:
            pieces = aiaccess.cut(text, aiaccess.lang(b))
            if pieces:
                split += 1
                self.assertEqual("".join(x[2] for x in pieces), text[aiaccess.PAGE.search(text).start():], p["id"])
                self.assertEqual([m[1] for x in pieces for m in aiaccess.PAGE.finditer(x[2])], [x["printed"] for x in p["pages"]], p["id"])
        self.assertGreater(split, 0)

    def test_no_picture_address_is_relative(self):
        for _, p, text in self.all:
            self.assertNotIn("](figures/", text, p["id"])

    @unittest.skipUnless(NODE, "node is not here")
    def test_pages_ranges_topics_and_prompts(self):
        r = node(r"""
const list=[{n:'4',text:'**x**\nThe water goes'},{n:'5',text:'down to the sea. Then more.'},{n:'6',text:'## Next\nEnd.'}];
const book=(language)=>({title:'T',isbn:'1',language,chapters:[{label:'C',list,wanted:['4']},{label:'D',list,wanted:['6']}]});
console.log(JSON.stringify({ranges:['12-15, 20','3','x','9-2','1 - 2; 2'].map(a.range),
 topic:a.topicPages([{page:'4'},{page:'4',level:2},{page:'5'}],0,['4','5','6']), last:a.topicPages([{page:'4'},{page:'5'}],1,['4','5','6']),
 cut:a.excerpt(list,['4'],false), both:a.excerpt(list,['4','5'],false),
 sizes:a.TASKS.map(t=>[t[0],['en','sw'].map(l=>(a.CORE[l]+a.instruction(t[0],'','',l==='sw')).length)]),
 quiz:a.compose([book('en')],'quiz','10 questions','Google Form',), sw:a.compose([book('sw')],'exam','',''), two:a.compose([book('en'),book('sw')],'exam','','')}))""", None)
        self.assertEqual(r["ranges"], [["12", "13", "14", "15", "20"], ["3"], None, None, ["1", "2"]])
        self.assertEqual((r["topic"], r["last"]), (["4", "5"], ["5", "6"]))
        self.assertIn("[p. 5, end of the sentence]\ndown to the sea.", r["cut"])
        self.assertNotIn("Then more", r["cut"])
        self.assertNotIn("end of the sentence", r["both"])
        for task, sizes in r["sizes"]:
            self.assertLess(max(sizes), 750, task)          # about 180 tokens, before the teacher's own words
        self.assertIn("Output format: Google Form", r["quiz"])
        self.assertNotRegex(r["quiz"], r"(?i)offline|HTML")
        self.assertIn("Kazi:", r["sw"])
        for x in ("=== Book A: T", "=== Book B: T", "Task:"):
            self.assertIn(x, r["two"])


class NewBook(test_growth.base.Base):
    """A book added later gets everything from the normal build."""
    site = test_growth.Growth.site

    def test_map_list_picture_address_and_reviewed_descriptions_only(self):
        new = "science-std-06-em-pb-2025"
        add_book(self.root, new, 20)
        rel = "science/em/std-06/pb-2025"
        figure = "science-std-05-em-pb-2025-ch-01-fig-01.jpg"
        old = "science/em/std-05/pb-2025"
        (self.root / "descriptions").mkdir(exist_ok=True)
        (self.root / "descriptions" / "science-std-05-em-pb-2025.json").write_text(json.dumps({"figures": {
            figure: {"text": "A reviewed description.", "status": "reviewed", "reviewed_by": "A teacher"},
            "other.jpg": {"text": "A draft.", "status": "draft"}}}), encoding="utf-8")
        out = self.site()
        listed = {r["id"]: r for r in json.loads((out / "select/all/all-standards/index.json").read_text(encoding="utf-8"))["resources"]}
        self.assertEqual(listed[new]["map"], SITE + rel + "/map.txt")
        the_map = (out / rel / "map.txt").read_text(encoding="utf-8")
        self.assertIn(SITE + rel + f"/{new}-ch-01.txt", the_map)
        texts = "".join(f.read_text(encoding="utf-8") for f in (out / old).glob("*-ch-*.txt"))
        self.assertIn(SITE + old + "/figures/" + figure, texts)
        self.assertIn("Added by the library. Picture: A reviewed description.", texts)
        self.assertNotIn("A draft.", texts)
        self.assertIn('id="pick"', (out / "choose/index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
