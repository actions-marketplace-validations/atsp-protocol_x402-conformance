"""SVM exact 1.5: a facilitator says in extra.transactionVersions which message versions it takes. The payments of `x402conf
facilitator` are version 0, so one that takes version 1 alone must refuse them, and that is told as not run (XC-592)."""

from __future__ import annotations

import json
import os
import shlex
import sys
import unittest
from typing import Any

from tests.test_facilitator_command import ROOT, cli, free_port

DOUBLE = os.path.join(ROOT, "tests", "facilitator_svm_double.py")
REFUSED = "the sound payment was not accepted, so a refusal proves nothing"


def checked(versions: str = "", fault: str = "") -> tuple[int, dict[str, Any]]:
    port = free_port()
    program = f"{shlex.quote(sys.executable)} {shlex.quote(DOUBLE)}"
    start = f"VERSIONS={shlex.quote(versions)} FAULT={fault} PORT={port} exec {program}"
    code, out, err = cli("--start", start, "--url", f"http://127.0.0.1:{port}")
    if not out:
        raise AssertionError(err)
    return code, json.loads(out)


class Versions(unittest.TestCase):
    def graded(self, out: dict[str, Any]) -> list[str]:
        return [r["id"] for r in out["results"] if r["id"].startswith("F") and r["status"] in ("pass", "fail")]

    def test_version_1_alone_is_not_run_and_says_why(self) -> None:
        code, out = checked("[1]", "not_version_0")
        why = out["control"]["reason"]
        self.assertIn("extra.transactionVersions", why)
        self.assertIn("version 0", why)
        self.assertNotIn("answer", out["control"])   # nothing was sent: no refusal of its is held against it
        self.assertEqual((code, out["verdict"], self.graded(out)), (2, "not_graded", []))
        f1 = next(r for r in out["results"] if r["id"] == "F1")
        self.assertEqual((f1["status"], f1["detail"]["reason"]), ("not_run", why))

    def test_no_version_or_version_0_still_fails(self) -> None:
        for versions in ("", "[0]", "[0, 1]"):
            with self.subTest(versions=versions):
                code, out = checked(versions, "not_version_0")
                self.assertEqual((code, out["verdict"], out["control"]["reason"]), (2, "not_graded", REFUSED))
                self.assertEqual(out["control"]["answer"]["said"], "refused")
                self.assertEqual((out["complete"], self.graded(out)), (False, []))
                self.assertNotIn("transactionVersions", out["control"]["reason"] + out["control"]["next"])   # no excuse by it

    def test_a_field_that_the_specification_calls_invalid_is_not_run_and_says_so(self) -> None:
        for versions in ('["1"]', "[0, 2]", '["legacy"]', "[null]", "[true]", "[]", "0"):
            with self.subTest(versions=versions):
                code, out = checked(versions)
                self.assertIn("extra.transactionVersions", out["control"]["reason"])
                self.assertIn("invalid", out["control"]["reason"])
                self.assertEqual((code, self.graded(out)), (2, []))

    def test_a_sound_one_that_advertises_version_0_is_graded_as_before(self) -> None:
        code, out = checked("[0, 1]")
        self.assertEqual((code, out["verdict"]), (0, "pass"))


if __name__ == "__main__":
    unittest.main()
