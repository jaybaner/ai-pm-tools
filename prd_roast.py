"""prd-roast: grades a product spec, roasts it, then tells you how to fix it.

Runs on your machine. No model calls, no network, no dependencies.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
from html import escape
from pathlib import Path

__version__ = "0.1.1"

BUZZ = ["leverage", "seamless", "seamlessly", "delight", "delightful", "synergy", "robust", "best-in-class", "world-class",
        "cutting-edge", "revolutionary", "revolutionize", "game-changing", "game changer", "empower", "holistic", "frictionless",
        "next-gen", "next-generation", "paradigm", "disrupt", "disruptive", "supercharge", "unlock", "state-of-the-art",
        "turnkey", "ecosystem", "low-hanging fruit", "move the needle", "north star", "ai-powered", "ai-driven", "magical"]
VAGUE = ["fast", "quick", "quickly", "easy", "easily", "intuitive", "simple", "user-friendly", "scalable", "performant",
         "responsive", "modern", "flexible", "smooth", "clean"]
WEASEL = ["should", "could", "might", "ideally", "hopefully", "probably", "maybe", "as needed", "if possible", "where appropriate", "etc"]
METRIC = re.compile(r"(?<![\w.])(?:[$€£]\s?\d[\d,.]*|\d[\d,.]*\s?(?:%|percent\b|x\b|ms\b|s\b|sec|min|hour|day|week|users?\b|customers?\b|tickets?\b))", re.I)
METRIC_WORD = re.compile(r"metric|success|goal|target|measure|kpi|increase|reduce|decrease|improve|cut|grow|raise|lower|conver|retention|adoption|from .* to", re.I)
DATE = re.compile(r"\b(20\d\d-\d\d-\d\d|q[1-4]\b|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\b", re.I)
AI = re.compile(r"\b(ai|llm|gpt|claude|gemini|copilot|chatbot|machine learning|generative|agent)\b", re.I)


class Spec:
    def __init__(self, text):
        raw = text.splitlines()
        self.lines, fenced = [], False
        for l in raw:  # code samples are not prose, so they are left out
            if l.lstrip().startswith("```"):
                fenced = not fenced
                self.lines.append("")
            else:
                self.lines.append("" if fenced else re.sub(r"`[^`]*`|https?://\S+", " ", l))
        self.text = "\n".join(self.lines)
        self.words = re.findall(r"[A-Za-z][\w'-]*", self.text)
        self.title = next((l.lstrip("# ").strip() for l in self.lines if l.startswith("# ")), "Untitled spec")

    def find(self, rx):
        rx = re.compile(rx, re.I) if isinstance(rx, str) else rx
        return next((i for i, l in enumerate(self.lines, 1) if rx.search(l)), None)

    def has_section(self, rx):
        return self.find(r"^\s*(?:#+\s*|\*\*\s*|[-*]\s+\**)?(?:\d+[.)]\s*)?[^.:\n]{0,30}(?:%s)" % rx) is not None

    def hits(self, terms):
        """[(term, line)] for whole-word matches."""
        rx = re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)) + r")(?![\w-])", re.I)
        return [(m.group(1).lower(), i) for i, l in enumerate(self.lines, 1) for m in rx.finditer(l)]


def plural(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def top(hits, n=3):
    seen = list(dict.fromkeys(t for t, _ in hits))
    return ", ".join(f'"{t}"' for t in seen[:n])


def review(text):
    s = Spec(text)
    burns, wins = [], []

    def burn(id, cost, line, roast, fix):
        burns.append({"id": id, "cost": cost, "line": line, "roast": roast, "fix": fix})

    measurable = next((i for i, l in enumerate(s.lines, 1) if METRIC.search(l) and METRIC_WORD.search(l)), None)
    if measurable:
        wins.append(f"It has a goal with a number in it (line {measurable}).")
    else:
        burn("metric", 18, None, "Success is undefined, so this project cannot fail. Clever.",
             "Add one number you will move, from what to what, and by when.")

    if s.has_section(r"problem|pain|why now|background|opportunity|context"):
        wins.append("It says what the problem is.")
    else:
        burn("problem", 14, None, "It opens with the answer and never mentions the question.",
             "Start with the problem: who has it, how often, and what it costs them.")

    if s.has_section(r"non-?goals?|out of scope|not doing|won't do|not in scope"):
        wins.append("It says what you will not build. Rare and beautiful.")
    else:
        burn("scope", 12, None, "No non-goals. Every stakeholder has just heard \"yes\".",
             "List three things people will ask for that you are not building.")

    # these two checks share facts, so the roast never contradicts what it praises
    risks = s.has_section(r"risks?|assumptions?|open questions|what could go wrong|dependenc")
    plan = s.find(r"\bevals?\b|accuracy|hallucinat|fallback|human (?:review|hand|agent)|when it(?:'s| is) wrong|confidence") if AI.search(s.text) else None
    if risks:
        wins.append("It admits something could go wrong.")
    else:
        burn("risks", 9, None, "It plans for the AI being wrong and for nothing else going wrong. Optimistic." if plan else
             "No risks listed. Congratulations on the first risk-free project in history.",
             "Write the two ways this most likely fails, and how you would notice.")

    if s.has_section(r"users?|audience|persona|customers?|who (?:is|it)"):
        wins.append("It names who this is for.")
    else:
        burn("user", 9, None, "It is for \"users\", a group that includes everyone and describes no one.",
             "Name one specific person and what they are trying to get done.")

    if DATE.search(s.text):
        wins.append("It has a date.")
    else:
        burn("date", 6, None, "There is no date. It will ship on the 12th of Never.", "Add a target date, even a rough one, and what it depends on.")
    if s.find(r"\b(owner|dri|author|lead|pm)\b\s*[:|]"):
        wins.append("Someone's name is on it.")
    else:
        burn("owner", 5, None, "Nobody's name is on it. When it breaks, that will turn out to be a strategy.", "Put one owner's name at the top.")

    buzz = s.hits(BUZZ)
    if len(buzz) >= 2:
        burn("buzzwords", min(4 + 2 * len(buzz), 16), buzz[0][1],
             f"{plural(len(buzz), 'buzzword')}{', including' if len(buzz) > 3 else ':'} {top(buzz)}. Somewhere a consultant felt a warm glow.",
             "Swap each one for what the person will actually see or do.")
    vague = [(t, i) for t, i in s.hits(VAGUE) if not METRIC.search(s.lines[i - 1])]
    if len(vague) >= 2:
        burn("vague", min(3 + len(vague), 10), vague[0][1],
             f"It promises {top(vague)} and gives no numbers. So does every mattress advert.",
             "Give each one a number, such as \"loads in under 2 seconds\".")
    weasel = s.hits(WEASEL)
    if len(weasel) >= 4:
        burn("hedging", min(2 + len(weasel) // 2, 8), weasel[0][1],
             f"It hedges {len(weasel)} times ({top(weasel)}). This spec wants to see other people.",
             "Turn each one into \"will\", or move it to non-goals.")
    tbd = s.hits(["tbd", "todo", "tbc", "fixme", "???"])
    if tbd:
        burn("tbd", min(3 + 2 * len(tbd), 10), tbd[0][1], f"{plural(len(tbd), 'TBD')}. The best parts are still in the author's head.",
             "Give each one an owner and a date, or decide it now.")

    if AI.search(s.text):
        if plan:
            wins.append(f"It has a plan for when the AI is wrong (line {plan}).")
        else:
            burn("ai", 12, s.find(AI), "It lists risks, but has no way to catch a bad AI answer and no backup when one gets through. The AI will not mention it." if risks else
             "It adds AI with no way to catch a bad answer and no backup when one gets through. The AI will not mention it.",
                 "Say how you will test it, how good is good enough, and what people see when it fails.")

    mvp = s.find(r"\bmvp\b")
    reqs = sum(bool(re.match(r"\s*(?:[-*]|\d+[.)])\s+\S", l)) for l in s.lines)
    if mvp and reqs > 25:
        burn("mvp", 7, mvp, f"An MVP with {reqs} bullet points. The M appears to stand for Maximum.", "Keep the five that prove the idea. Move the rest to \"later\".")
    n = len(s.words)
    if n < 80:
        burn("short", 10, None, f"{n} words. That is not a spec, it is a mood.", "Cover the problem, the person, the goal and the non-goals.")
    elif n > 3000:
        burn("long", 8, None, f"{n:,} words. The only one who will finish it is the AI you ask to summarise it.", "Put a one-page version on top and move the rest to an appendix.")

    burns.sort(key=lambda b: -b["cost"])
    score = max(0, round(100 - 0.75 * sum(b["cost"] for b in burns)))
    grade = next(g for limit, g in ((90, "A"), (78, "B"), (64, "C"), (48, "D"), (0, "F")) if score >= limit)
    return {"title": s.title, "score": score, "grade": grade, "verdict": VERDICT[grade], "words": n, "burns": burns, "wins": wins}


VERDICT = {
    "A": "Annoyingly good. Ship it.",
    "B": "Solid. Fix the holes before engineering finds them.",
    "C": "There is a good spec in here, asking for help.",
    "D": "This is a wish list wearing a lanyard.",
    "F": "This is a horoscope with a Jira ticket.",
}


def where(b):
    return f"line {b['line']}: " if b["line"] else ""


def to_text(r):
    out = ["", f"  prd-roast   Spec graded: {r['title']}", f"  GRADE {r['grade']}   {r['score']}/100", f"  {r['verdict']}", ""]
    for b in r["burns"]:
        out += textwrap.wrap(where(b) + b["roast"], 84, initial_indent="  * ", subsequent_indent="    ")
        out += textwrap.wrap("Fix: " + b["fix"], 84, initial_indent="    ", subsequent_indent="    ")
    if r["wins"]:
        out += ["", "  In fairness:"] + [f"  + {w}" for w in r["wins"]]
    return "\n".join(out + [""])


def to_md(r):
    out = [f"# prd-roast: {r['grade']} ({r['score']}/100)", "", f"Spec graded: {r['title']}", "", f"_{r['verdict']}_", ""]
    if r["burns"]:
        out += ["| The roast | The fix |", "| --- | --- |"]
        out += [f"| {(where(b) + b['roast']).replace('|', chr(92) + '|')} | {b['fix']} |" for b in r["burns"]]
    if r["wins"]:
        out += ["", "**In fairness**", ""] + [f"- {w}" for w in r["wins"]]
    return "\n".join(out + [""])


INK = {"A": "#1b7f4b", "B": "#3b7a1e", "C": "#b26a00", "D": "#c2410c", "F": "#c81e1e"}


def to_svg(r):
    """A 1200 x 1200 card, the size that fits a LinkedIn or X post."""
    ink = INK[r["grade"]]
    title = textwrap.shorten(r["title"], 44, placeholder="…")
    font = "Georgia,'Times New Roman',serif"
    sans = "Helvetica,Arial,sans-serif"
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 1200" width="1200" height="1200" role="img" '
           f'aria-label="prd-roast of {escape(title)}: grade {r["grade"]}, {r["score"]} out of 100">',
           '<rect width="1200" height="1200" fill="#fdf8ec"/>']
    out += [f'<line x1="0" x2="1200" y1="{y}" y2="{y}" stroke="#d6e2ee" stroke-width="2"/>' for y in range(170, 1200, 58)]
    out.append('<line x1="96" x2="96" y1="0" y2="1200" stroke="#f0b8b8" stroke-width="3"/>')
    out.append(f'<text x="130" y="86" font-family="{sans}" font-size="50" font-weight="bold" fill="#22303c">Tool: prd-roast</text>')
    out.append(f'<text x="528" y="84" font-family="{sans}" font-size="25" fill="#5d6b78">Grades your product spec and shows how to fix it</text>')
    out.append(f'<text x="130" y="140" font-family="{sans}" font-size="31" fill="#5d6b78">Spec graded: {escape(title)}</text>')
    # the teacher's red-pen grade, circled
    out.append(f'<g transform="translate(975 330) rotate(-9)"><ellipse rx="150" ry="136" fill="none" stroke="{ink}" stroke-width="9"/>'
               f'<ellipse rx="158" ry="129" fill="none" stroke="{ink}" stroke-width="4" transform="rotate(5)"/>'
               f'<text text-anchor="middle" y="66" font-family="{font}" font-size="200" font-weight="bold" fill="{ink}">{r["grade"]}</text></g>')
    out.append(f'<text x="130" y="274" font-family="{font}" font-size="92" font-weight="bold" fill="{ink}">{r["score"]}<tspan font-size="46">/100</tspan></text>')
    y = 344
    for l in textwrap.wrap(r["verdict"], 30):
        out.append(f'<text x="130" y="{y}" font-family="{font}" font-style="italic" font-size="42" fill="{ink}">{escape(l)}</text>')
        y += 54
    y = 530
    wins = r["wins"][:4 if r["burns"] else 7]
    floor = 1110 - (52 * len(wins) + 20 if wins else 0)  # keep room for what passed
    for b in r["burns"][:5]:
        lines = textwrap.wrap(b["roast"], 58)
        if y + 46 * (len(lines) - 1) > floor:
            break
        out.append(f'<text x="130" y="{y}" font-family="{font}" font-size="36" fill="{ink}">✗</text>')
        for l in lines:
            out.append(f'<text x="180" y="{y}" font-family="{font}" font-size="35" fill="#22303c">{escape(l)}</text>')
            y += 46
        y += 26
    if not r["burns"]:
        out.append(f'<text x="130" y="{y}" font-family="{font}" font-size="38" fill="#22303c">Nothing to roast. The reviewer is upset.</text>')
        y += 80
    for w in wins:
        out.append(f'<text x="130" y="{y}" font-family="{font}" font-size="36" fill="{INK["A"]}">✓</text>')
        out.append(f'<text x="180" y="{y}" font-family="{font}" font-size="35" fill="{INK["A"]}">{escape(re.sub(r" [(]line [0-9]+[)]", "", w))}</text>')
        y += 52
    out.append(f'<text x="130" y="1158" font-family="{sans}" font-size="28" fill="#5d6b78">Roast your own spec: github.com/jaybaner/ai-pm-tools</text>')
    return "\n".join(out + ["</svg>", ""])


def browser():
    names = ["google-chrome", "chromium", "chromium-browser", "chrome", "msedge", "microsoft-edge"]
    spots = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
    return next((p for p in map(shutil.which, names) if p), None) or next((p for p in spots if Path(p).exists()), None)


def save_card(r, path):
    path = Path(path)
    svg = to_svg(r)
    if path.suffix.lower() != ".png":
        path.write_text(svg, encoding="utf-8")
        return path
    exe = browser()
    if not exe:
        path = path.with_suffix(".svg")
        path.write_text(svg, encoding="utf-8")
        print("No Chrome or Edge found to make a PNG, so this is an SVG instead.", file=sys.stderr)
        return path
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "card.html"
        page.write_text(f'<!doctype html><meta charset="utf-8"><body style="margin:0">{svg}', encoding="utf-8")
        cmd = [exe, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={d}/profile",
               "--window-size=1200,1200", f"--screenshot={path.resolve()}", page.as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            cmd.insert(1, "--no-sandbox")  # Chrome refuses to run as root without this
        subprocess.run(cmd, check=True, capture_output=True, timeout=60)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="prd-roast", description="Grades your product spec, roasts it, then tells you how to fix it.")
    ap.add_argument("spec", help="a Markdown or text file, or - to read from the keyboard or a pipe")
    ap.add_argument("--card", metavar="FILE", help="also save a shareable image (.png or .svg)")
    ap.add_argument("--format", choices=["text", "md", "json"], default="text")
    ap.add_argument("--min", type=int, metavar="SCORE", help="exit 1 if the score is below this, for use in CI")
    ap.add_argument("--version", action="version", version=f"prd-roast {__version__}")
    a = ap.parse_args(argv)
    if a.spec == "-":
        text = sys.stdin.read()
    elif Path(a.spec).is_file():
        text = Path(a.spec).read_text(encoding="utf-8", errors="replace")
    else:
        ap.error(f"file not found: {a.spec}")
    if not text.strip():
        ap.error("the spec is empty")
    r = review(text)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print({"text": to_text, "md": to_md, "json": lambda x: json.dumps(x, indent=2)}[a.format](r))
    if a.card:
        print(f"Card saved to {save_card(r, a.card)}", file=sys.stderr)
    return 1 if a.min is not None and r["score"] < a.min else 0


if __name__ == "__main__":
    sys.exit(main())
