"""What the specification added, changed or dropped between two snapshots, and who read it (XC-592).

Each time the snapshot under docs/spec-snapshots moves, docs/spec-reads/<old>-<new>.json holds one entry for every binding line
that is new, changed or gone between the two: its word, its reader and the reason. The words:

  no change                 the checks and the advice hold under the new text
  check mended              the reason names which
  new rule, no check yet    the reason names the task, or says why there is none
  not ours                  no check of this suite touches it

  --check          every such line has its entry, and no entry is for a line that is not there; ends 1, naming each
  --list OLD NEW   prints the lines between two snapshots, as JSON, to be filled in
  --releases --from X.Y.Z --max-age DAYS
                   every release of the change log from X.Y.Z on has its record evidence/spec-read/<version>.json (XC-593):
                   the snapshot it was read against was the head of upstream's main at most DAYS days before the release's
                   day, no line up to it is unread, and its section of docs/RELEASES.md links the record and names the
                   commit. Nothing is asked over the net: the record holds GitHub's own answer
  --record X.Y.Z --answer FILE --seen TIME
                   writes that record. FILE is what `gh api repos/x402-foundation/x402/commits/main` printed, TIME when (UTC)

A binding line is one with MUST, SHALL, REQUIRED or SHOULD in capitals. A rule stated without them is NOT caught.
A line that only moved, or changed in its Markdown alone, is not listed.
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import json
import os
import re
import sys
from typing import Any

SNAPSHOTS, READS = "docs/spec-snapshots", "docs/spec-reads"
RECORDS, NOTES, PAGE, CODE = "evidence/spec-read", "CHANGELOG.md", "docs/RELEASES.md", "src/x402conf/spec.py"
SCHEMA = "x402-conformance.spec-read/1"
BEFORE_RECORDS = "0e6e8c55d86b4f14234fb6e49a4052074fb93e57"   # what the last release without a record was read against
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


def text_of(root: str, path: str) -> str:
    with open(os.path.join(root, path), encoding="utf-8") as f:
        return f.read()


def number(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split("."))


def releases(root: str, first: str) -> list[tuple[str, str]]:
    """(version, day) of the change log's sections from `first` on, the oldest first."""
    found = re.findall(r"(?m)^## (\d+\.\d+\.\d+) \((\d{4}-\d\d-\d\d)\)", text_of(root, NOTES))
    return sorted(((v, d) for v, d in found if number(v) >= number(first)), key=lambda x: number(x[0]))


def way(root: str, old: str, new: str) -> list[str]:
    """The read files that lead from one snapshot to the other, one after the other."""
    folder = os.path.join(root, READS)
    step = {n[:40]: n for n in sorted(os.listdir(folder)) if n.endswith(".json")} if os.path.isdir(folder) else {}
    out: list[str] = []
    while old != new:
        if old not in step or step[old] in out:
            raise ValueError(f"no file under {READS} leads on from {old} to {new}")
        out.append(step[old])
        old = step[old][41:81]
    return out


def moved(root: str, old: str, new: str) -> list[str]:
    """The checks whose quoted text, as it stands in the new snapshot, stands nowhere in the same file of the old one."""
    out = []
    for c in json.loads(text_of(root, "docs/check-ids.json"))["checks"]:
        a = c.get("anchor")
        if old != new and a and a.get("upstream_commit") == new:
            lines = text_of(root, f"{SNAPSHOTS}/{new}/{a['spec_file']}").splitlines()
            now = lines[int(a["line_start"]) - 1:int(a["line_end"])]
            try:
                was = text_of(root, f"{SNAPSHOTS}/{old}/{a['spec_file']}")
            except FileNotFoundError:
                was = ""
            if "\n".join(now) not in was:
                out.append(str(c["id"]))
    return out


def counted(root: str, old: str, new: str) -> dict[str, int]:
    words = [r["word"] for n in way(root, old, new) for r in json.loads(text_of(root, f"{READS}/{n}"))["lines"]]
    return {w: words.count(w) for w in WORDS}


def read_against(root: str) -> str:
    """The one snapshot that the catalogue names."""
    checks = json.loads(text_of(root, "docs/check-ids.json"))["checks"]
    named = {a["upstream_commit"] for c in checks if (a := c.get("anchor"))}
    if len(named) != 1:
        raise ValueError(f"the checks quote {len(named)} snapshots")
    return str(named.pop())


def before(root: str, version: str) -> str:
    """The snapshot of the last release before this one that has a record."""
    folder = os.path.join(root, RECORDS)
    found = os.listdir(folder) if os.path.isdir(folder) else []
    names = [n[:-5] for n in found if re.fullmatch(r"\d+\.\d+\.\d+\.json", n)]
    older = sorted((n for n in names if number(n) < number(version)), key=number)
    return str(json.loads(text_of(root, f"{RECORDS}/{older[-1]}.json"))["upstream_commit"]) if older else BEFORE_RECORDS


def record(root: str, version: str, answer: Line, seen: str) -> Line:
    new = read_against(root)
    old = before(root, version)
    return {"schema": SCHEMA, "version": version, "upstream_commit": new, "seen_as_main": seen,
            "github": {"sha": answer["sha"], "date": answer["commit"]["committer"]["date"], "url": answer["html_url"]},
            "before": old, "read_in": way(root, old, new), "checks_moved": moved(root, old, new),
            "lines": counted(root, old, new)}


def section(page: str, version: str) -> str:
    found = re.search(rf"(?ms)^## {re.escape(version)}\b[^\n]*\n(.*?)(?=^## |\Z)", page)
    return found.group(1) if found else ""


def link_problems(page: str, version: str, commit: str) -> list[str]:
    said, out = section(page, version), []
    if f"(../{RECORDS}/{version}.json)" not in said:
        out.append(f"{version}: its section of {PAGE} doesn't link {RECORDS}/{version}.json")
    if commit[:12] not in said:
        out.append(f"{version}: its section of {PAGE} doesn't name the commit {commit[:12]}")
    return out


def record_problems(root: str, version: str, day: str, max_age: int) -> list[str]:
    try:
        got = json.loads(text_of(root, f"{RECORDS}/{version}.json"))
    except FileNotFoundError:
        return [f"{version}: no record {RECORDS}/{version}.json: nobody says against which specification it was read"]
    out = []
    if got.get("version") != version:
        out.append(f"{version}: its record is for {got.get('version')}")
    commit = str(got.get("upstream_commit"))
    if got["github"]["sha"] != commit:
        out.append(f"{version}: GitHub's answer names {got['github']['sha'][:12]} as main's head, and not {commit[:12]}")
    age = (datetime.date.fromisoformat(day) - datetime.date.fromisoformat(got["seen_as_main"][:10])).days
    if not 0 <= age <= max_age:
        out.append(f"{version}: {commit[:12]} was seen as the head of main {age} days before the release, and {max_age} is "
                   "the most")
    try:
        want: Line = {"read_in": way(root, got["before"], commit), "lines": counted(root, got["before"], commit),
                      "before": before(root, version)}
        # which quotes changed can be reckoned again only while the checks still quote this record's snapshot
        if read_against(root) == commit:
            want["checks_moved"] = moved(root, got["before"], commit)
        else:
            known = {c["id"] for c in json.loads(text_of(root, "docs/check-ids.json"))["checks"]}
            out += [f"{version}: its record names {i}, which is no check" for i in got["checks_moved"] if i not in known]
    except (ValueError, OSError) as e:
        return [*out, f"{version}: {e}"]
    out += [f"{version}: its record says {k} {got.get(k)!r}, and the files say {v!r}"
            for k, v in want.items() if got.get(k) != v]
    out += [f"{version}: {p}" for n in want["read_in"] for p in problems_of(root, str(n))]
    return out + link_problems(text_of(root, PAGE), version, commit)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", nargs=2, metavar=("OLD", "NEW"))
    ap.add_argument("--releases", action="store_true")
    ap.add_argument("--from", dest="first", metavar="X.Y.Z")
    ap.add_argument("--max-age", type=int, metavar="DAYS")
    ap.add_argument("--record", metavar="X.Y.Z")
    ap.add_argument("--answer", metavar="FILE")
    ap.add_argument("--seen", metavar="TIME")
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    a = ap.parse_args(argv)
    if a.list:
        print(json.dumps(differences(a.root, *a.list), indent=1, ensure_ascii=False))
        return 0
    if a.record:
        if not (a.answer and a.seen):
            ap.error("--record X.Y.Z needs --answer FILE and --seen TIME")
        with open(a.answer, encoding="utf-8") as f:
            made = record(a.root, a.record, json.load(f), a.seen)
        os.makedirs(os.path.join(a.root, RECORDS), exist_ok=True)
        with open(os.path.join(a.root, RECORDS, f"{a.record}.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(made, indent=1, ensure_ascii=False) + "\n")
        print(f"written: {RECORDS}/{a.record}.json; its section of {PAGE} has to link it and to name "
              + str(made["upstream_commit"])[:12])
        return 0
    if a.releases:
        if not a.first or a.max_age is None:
            ap.error("--releases needs --from X.Y.Z and --max-age DAYS")
        found = releases(a.root, a.first)
        said = [p for v, day in found for p in record_problems(a.root, v, day, a.max_age)]
        if said:
            print("\n".join(said))
        elif found:
            print(f"each of the {len(found)} releases from {a.first} on says against which specification it was read")
        else:
            print(f"no release from {a.first} on is in {NOTES} yet, so there is no record to look at, and none was")
        return 1 if said else 0
    if not a.check:
        ap.error("--check, --list OLD NEW, --releases or --record X.Y.Z")
    said = check(a.root)
    print("\n".join(said) if said else "every binding line between the snapshots was read")
    return 1 if said else 0


if __name__ == "__main__":
    sys.exit(main())
