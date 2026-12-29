"""Choosing a part of the library for AI tools: the filter, the common subjects, the three copied texts, the old addresses."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import test_growth
from test_growth import SITE, add_book

NODE = shutil.which("node")
SCRIPT = Path(__file__).resolve().parents[2] / "site" / "choose.js"


class Choose(test_growth.base.Base):
    site, errors = test_growth.Growth.site, test_growth.Growth.errors

    def setUp(self):
        super().setUp()
        for n, bid in enumerate(("science-std-05-em-pb-2025", "science-std-05-km-pb-2025", "science-std-06-em-pb-2025",
                                 "kiswahili-std-05-both-pb-2025", "english-std-06-both-pb-2025"), 20):
            add_book(self.root, bid, n)
        self.out = self.site()
        page = (self.out / "choose/index.html").read_text(encoding="utf-8")
        self.data = json.loads(page.split('id="choose-data">')[1].split("</script>")[0])

    def ids(self, path):
        return {r["id"] for r in json.loads((self.out / path / "index.json").read_text(encoding="utf-8"))["resources"]}

    def made(self, path):
        return {x for x in self.ids(path) if x.endswith(("-2025",))}

    def test_medium_views_and_common_subjects(self):
        common = {"kiswahili-std-05-both-pb-2025", "english-std-06-both-pb-2025"}
        english = self.made("select/english/all-standards")
        self.assertTrue(common | {"science-std-05-em-pb-2025", "science-std-06-em-pb-2025"} <= english)
        self.assertNotIn("science-std-05-km-pb-2025", english)
        self.assertEqual(self.made("select/english-without-common/all-standards"), english - common)
        self.assertEqual(self.made("select/kiswahili-without-common/std-05"), {"science-std-05-km-pb-2025"})
        self.assertIn("kiswahili-std-05-both-pb-2025", self.made("select/kiswahili/std-05/kiswahili"))
        self.assertFalse((self.out / "select/all-without-common/all-standards/kiswahili").exists())

    def test_old_addresses_and_whole_library_stay(self):
        everything = {r["id"] for r in json.loads((self.out / "index.json").read_text(encoding="utf-8"))["resources"]}
        self.assertEqual(self.ids("select/all/all-standards"), everything)
        for p in ("", "science/", "science/em/", "science/em/std-05/", "science/em/std-05/pb-2025/", "kiswahili/both/std-05/", "ai/", "search/"):
            self.assertTrue((self.out / p / "index.html").is_file(), p)
        for p in ("catalog.json", "llms.txt", "index.json", "science/em/std-05/index.json"):
            self.assertTrue((self.out / p).is_file(), p)

    @unittest.skipUnless(NODE, "needs Node.js to run the page script")
    def test_copied_link_prompt_and_json_hold_exactly_the_selection(self):
        run = ("const a=require(process.argv[1]);const [d,cs]=JSON.parse(require('fs').readFileSync(0,'utf8'));"
               "console.log(JSON.stringify(cs.map(c=>({link:a.link(d,c),prompt:a.prompt(d,c),json:a.manifest(d,c)}))))")
        every_level, every_subject = [x["id"] for x in self.data["levels"]], [x["id"] for x in self.data["subjects"]]
        choices = [dict(medium=m, common=c, levels=lv, subjects=s)
                   for m in ("all", "english", "kiswahili") for c in (True, False)
                   for lv in [every_level, ["std-05"], ["std-05", "std-06"]]
                   for s in [every_subject, ["science"], ["science", "kiswahili"]]]
        got = subprocess.run([NODE, "-e", run, str(SCRIPT)], input=json.dumps([self.data, choices]), capture_output=True, text=True, check=True, encoding="utf-8")
        for c, r in zip(choices, json.loads(got.stdout)):
            want = {b["id"] for b in self.data["books"]
                    if b["level"] in c["levels"] and b["subject"] in c["subjects"]
                    and (c["common"] if b["subject"] in self.data["common"] else c["medium"] == "all" or b["medium"] == self.data["views"][c["medium"]])}
            links = r["link"].split("\n") if r["link"] else []
            linked = set()
            for u in links:
                self.assertTrue(u.startswith(SITE + "select/"), u)
                self.assertIn(u + "\n", r["prompt"])
                linked |= self.ids(u[len(SITE):])
            self.assertEqual(linked, want, c)                                       # the links open exactly the selection
            manifest = json.loads(r["json"])
            self.assertEqual({b["id"] for b in manifest["resources"]}, want, c)
            self.assertEqual(manifest["pages"], links)
            for b in self.data["books"]:
                self.assertEqual(b["map"] in r["prompt"], b["id"] in want and len(want) <= 8, (c, b["id"]))
            if c["levels"] == every_level and c["subjects"] == every_subject and want:
                self.assertEqual(len(links), 1)


if __name__ == "__main__":
    unittest.main()
