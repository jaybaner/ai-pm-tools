"""The web page has its own copy of the rules. This checks it agrees with prd_roast.py."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import prd_roast as pr  # noqa: E402
from test_prd_roast import CASES, CHOSEN, NOT_CHOSEN, NOT_PROOF, PROOF  # noqa: E402

PAGE = (ROOT / "docs/prd-roast/index.html").read_text(encoding="utf-8")
SPECS = [p.read_text(encoding="utf-8") for p in sorted((ROOT / "examples/prd-roast").glob("*.md"))] + [
    (ROOT / "README.md").read_text(encoding="utf-8"),
    "We add an AI chatbot. Fallback: a person.", "We add an AI chatbot", "## Risks\nBad AI replies.",
    "hello", "Goal: grow\nOwner: Sam\n???", "```\nsynergy synergy\n```\nTBD TODO",
    "Leverage AI-powered synergy to delight. TBD. Fast, easy, simple.",
    "# MVP plan\n" + "- item one should probably work\n" * 30,
    "## Problem\nSlow. Fast in 2 seconds.\n## Users\nDana\nWe will cut time from 4 min to 2 min by Q3. " + "word " * 3100,
    "## Risks\n| Risk | Signal | Mitigation | Owner |\n|---|---|---|---|\n| Stale | edits | hide it | Sam |\n| Slow | | cache | TBD |\n",
    "## Risks\n### Stale\nWe check daily.\n### Slow\nOwner: Sam\n### Mitigations\nRoll back.\n## Goals\n- Grow",
    "Risks\n\n\u2022 Stale\n\u2022 Slow\n\nTimeline\n\n\u2022 May", "**Risks:** it\u2019s stale. Nobody owns it",
    "## Risks\nOwner for all of these: Sam\n" + "- A very long risk about many things that goes on well past the sixty letters allowed\n  - Fallback: TBD\n" * 7 + "- Slow. We check daily",
    "## What could go wrong\n\nIt breaks.\nWe pause it.\n\nIt is slow; owner Sam. No alerts.", "## Risks\n",
    "KYC PRD\n\nOwners: PM / Eng lead\n\nSuccess metrics\nCompletion 62% \u2192 75%\n\nRisks\nRisk\tMitigation\tOwner\nOutage\tretry\tPM\nUsers ignore nudges\tcap\tTBD\n\nTimeline\nMay",
    "6. Risks\nRisk 1: Outage\nMitigation: retry\nOwner(s): PM\nRisk 2 \u2013 Nudges\nIf errors go over 5% we roll back\n7. Timeline\nMay",
    "1. Context\r\nChatbot answers. Fallback: a human agent.\r\n**Non-goals**\r\nRobust, seamless.",
    "Owner: PM", "Owner: TBD, Target: Q3", "**Owner:** Sam Lee (PM)", "Owner: @sam", "Owner: ?", "Owner:", "Owner: Onboarding team", "Owner: \u00c9lodie", "Owner: <b>PM</b>",
    "Eng lead: reviews the queue", "| Owner | Sam |\n|---|---|\n| Date | 5 May |", "| Risk | Owner |\n|---|---|\n| Users leave | PM |\n| Bad match | Eng lead |",
] + [text for _, text in CASES] + PROOF + NOT_PROOF + CHOSEN + NOT_CHOSEN


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class WebMatchesPython(unittest.TestCase):
    def test_same_result(self):
        engine = re.search(r'<script id="engine">(.*?)</script>', PAGE, re.S).group(1)
        js = engine + f"\nconsole.log(JSON.stringify({json.dumps(SPECS)}.map(review)))"
        out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", check=True).stdout
        for spec, web in zip(SPECS, json.loads(out)):
            self.assertEqual(web, pr.review(spec), spec[:60])


if __name__ == "__main__":
    unittest.main()
