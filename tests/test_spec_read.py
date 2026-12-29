"""What the specification added is read line by line, and the advice with it (XC-592)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from x402conf.fix_texts import FIX_TEXTS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Unread(unittest.TestCase):
    """Two small snapshots, one file each, and a line planted between them. The command itself is started."""
    OLD, NEW = "a" * 40, "b" * 40
    KEPT = "A server MUST answer 402."

    def said(self, old: list[str], new: list[str], reads: list[dict[str, object]] | None = None) -> tuple[int, str]:
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        for commit, lines in ((self.OLD, old), (self.NEW, new)):
            os.makedirs(os.path.join(root, "docs", "spec-snapshots", commit, "specs"))
            with open(os.path.join(root, "docs", "spec-snapshots", commit, "specs", "x.md"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        os.makedirs(os.path.join(root, "docs", "spec-reads"))
        with open(os.path.join(root, "docs", "spec-reads", f"{self.OLD}-{self.NEW}.json"), "w", encoding="utf-8") as f:
            json.dump({"from": self.OLD, "to": self.NEW, "lines": reads or []}, f)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "spec_read.py"), "--check", "--root", root],
                           capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.stderr, "")
        return r.returncode, r.stdout

    def test_a_new_binding_line_that_nobody_read_is_named(self) -> None:
        planted = "A client MUST NOT pay twice."
        code, out = self.said([self.KEPT], [self.KEPT, planted])
        self.assertEqual(code, 1)
        self.assertIn(f"nobody read the new line 2 of specs/x.md: {planted}", out)
        read = {"file": "specs/x.md", "kind": "new", "line": 2, "text": planted}
        whole = {**read, "word": "not ours", "reader": "somebody", "reason": "planted"}
        self.assertEqual(self.said([self.KEPT], [self.KEPT, planted], [whole])[0], 0)
        for lacks in ({"word": "fine"}, {"reader": ""}, {"reason": " "}, {"text": "A client MUST pay twice."}):
            self.assertEqual(self.said([self.KEPT], [self.KEPT, planted], [{**whole, **lacks}])[0], 1, lacks)

    def test_a_changed_binding_line_that_nobody_read_is_named(self) -> None:
        now = "A server SHOULD answer 402."
        code, out = self.said([self.KEPT], [now])
        self.assertEqual(code, 1)
        self.assertIn(f"nobody read the changed line 1 of specs/x.md: {now}", out)
        self.assertNotIn("the gone line", out)

    def test_a_removed_binding_line_that_nobody_read_is_named(self) -> None:
        code, out = self.said([self.KEPT, "Funds SHALL stay put."], [self.KEPT])
        self.assertEqual(code, 1)
        self.assertIn("nobody read the gone line 2 of specs/x.md: Funds SHALL stay put.", out)

    def test_a_line_that_only_moved_or_got_other_markdown_needs_nobody(self) -> None:
        self.assertEqual(self.said([self.KEPT, "x"], ["x", "", "A server **MUST** answer `402`."]),
                         (0, "every binding line between the snapshots was read\n"))

    def test_an_entry_for_a_line_that_is_not_there_is_named(self) -> None:
        ghost = {"file": "specs/x.md", "kind": "new", "line": 9, "text": "MUST", "word": "not ours", "reader": "a",
                 "reason": "b"}
        code, out = self.said([self.KEPT], [self.KEPT], [ghost])
        self.assertEqual((code, "no such line between the two: new line 9" in out), (1, True))


class Release(unittest.TestCase):
    """This repository's own snapshots, read files and quotes, in a scratch folder with a planted release 2.3.0 (XC-593)."""
    DAY = "2026-12-29"

    def setUp(self) -> None:
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        for part in ("docs/spec-snapshots", "docs/spec-reads"):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(self.root, part))
        shutil.copy(os.path.join(ROOT, "docs", "check-ids.json"), os.path.join(self.root, "docs"))
        with open(os.path.join(ROOT, "docs", "check-ids.json"), encoding="utf-8") as f:
            self.commit = next(c["anchor"]["upstream_commit"] for c in json.load(f)["checks"] if c.get("anchor"))
        self.write("CHANGELOG.md", f"## Unreleased\n\n## 2.3.0 ({self.DAY})\n\n- x\n\n## 2.2.1 (2026-12-28)\n")
        self.write("answer.json", json.dumps({"sha": self.commit, "commit": {"committer": {"date": "2026-12-28T10:00:00Z"}},
                                              "html_url": f"https://github.com/x402-foundation/x402/commit/{self.commit}"}))
        self.page(f"Read against [{self.commit[:12]}](../evidence/spec-read/2.3.0.json).")
        self.assertEqual(self.run_tool("--record", "2.3.0", "--answer", os.path.join(self.root, "answer.json"),
                                       "--seen", "2026-12-28T10:05:00Z")[0], 0)

    def write(self, path: str, text: str) -> None:
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def page(self, says: str) -> None:
        self.write("docs/RELEASES.md", f"# Releases\n\n## 2.3.0\n\n{says}\n\n## 2.2.1\n\nBefore.\n")

    def run_tool(self, *args: str) -> tuple[int, str]:
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "spec_read.py"), *args, "--root", self.root],
                           capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(r.stderr, "")
        return r.returncode, r.stdout

    def asked(self) -> tuple[int, str]:
        return self.run_tool("--releases", "--from", "2.3.0", "--max-age", "14")

    def changed(self, **members: object) -> None:
        path = os.path.join(self.root, "evidence", "spec-read", "2.3.0.json")
        with open(path, encoding="utf-8") as f:
            self.write("evidence/spec-read/2.3.0.json", json.dumps({**json.load(f), **members}))

    def test_a_sound_record_passes_and_a_tree_without_such_a_release_says_so(self) -> None:
        says = "each of the 1 releases from 2.3.0 on says against which specification it was read\n"
        self.assertEqual(self.asked(), (0, says))
        with open(os.path.join(self.root, "evidence", "spec-read", "2.3.0.json"), encoding="utf-8") as f:
            made = json.load(f)
        self.assertEqual((made["upstream_commit"], len(made["read_in"])), (self.commit, 1))
        self.assertGreater(sum(made["lines"].values()), 100)
        self.assertIn("F2", made["checks_moved"])   # its quote has other words since the snapshot of October
        self.changed(seen_as_main="2026-12-15T00:00:00Z")   # 14 days: the last that is allowed
        self.assertEqual(self.asked()[0], 0)
        self.write("CHANGELOG.md", "## Unreleased\n\n## 2.2.1 (2026-12-28)\n")
        code, out = self.asked()
        self.assertEqual((code, "there is no record to look at, and none was" in out), (0, True))

    def test_a_record_of_15_days_is_refused(self) -> None:
        self.changed(seen_as_main="2026-12-14T23:59:00Z")
        code, out = self.asked()
        self.assertEqual((code, "15 days before the release, and 14 is the most" in out), (1, True), out)
        self.changed(seen_as_main="2026-12-30T00:00:00Z")   # a look after the release is none before it
        self.assertEqual(self.asked()[0], 1)

    def test_a_record_with_an_unread_line_is_refused(self) -> None:
        folder = os.path.join(self.root, "docs", "spec-reads")
        name = os.listdir(folder)[0]
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            doc = json.load(f)
        gone = doc["lines"].pop()
        self.write(f"docs/spec-reads/{name}", json.dumps(doc))
        self.changed(lines={**self.words(doc["lines"])})
        code, out = self.asked()
        self.assertEqual(code, 1)
        self.assertIn(f"nobody read the {gone['kind']} line {gone['line']} of {gone['file']}", out)

    @staticmethod
    def words(lines: list[dict[str, str]]) -> dict[str, int]:
        said = [x["word"] for x in lines]
        return {w: said.count(w) for w in ("no change", "check mended", "new rule, no check yet", "not ours")}

    def test_a_record_for_another_version_is_refused(self) -> None:
        self.changed(version="2.4.0")
        code, out = self.asked()
        self.assertEqual((code, out), (1, "2.3.0: its record is for 2.4.0\n"))

    def test_a_release_without_a_record_is_refused(self) -> None:
        os.unlink(os.path.join(self.root, "evidence", "spec-read", "2.3.0.json"))
        code, out = self.asked()
        self.assertEqual((code, "2.3.0: no record evidence/spec-read/2.3.0.json" in out), (1, True))

    def test_another_head_of_main_or_other_numbers_are_refused(self) -> None:
        self.changed(github={"sha": "f" * 40, "date": "2026-12-28T10:00:00Z", "url": "x"})
        self.assertIn("as main's head, and not", self.asked()[1])
        for member in ({"lines": {}}, {"checks_moved": []}, {"read_in": []}):
            self.setUp()
            self.changed(**member)
            self.assertEqual(self.asked()[0], 1, member)

    def test_an_old_record_stays_sound_when_the_next_snapshot_is_read(self) -> None:
        """Upstream moves on after 2.3.0, a new snapshot is read, and every quote names the new commit."""
        new, docs = "a" * 40, os.path.join(self.root, "docs")
        shutil.copytree(os.path.join(docs, "spec-snapshots", self.commit), os.path.join(docs, "spec-snapshots", new))
        self.write(f"docs/spec-reads/{self.commit}-{new}.json", json.dumps({"from": self.commit, "to": new, "lines": []}))
        with open(os.path.join(docs, "check-ids.json"), encoding="utf-8") as f:
            self.write("docs/check-ids.json", f.read().replace(self.commit, new))
        self.assertEqual(self.asked()[0], 0, self.asked()[1])
        self.changed(checks_moved=["F2", "Z9"])
        self.assertIn("Z9, which is no check", self.asked()[1])
        self.changed(checks_moved=["F2"], lines={"no change": 1})
        code, out = self.asked()
        self.assertEqual((code, "its record says lines" in out), (1, True), out)

    def test_the_section_of_a_release_links_its_record(self) -> None:
        for says, wants in (("Nothing of it.", "doesn't link"),
                            ("[x](../evidence/spec-read/2.3.0.json)", "doesn't name the commit"),
                            (f"{self.commit[:12]}, [x](../evidence/spec-read/2.4.0.json)", "doesn't link")):
            self.page(says)
            code, out = self.asked()
            self.assertEqual((code, wants in out), (1, True), out)
        there = f"{self.commit[:12]} [x](../evidence/spec-read/2.3.0.json)"
        self.write("docs/RELEASES.md", f"## 2.3.0\n\nx\n\n## 2.2.1\n\n{there}\n")
        self.assertEqual(self.asked()[0], 1, "the link stands in another release's section")
        # and this repository's own page, for each release that has to have one
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "spec_read.py"), "--releases", "--from", "2.3.0",
                            "--max-age", "14"], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout)


class Repository(unittest.TestCase):
    def test_every_line_between_the_snapshots_of_this_repository_was_read(self) -> None:
        """No workflow has a step of its own for it: this is what holds the next move of the snapshot."""
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "spec_read.py"), "--check"], capture_output=True,
                           text=True, timeout=60, check=False)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "every binding line between the snapshots was read\n", ""))


class Advice(unittest.TestCase):
    def test_the_fix_texts_of_f21_and_f22_name_split_payments_and_sponsored_account_creation(self) -> None:
        with open(os.path.join(ROOT, "ts", "src", "fix-texts.ts"), encoding="utf-8") as f:
            ts = {k: json.loads(v) for k, v in re.findall(r'^  "(F2[12])": (".*"),$', f.read(), re.M)}
        for cid, words in (("F21", ("`extra.splits`", "for each leg")),
                           ("F22", ("`ataCreationSponsored`", "`ataCreationRequired`", "`CreateIdempotent`"))):
            for text in (FIX_TEXTS[cid], ts[cid]):
                for word in words:
                    self.assertIn(word, text)
            self.assertEqual(FIX_TEXTS[cid], ts[cid])


if __name__ == "__main__":
    unittest.main()
