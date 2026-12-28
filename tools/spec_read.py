"""What the specification added, changed or dropped between two snapshots, and who read it (XC-592).

Each time the snapshot under docs/spec-snapshots moves, docs/spec-reads/<old>-<new>.json holds one entry for every binding line
that is new, changed or gone between the two: its word, its reader and the reason. The words:

  no change                 the checks and the advice hold under the new text
  check mended              the reason names which
  new rule, no check yet    the reason names the task, or says why there is none
  not ours                  no check of this suite touches it

  --check          every such line has its entry, and no entry is for a line that is not there; ends 1, naming each
  --list OLD NEW   prints the lines between two snapshots, as JSON, to be filled in

A binding line is one with MUST, SHALL, REQUIRED or SHOULD in capitals. A rule stated without them is NOT caught.
A line that only moved, or changed in its Markdown alone, is not listed.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
from typing import Any

SNAPSHOTS, READS = "docs/spec-snapshots", "docs/spec-reads"
WORDS = ("no change", "check mended", "new rule, no check yet", "not ours")
BINDING = re.compile(r"\b(MUST|SHALL|REQUIRED|SHOULD)\b")
COMMIT = re.compile(r"[0-9a-f]{40}")
ALIKE = 0.6   # two lines of one file are one line that changed from here on
Line = dict[str, Any]


def plain(line: str) -> str:
    """A line without its Markdown and with single spaces: what has to differ for a line to count as changed."""
    line = re.sub(r"\]\([^)]*\)", "]", line)
    return re.sub(r"\s+", " ", re.sub(r"[*#`\[\]]+", "", line).replace("|", " ")).strip()


def binding(root: str, commit: str) -> dict[str, list[tuple[int, str]]]:
    base = os.path.join(root, SNAPSHOTS, commit)
    if not os.path.isdir(base):
        raise ValueError(f"no snapshot {commit} under {SNAPSHOTS}")
    out: dict[str, list[tuple[int, str]]] = {}
    for folder, _, names in os.walk(base):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8") as f:
                rows = [(n, x.strip()) for n, x in enumerate(f, 1) if BINDING.search(x)]
            out[os.path.relpath(path, base).replace(os.sep, "/")] = rows
    return out


def only_in(these: list[tuple[int, str]], those: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """The lines of these that those don't have, each counted: a line that stands twice and once before is new once."""
    left = [plain(x) for _, x in those]
    out = []
    for n, x in these:
        if plain(x) in left:
            left.remove(plain(x))
        else:
            out.append((n, x))
    return out


def differences(root: str, old: str, new: str) -> list[Line]:
    before, after = binding(root, old), binding(root, new)
    out: list[Line] = []
    for name in sorted(set(before) | set(after)):
        a, b = before.get(name, []), after.get(name, [])
        gone, come = only_in(a, b), only_in(b, a)
        pairs = [(difflib.SequenceMatcher(None, plain(x), plain(y), autojunk=False).ratio(), i, j)
                 for i, (_, x) in enumerate(gone) for j, (_, y) in enumerate(come)]
        pairs.sort(key=lambda p: (-p[0], p[1], p[2]))
        mate: dict[int, int] = {}
        for ratio, i, j in pairs:
            if ratio >= ALIKE and i not in mate.values() and j not in mate:
                mate[j] = i
        out += [{"file": name, "kind": "changed", "line": n, "text": y, "was": gone[mate[j]][1]} if j in mate else
                {"file": name, "kind": "new", "line": n, "text": y} for j, (n, y) in enumerate(come)]
        out += [{"file": name, "kind": "gone", "line": n, "text": x} for i, (n, x) in enumerate(gone) if i not in mate.values()]
    return out


def key(x: Line) -> tuple[Any, ...]:
    return x.get("file"), x.get("kind"), x.get("line"), x.get("text"), x.get("was")


def problems_of(root: str, name: str) -> list[str]:
    with open(os.path.join(root, READS, name), encoding="utf-8") as f:
        doc = json.load(f)
    old, new = doc["from"], doc["to"]
    if name != f"{old}-{new}.json":
        return [f"{name}: from and to are not the two in its name"]
    out, want = [], differences(root, old, new)
    said: dict[tuple[Any, ...], Line] = {}
    for r in doc["lines"]:
        if key(r) in said:
            out.append(f"{name}: read twice: {r.get('file')} line {r.get('line')}")
        said[key(r)] = r
    for x in want:
        r = said.pop(key(x), None)
        where = f"{x['kind']} line {x['line']} of {x['file']}"
        if r is None:
            out.append(f"{name}: nobody read the {where}: {x['text'][:160]}")
        elif r.get("word") not in WORDS:
            out.append(f"{name}: the {where} has no word of the four: {r.get('word')!r}")
        elif not all(isinstance(r.get(k), str) and r[k].strip() for k in ("reader", "reason")):
            out.append(f"{name}: the {where} has no reader or no reason")
    return out + [f"{name}: no such line between the two: {k[1]} line {k[2]} of {k[0]}" for k in said]


def check(root: str) -> list[str]:
    """Every read file, and that each snapshot the repository keeps is the start or the end of one."""
    folder = os.path.join(root, READS)
    names = sorted(n for n in os.listdir(folder) if n.endswith(".json")) if os.path.isdir(folder) else []
    out = [p for n in names for p in problems_of(root, n)]
    kept = [d for d in os.listdir(os.path.join(root, SNAPSHOTS)) if COMMIT.fullmatch(d)]
    if len(kept) > 1:
        out += [f"snapshot {d}: no file under {READS} reads from it or to it"
                for d in sorted(kept) if not any(d in n for n in names)]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", nargs=2, metavar=("OLD", "NEW"))
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    a = ap.parse_args(argv)
    if a.list:
        print(json.dumps(differences(a.root, *a.list), indent=1, ensure_ascii=False))
        return 0
    if not a.check:
        ap.error("--check or --list OLD NEW")
    said = check(a.root)
    print("\n".join(said) if said else "every binding line between the snapshots was read")
    return 1 if said else 0


if __name__ == "__main__":
    sys.exit(main())
