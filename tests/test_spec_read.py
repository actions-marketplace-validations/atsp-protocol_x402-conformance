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
