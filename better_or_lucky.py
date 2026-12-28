"""better-or-lucky: the new version scored higher. Is it better, or lucky?

Reads eval results for an old and a new version on the same cases, and says whether the gap is real.
No network calls, no model calls, no dependencies.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import textwrap
from pathlib import Path

__version__ = "0.2.0"

PASS = {"pass", "passed", "yes", "y", "true", "ok", "correct", "good", "✓", "✔", "✅", "1"}
FAIL = {"fail", "failed", "no", "n", "false", "wrong", "incorrect", "bad", "✗", "✘", "❌", "x", "0"}
NUMBER = re.compile(r"^-?\d+(?:\.\d+)?%?$")
OLD = re.compile(r"^(old|before|baseline|current|control|a|v1)\b", re.I)
NEW = re.compile(r"^(new|after|candidate|challenger|variant|b|v2)\b", re.I)
NAME = re.compile(r"\b(case|name|input|question|id|test|prompt)\b", re.I)
MUST = re.compile(r"\b(must|critical|blocker)\b", re.I)


def table(text):
    """Rows of cells from a spreadsheet paste (tabs) or a CSV. Quoted cells may hold line breaks."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    first = next((l for l in text.split("\n") if l.strip()), "")
    sep = "\t" if "\t" in first else ";" if ";" in first and "," not in first else ","
    rows, row, cell, quoted, i = [], [], "", False, 0
    while i < len(text):
        ch = text[i]
        if quoted:
            if ch == '"' and text[i + 1:i + 2] == '"':
                cell += '"'
                i += 1
            elif ch == '"':
                quoted = False
            else:
                cell += ch
        elif ch == '"' and not cell.strip():
            cell, quoted = "", True
        elif ch == sep or ch == "\n":
            row.append(cell.strip())
            cell = ""
            if ch == "\n":
                rows.append(row)
                row = []
        else:
            cell += ch
        i += 1
    rows.append(row + [cell.strip()])
    return [r for r in rows if any(r)]


def is_value(s):
    return s.lower() in PASS or s.lower() in FAIL or bool(NUMBER.match(s))


def read(text):
    """The cases as (name, old, new, must-pass), plus how many rows could not be read."""
    rows = table(text)
    if not rows:
        return [], "pass", 0
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    name, old, new, must = (None, 0, 1, None) if width == 2 else (0, 1, 2, None)
    if width >= 2 and not (is_value(rows[0][old]) and is_value(rows[0][new])):
        head, rows = rows[0], rows[1:]

        def col(rx):
            return next((i for i, h in enumerate(head) if rx.search(h)), None)
        o, n = col(OLD), col(NEW)
        if o is not None and n is not None:
            old, new = o, n
            name = next((i for i, h in enumerate(head) if NAME.search(h) and i not in (o, n)), None)
            if name is None:
                name = next((i for i in range(width) if i not in (o, n) and not MUST.search(head[i])), None)
        must = next((i for i, h in enumerate(head) if MUST.search(h) and i not in (old, new, name)), None)
    if width < 2:
        return [], "pass", len(rows)
    cells = [v.lower() for r in rows for v in (r[old], r[new]) if is_value(v)]
    word = any(not NUMBER.match(v) for v in cells)
    kind = "pass" if word or all(v in ("0", "1") for v in cells) else "score"

    def value(s):
        s = s.lower()
        if kind == "score":
            return float(s.rstrip("%")) if NUMBER.match(s) else None
        return 1 if s in PASS else 0 if s in FAIL else None

    cases, skipped = [], 0
    for i, r in enumerate(rows, 1):
        a, b = value(r[old]), value(r[new])
        if a is None or b is None:
            skipped += 1
            continue
        label = " ".join(r[name].split()) if name is not None else ""
        cases.append((label or f"Case {i}", a, b, must is not None and r[must].lower() in PASS | {"must", "must pass", "critical"}))
    return cases, kind, skipped


def chance(up, down):
    """Exact two-sided sign test: how often equal versions would show a gap at least this big."""
    n, low = up + down, min(up, down)
    if n == 0 or up == down:
        return 1.0
    total, log_term = 0.0, n * math.log(0.5)
    for k in range(low + 1):
        total += math.exp(log_term)
        log_term += math.log((n - k) / (k + 1))
    return min(1.0, 2 * total)


def cases_needed(up, down, n):
    """Cases for an 80% chance of a clear answer, if the pattern so far holds."""
    if up == down:
        return None
    p, q = up / n, down / n
    gap = abs(p - q)
    root = 1.96 * math.sqrt(p + q) + 0.8416 * math.sqrt(p + q - gap * gap)
    return max(n + 10, math.ceil(root * root / (gap * gap) / 10) * 10)


def plural(n, one):
    return f"{n:,} {one}{'' if n == 1 else 's'}"


def review(text, lower_is_better=False):
    cases, kind, skipped = read(text)
    n = len(cases)
    if n == 0:
        return {"verdict": "EMPTY", "cases": 0, "skipped": skipped}
    sign = -1 if lower_is_better and kind == "score" else 1
    fixed = [c[0] for c in cases if (c[2] - c[1]) * sign > 0]
    broke = [c[0] for c in cases if (c[2] - c[1]) * sign < 0]
    # a must-pass case blocks when it fails now, or for scores, when it got worse
    held = [c[0] for c in cases if c[3] and (c[2] == 0 if kind == "pass" else (c[2] - c[1]) * sign < 0)]
    up, down = len(fixed), len(broke)
    p = chance(up, down)
    need = cases_needed(up, down, n) if p > 0.05 else None
    did = ("fixed", "broke") if kind == "pass" else ("improved", "worsened")

    if p <= 0.05:
        in_100 = math.floor(p * 100 + 0.5)
        luck = "If the two versions were equally good, a gap this big would turn up " + (
            "less than 1 time in 100." if p < 0.01 else f"about {plural(in_100, 'time')} in 100.")
    elif up + down == 0:
        luck = "Not one case changed."
    elif up == down:
        luck = f"It {did[0]} {up} and {did[1]} {down}. That is a draw."
    else:
        luck = f"If the two versions were equally good, you would still see a gap this big about {math.floor(p * 100 + 0.5)} times in 100."

    if held:
        verdict, head = "HOLD", "Hold it."
        todo = f"{plural(len(held), 'must-pass case')} {'fails' if kind == 'pass' and len(held) == 1 else 'fail' if kind == 'pass' else 'got worse'} in the new version. Fix {'it' if len(held) == 1 else 'them'} first, whatever the average says."
    elif up + down == 0:
        verdict, head = "SAME", "No difference."
        todo = "Pick the cheaper or faster version, or add harder cases that can tell them apart."
    elif p <= 0.05 and up > down:
        verdict, head = "BETTER", "Better, not lucky."
        todo = f"Read the {plural(down, 'case')} it {did[1]}. If you can live with {'that' if down == 1 else 'those'}, ship it." if down else "Nothing got worse. On these cases, ship it."
    elif p <= 0.05:
        verdict, head = "WORSE", "Worse, and not by bad luck."
        todo = "Keep the old version."
    else:
        verdict, head = "UNCLEAR", "Could be luck."
        if need is None:
            todo = f"Read both lists and decide which {'failures' if kind == 'pass' else 'drops'} you can live with, or add more cases."
        elif need > 5000:
            todo = "The gap is tiny. Pick on cost, speed or tone instead of adding thousands of cases."
        else:
            todo = f"Do not call it a win yet. If this pattern holds, roughly {need:,} cases should be enough to tell."

    if n < 20:
        todo += f" {plural(n, 'case')} is a small set, so add more of what real users send."
    r2 = lambda x: math.floor(x * 100 + 0.5) / 100
    return {
        "verdict": verdict, "headline": head, "luck": luck, "todo": todo, "kind": kind, "cases": n, "skipped": skipped,
        "old": r2(sum(c[1] for c in cases) / n * (100 if kind == "pass" else 1)),
        "new": r2(sum(c[2] for c in cases) / n * (100 if kind == "pass" else 1)),
        "chance": math.floor(p * 10000 + 0.5) / 10000, "need": need, "fixed": fixed, "broke": broke, "held": held,
        "marks": "".join("+" if (c[2] - c[1]) * sign > 0 else "-" if (c[2] - c[1]) * sign < 0 else
                         "=" if kind == "score" or c[2] else "x" for c in cases),
    }


def shown(x, kind):
    return f"{math.floor(x + 0.5)}%" if kind == "pass" else f"{x:g}"


def to_text(r, limit=10):
    k = r["kind"]
    out = ["", f"  better-or-lucky   {plural(r['cases'], 'case')}", "", f"  {r['headline'].upper()}",
           f"  Old {shown(r['old'], k)}, new {shown(r['new'], k)}", ""]
    out += textwrap.wrap(r["luck"], 84, initial_indent="  ", subsequent_indent="  ")
    out += textwrap.wrap(r["todo"], 84, initial_indent="  ", subsequent_indent="  ")
    groups = [("Must-pass cases to fix", r["held"]), ("Newly broken, read these first" if k == "pass" else "Got worse, read these first", r["broke"]),
              ("Fixed" if k == "pass" else "Improved", r["fixed"])]
    for title, names in groups:
        if names:
            out += ["", f"  {title} ({len(names)})"] + [f"    {textwrap.shorten(x, 90, placeholder='...')}" for x in names[:limit]]
            if len(names) > limit:
                out.append(f"    and {len(names) - limit} more")
    if r["skipped"]:
        out += ["", f"  Skipped {plural(r['skipped'], 'row')} with a missing or unreadable result."]
    return "\n".join(out + [""])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="better-or-lucky", description="The new version scored higher. Is it better, or lucky?")
    ap.add_argument("results", help="a CSV with a column for the case, the old result and the new result, or - for a pipe")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    ap.add_argument("--lower-is-better", action="store_true", help="for scores such as seconds or cost")
    ap.add_argument("--gate", action="store_true", help="exit 1 if the new version is worse or a must-pass case fails, for use in CI")
    ap.add_argument("--version", action="version", version=f"better-or-lucky {__version__}")
    a = ap.parse_args(argv)
    if a.results == "-":
        text = sys.stdin.read()
    elif Path(a.results).is_file():
        text = Path(a.results).read_text(encoding="utf-8", errors="replace")
    else:
        ap.error(f"file not found: {a.results}")
    r = review(text, a.lower_is_better)
    if r["verdict"] == "EMPTY":
        ap.error("no results found. Use one row per case, with a column for the old result and one for the new")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(json.dumps(r, indent=2) if a.format == "json" else to_text(r))
    return 1 if a.gate and r["verdict"] in ("WORSE", "HOLD") else 0


if __name__ == "__main__":
    sys.exit(main())
