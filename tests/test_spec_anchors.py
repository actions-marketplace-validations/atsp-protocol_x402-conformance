"""Drift reports exactly the normative ids whose anchored text changed."""

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from spec_anchors import digest, drifted, drifted_from, load_checks, main, quote  # noqa: E402

PIN = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
NEWER = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"


def _tree(root: str, old: str, new: str) -> None:
    checks = {
        "ids": [],
        "checks": [
            {"id": "F1", "profile": "normative", "anchor": _anchor("same.md", 1, 1, old)},
            {"id": "S0", "profile": "normative", "anchor": _anchor("moved.md", 1, 1, old)},
            {"id": "P1", "profile": "security-profile"},
        ],
    }
    os.makedirs(os.path.join(root, "docs"), exist_ok=True)
    with open(os.path.join(root, "docs", "check-ids.json"), "w", encoding="utf-8") as f:
        json.dump(checks, f)
    for commit, moved in ((PIN, old), (NEWER, new)):
        for name, text in (("same.md", old), ("moved.md", moved)):
            path = os.path.join(root, "docs", "spec-snapshots", commit, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text + "\n")


def _anchor(spec_file: str, start: int, end: int, text: str) -> dict:
    return {
        "spec_file": spec_file,
        "upstream_commit": PIN,
        "line_start": start,
        "line_end": end,
        "quoted_text_sha256": digest(quote([text])),
    }


class Drift(unittest.TestCase):
    def test_lists_only_the_id_whose_text_changed(self) -> None:
        root = tempfile.mkdtemp()
        try:
            _tree(root, "alpha", "beta")
            self.assertEqual(drifted(root, NEWER), ["S0"])
        finally:
            shutil.rmtree(root)

    def test_unchanged_text_lists_nothing(self) -> None:
        root = tempfile.mkdtemp()
        try:
            _tree(root, "alpha", "alpha")
            self.assertEqual(drifted(root, NEWER), [])
        finally:
            shutil.rmtree(root)


class Upstream(unittest.TestCase):
    """--drift NAME --from DIR: a checkout of upstream, where text may have moved."""

    def setUp(self) -> None:
        self.root, self.up = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(shutil.rmtree, self.up, True)
        _tree(self.root, "alpha", "alpha")

    def theirs(self, **files: str) -> None:
        for name, text in files.items():
            with open(os.path.join(self.up, f"{name}.md"), "w", encoding="utf-8") as f:
                f.write(text)

    def said(self) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = main(["--drift", "main", "--from", self.up, "--root", self.root])
        return rc, out.getvalue()

    def test_text_that_only_moved_is_not_named(self) -> None:
        self.theirs(same="a new line\nalpha\n", moved="alpha\n")
        self.assertEqual(drifted_from(self.root, self.up), [])

    def test_text_with_other_words_and_a_file_that_is_gone_are_named(self) -> None:
        self.theirs(moved="alphabet\n")
        self.assertEqual(drifted_from(self.root, self.up), ["F1", "S0"])

    def test_a_folder_that_is_no_checkout_is_an_error_and_not_no_drift(self) -> None:
        self.theirs(same="alpha\n", moved="alpha\n")
        self.assertEqual(self.said()[0], 1)
        os.mkdir(os.path.join(self.up, "specs"))
        self.assertEqual(self.said(), (0, "0 quoted passage(s) stand no more in upstream main: none\n"))


class Provenance(unittest.TestCase):
    """The folder that is quoted, the page beside it and the job that watches (XC-260)."""

    ROOT = os.path.join(os.path.dirname(__file__), "..")

    def read(self, *path: str) -> str:
        with open(os.path.join(self.ROOT, *path), encoding="utf-8") as f:
            return f.read()

    def test_every_anchor_names_the_one_commit_that_the_page_calls_an_ancestor_of_main(self) -> None:
        checks = json.loads(self.read("docs", "check-ids.json"))["checks"]
        commits = {c["anchor"]["upstream_commit"] for c in checks if c.get("anchor")}
        self.assertEqual(len(commits), 1)
        self.assertRegex(self.read("docs", "spec-snapshots", "README.md"), rf"`{commits.pop()}`.*ancestor of main")

    def test_the_quotes_of_the_six_extensions_stand_in_the_snapshot_and_the_weekly_job_reads_them_too(self) -> None:
        from x402conf import extensions  # noqa: PLC0415 - the package, not the tool
        self.assertEqual([n for n, e in extensions.EXTENSIONS.items() if not extensions.anchor_holds(e["anchor"])], [])
        self.assertLessEqual({f"extension {n}" for n in extensions.EXTENSIONS}, {c["id"] for c in load_checks(self.ROOT)})

    def test_the_error_codes_we_call_listed_are_those_of_the_snapshots_own_section_9(self) -> None:
        """A list and no quote, so no anchor sees it move: a new code was told as 'not one the specification lists'."""
        from x402conf import extensions, harness  # noqa: PLC0415 - the package, not the tool
        text = self.read("docs", "spec-snapshots", extensions.SNAPSHOT, "specs", "x402-specification-v2.md")
        section = re.split(r"^## ", text.split("\n## 9. Error Handling\n", 1)[1], maxsplit=1, flags=re.M)[0]
        listed = re.findall(r"^- \*\*`([a-z0-9_]+)`\*\*:", section, re.M)
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(set(listed), set(harness.SPEC9_CODES))

    def test_the_job_reads_and_writes_nothing(self) -> None:
        job = self.read(".github", "workflows", "spec-drift.yml")
        self.assertEqual(re.findall(r"^ *([a-z-]+): (read|write)$", job, re.M), [("contents", "read")])
        self.assertNotRegex(job, r"secrets\.|github\.token|gh |git push|create-pull-request")
        self.assertIn("schedule:", job)


if __name__ == "__main__":
    unittest.main()
