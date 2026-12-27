"""XC-530: the head of README.md and its pictures are what tools/readme_page.py makes of the page and of two recorded runs."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import readme_page as P  # noqa: E402

CLI = os.path.join(ROOT, "ts", "dist", "src", "cli.js")


class ReadmePage(unittest.TestCase):
    def tree(self, **change: Any) -> str:
        """A copy of what the program reads; `change` maps a file to what is done to its text."""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for rel in ("README.md", *P.RUNS.values(), *(f"{P.PICTURES}/{n}" for n in P.pictures(ROOT)[0])):
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            with open(os.path.join(d, rel), "w", encoding="utf-8") as f:
                f.write(change.get(rel.split("/")[-1].split(".")[0].replace("-", "_"), lambda t: t)(P.read(ROOT, rel)))
        return d

    def test_the_page_and_its_pictures_are_what_the_program_makes(self) -> None:
        self.assertEqual(P.main(["--check"]), 0)

    def test_a_changed_page_picture_or_record_is_seen_and_made_again(self) -> None:
        for change in ({"README": lambda t: t.replace("before a buyer does", "before anybody does")},
                       {"402": lambda t: t.replace("3/11", "4/11")},
                       {"demo_with_the_bug": lambda t: t.replace("  FAIL  R9 ", "  pass  R9 ")}):
            d = self.tree(**change)
            self.assertEqual(P.main(["--check", "--root", d]), 1, change)
            self.assertEqual(P.main(["--write", "--root", d]), 0)
            self.assertEqual(P.main(["--check", "--root", d]), 0)
        self.assertIn("4 of 11", P.read(d, f"{P.PICTURES}/receipt.svg"), "the number comes from the record")

    def test_it_goes_on_a_page_that_never_had_it_and_leaves_the_rest_word_for_word(self) -> None:
        now = P.read(ROOT, "README.md")
        body = re.sub(r'(?m)^(## (?:What it checks|For agents)\n)(?:<p[ >].*\n)+', r"\1", now[now.index(P.BODY):])
        self.assertNotRegex(body, r"readme/\w+\.svg|never need CI")
        badges = next(ln for ln in now.split("\n") if ln.startswith("[![")).replace(" [![", "\n[![")
        links = next(ln for ln in now.split("\n") if ln.startswith("**[Conformance matrix]"))
        old = f"# x402 Conformance\n\n**An older line.**\n\n{badges}\n\n{links}\n\n{body}"
        _, alt, version = P.pictures(ROOT)
        self.assertEqual(P.page(old, alt, version), now)
        self.assertEqual(P.page(now, alt, version), now)
        self.assertEqual(badges.count("[!["), 12)

    def test_the_pictures_are_plain_and_say_in_words_what_they_show(self) -> None:
        files, alt, _ = P.pictures(ROOT)
        readme = P.read(ROOT, "README.md")
        for name, svg in files.items():
            tree = ET.fromstring(svg)
            used = {e.tag.split("}")[1] for e in tree.iter()}
            self.assertEqual(used & {"script", "image", "foreignObject", "use", "a"}, set(), name)
            bare = svg.replace("http://www.w3.org/2000/svg", "")
            self.assertNotRegex(bare, r"https?:|url\((?!#)|@import|\son\w+=", name)
            # a picture that the latest release does not have answers below main/ alone: the site in front is that release's
            self.assertIn(f"{P.SITE}{'main/' if name == 'apart.svg' else ''}readme/{name}", readme)
        asked = re.findall(rf"{re.escape(P.SITE)}(?:main/)?(readme/[\w./-]+)", readme)
        self.assertEqual(sorted(set(asked)), sorted(f"readme/{n}" for n in files))
        for rel in asked:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "docs", "site", rel)), f"{rel} is asked for and not on the site")
        for words in alt.values():
            self.assertIn(f'alt="{words}"', readme)
        for name in ("402.svg", "receipt.svg", "flow.svg", "apart.svg"):
            self.assertIn("@media (prefers-reduced-motion:reduce){*{animation:none!important}}", files[name])

    def missing_in_front(self, readme: str) -> list[str]:
        """The site's pictures that a page asks for in front and that the latest release's site does not have (pages.yml)."""
        with open(os.path.join(ROOT, "matrix", "queue", "suite.json"), encoding="utf-8") as f:
            tag = json.load(f)["tag"]
        has = subprocess.run(["git", "ls-tree", "-r", "--name-only", tag, "docs/site/"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.split()
        self.assertIn("docs/site/readme/402.svg", has)
        return sorted({p for p in re.findall(rf"{re.escape(P.SITE)}(?!main/)([\w./-]+\.(?:svg|png))", readme)
                       if not p.startswith("badge/") and f"docs/site/{p}" not in has})

    def test_a_picture_that_the_latest_release_does_not_have_is_asked_for_below_main(self) -> None:
        readme = P.read(ROOT, "README.md")
        self.assertEqual(self.missing_in_front(readme), [])
        # as readme/apart.svg stood on 27 December 2026, with a hole in the page; the name is one that no release has
        planted = f'{readme}<img src="{P.SITE}readme/none-has-it.svg">'
        self.assertEqual(self.missing_in_front(planted), ["readme/none-has-it.svg"])

    def test_the_two_pictures_say_different_faults_in_turn_each_with_a_check_of_ours(self) -> None:
        with open(os.path.join(ROOT, "agent", "catalog.json"), encoding="utf-8") as f:
            ours = {c["id"] for c in json.load(f)["checks"]}
        files, alt, _ = P.pictures(ROOT)
        checks = [c for said in P.SAYS.values() for c, _, _ in said]
        self.assertEqual(len(checks), len(set(checks)), "no fault stands in both")
        self.assertEqual(set(checks) - ours, set())
        for picture, said in P.SAYS.items():
            shown = " ".join(re.findall(r">([^<>]+)</text>", files[f"{picture}.svg"]))
            for check, one, two in said:
                self.assertIn(one, shown)
                self.assertIn(two, shown)
                self.assertIn(f">check {check}</text>", files[f"{picture}.svg"])
                self.assertIn(f"{one} {two}", alt[picture])

    def test_the_flow_shows_the_steps_and_says_that_other_work_is_by_arrangement(self) -> None:
        shown = re.findall(r">([^<>]+)</text>", P.pictures(ROOT)[0]["flow.svg"])
        for step in ("say one line", "look", "test", "pull request", "merge", "run", "report"):
            self.assertIn(step, shown)
        part = P.read(ROOT, "README.md").split("## For agents\n")[1].split("\n\n")[0]
        self.assertIn("readme/flow.svg", part)
        self.assertIn("Custom runs and advisory", part)
        self.assertRegex(re.sub(r"<[^>]+>", "", part), r"Custom runs and advisory by arrangement\.$")

    def test_the_part_for_agents_says_first_that_a_run_needs_no_ci(self) -> None:
        part = P.read(ROOT, "README.md").split("## For agents\n")[1].split("\n\n")[0]
        said = re.sub(r"<[^>]+>", "", part)
        self.assertTrue(said.startswith("You never need CI to run the checks. "), said[:80])
        self.assertLess(part.index("readme/flow.svg"), part.index("readme/apart.svg"))
        shown = re.findall(r">([^<>]+)</text>", P.pictures(ROOT)[0]["apart.svg"])
        for words in ("you: one line", "agent: look", "agent: test", "report \u2713", "agent: pull request", "you: merge",
                      "your CI re-runs on each release", "optional: listed on the matrix"):
            self.assertIn(words, shown)
        boxes = [(float(x), float(w)) for x, w in re.findall(r'<rect x="([\d.]+)" y="\d+" width="([\d.]+)" height="42"',
                                                             P.pictures(ROOT)[0]["apart.svg"])]
        self.assertEqual(len(boxes), 8)
        self.assertLessEqual(max(x + w for x, w in boxes), 954, "a step stands out of its lane")

    def test_the_words_of_the_page_before_these_are_replaced_and_not_kept_beside_them(self) -> None:
        now, (_, alt, version) = P.read(ROOT, "README.md"), P.pictures(ROOT)
        flow = (f'<p align="center"><img src="{P.SITE}readme/flow.svg" width="100%" alt="{alt["flow"]}"><br>'
                "<sub>as 2.2.0 had it</sub></p>\n")
        old = re.sub(r"(?m)^(## For agents\n)(?:<p[ >].*\n)+", lambda m: m[1] + flow, now)
        self.assertNotEqual(old, now)
        self.assertEqual(P.page(old, alt, version), now)

    def test_a_record_that_lacks_a_check_its_version_or_its_exit_code_is_refused(self) -> None:
        good = P.read(ROOT, P.RUNS["bug"])
        for bad in (re.sub(r"  FAIL  R5 .*\n", "", good), good.replace("x402conf-svm", "something"),
                    good.replace("exit code", "code")):
            with self.assertRaises(ValueError):
                P.Run(bad)

    @unittest.skipUnless(os.path.isfile(CLI), "build ts/ first")
    def test_the_demo_of_this_tree_says_what_the_records_say(self) -> None:
        for kind, args in (("bug", ["--fault", "serve_on_any_settle"]), ("sound", [])):
            r = subprocess.run(["node", CLI, "demo", *args], capture_output=True, text=True, timeout=120)
            new, kept = P.Run(r.stdout + f"exit code {r.returncode}\n"), P.Run(P.read(ROOT, P.RUNS[kind]))
            self.assertEqual((new.rows, new.code, new.fault), (kept.rows, kept.code, kept.fault), kind)


if __name__ == "__main__":
    unittest.main()
