#!/usr/bin/env python3
"""Split the Python suite into shards for CI (task XC-333).

    python3 tools/suite_shards.py --run I/N       run shard I of N, as `python -m unittest discover -s tests -v` would
    python3 tools/suite_shards.py --list N        print each shard's modules and expected seconds

The modules are the test_*.py files in tests/, read each time, so a new one is always in exactly one shard. SECONDS only
decides which: the longest go first, each to the lightest shard. A module it does not name counts as DEFAULT; a wrong
number makes a shard slower and never leaves a test out. The numbers come from tools/suite_times.py on CI's logs.

A shard fails when a test fails, when a module cannot be imported, and when a module holds no test at all."""

from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent.parent / "tests"
# Seconds in CI, 25 Dec 2026; only the modules above 8 s. Timed on another machine, times 0.55, which is what CI took of that
# machine's time over the modules that both had run; test_first_time waits as long on both.
SECONDS = {"test_first_time": 413, "test_corpus_cases": 309, "test_facilitator_command": 294, "test_payment_record":
           211, "test_check_admission": 155, "test_maintainer_client": 125, "test_testbed": 113, "test_cli_paths": 94,
           "test_interdeps": 93, "test_mutation_matrix": 91, "test_interdeps_shipped_ranges": 85,
           "test_buyer_example": 53, "test_examples_open_payment": 49, "test_adoption_kits": 43, "test_false_alarms":
           41, "test_house": 41, "test_walks": 40, "test_model_checks": 39, "test_one_shape": 35, "test_f15_bodies":
           34, "test_facilitator_solana": 31, "test_offline": 30, "test_ci_file": 29, "test_hostile_input": 28,
           "test_advertised_both": 27, "test_auto_listing": 25, "test_discover_rows": 22, "test_client_terms_docs":
           21, "test_compare": 20, "test_first_steps": 20, "test_maintainer_run": 20, "test_release_verify": 19,
           "test_c4_real": 18, "test_client_lost_answer_docs": 18, "test_parity": 18, "test_maintainer_facilitator":
           16, "test_first_look": 15, "test_money_stories": 15, "test_rows_together": 15, "test_source_commit": 15,
           "test_adopt_resume": 14, "test_sound_projects": 14, "test_start_option": 14, "test_agent_e2e": 13,
           "test_facilitator_testnets": 12, "test_pages_match_release": 12, "test_start_here": 9}
DEFAULT = 1.0


def modules() -> list[str]:
    """Every test module, sorted. One in a folder below tests/ would not be found by discovery either: refuse it."""
    found = sorted(TESTS.rglob("test_*.py"))
    deep = [str(p) for p in found if p.parent != TESTS]
    if deep:
        raise SystemExit(f"suite_shards: test modules below tests/ would never run: {deep}")
    return [p.stem for p in found]


def shards(n: int) -> list[list[str]]:
    out: list[list[str]] = [[] for _ in range(n)]
    load = [0.0] * n
    for m in sorted(modules(), key=lambda m: (-SECONDS.get(m, DEFAULT), m)):
        k = load.index(min(load))
        out[k].append(m)
        load[k] += SECONDS.get(m, DEFAULT)
    return [sorted(s) for s in out]


def shard(i: int, n: int) -> list[str]:
    return shards(n)[i]


def problems(split: list[list[str]]) -> list[str]:
    """Modules that this split runs in no shard, or in more than one."""
    counts = {m: sum(s.count(m) for s in split) for m in modules()}
    return [f"{m}: in no shard" if not c else f"{m}: in {c} shards" for m, c in counts.items() if c != 1]


def parse(text: str) -> tuple[int, int]:
    i, slash, n = text.partition("/")
    if not (slash and i.isdigit() and n.isdigit() and int(i) < int(n)):
        raise ValueError(f"--run takes I/N with I from 0 to N-1, such as 0/4, not {text!r}")
    return int(i), int(n)


def run(i: int, n: int) -> int:
    split = shards(n)
    bad = problems(split)
    if bad:
        print("suite_shards: " + "; ".join(bad), file=sys.stderr)
        return 1
    print(f"suite_shards: shard {i} of {n}: {' '.join(split[i])}", file=sys.stderr)
    sys.path[0] = str(TESTS.parent)   # what `python -m unittest` puts there, not tools/
    suite = unittest.TestSuite()
    for m in split[i]:
        tests = unittest.TestLoader().discover(str(TESTS), pattern=f"{m}.py")
        if not tests.countTestCases():
            print(f"suite_shards: {m} holds no test", file=sys.stderr)
            return 1
        suite.addTests(tests)
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


def main(argv: list[str] | None = None) -> int:
    global TESTS
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--run", metavar="I/N")
    what.add_argument("--list", metavar="N", type=int)
    ap.add_argument("--tests", type=Path, help="another folder of test modules")
    a = ap.parse_args(argv)
    TESTS = a.tests or TESTS
    if a.run:
        try:
            i, n = parse(a.run)
        except ValueError as e:
            ap.error(str(e))
        return run(i, n)
    for k, s in enumerate(shards(a.list)):
        print(f"{k}: {round(sum(SECONDS.get(m, DEFAULT) for m in s))} s, {len(s)} modules: {' '.join(s)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
