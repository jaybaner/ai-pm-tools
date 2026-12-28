"""The web page has its own copy of the rules. This checks it agrees with prd_roast.py."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import prd_roast as pr  # noqa: E402

PAGE = (ROOT / "docs/prd-roast/index.html").read_text(encoding="utf-8")
SPECS = [p.read_text(encoding="utf-8") for p in sorted((ROOT / "examples/prd-roast").glob("*.md"))] + [
    (ROOT / "README.md").read_text(encoding="utf-8"),
    "We add an AI chatbot. Fallback: a person.", "We add an AI chatbot", "## Risks\nBad AI replies.",
    "hello", "Goal: grow\nOwner: Sam\n???", "```\nsynergy synergy\n```\nTBD TODO",
    "Leverage AI-powered synergy to delight. TBD. Fast, easy, simple.",
    "# MVP plan\n" + "- item one should probably work\n" * 30,
    "## Problem\nSlow. Fast in 2 seconds.\n## Users\nDana\nWe will cut time from 4 min to 2 min by Q3. " + "word " * 3100,
    "1. Context\r\nChatbot answers. Fallback: a human agent.\r\n**Non-goals**\r\nRobust, seamless.",
]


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
