import json
import sys
import tempfile
import unittest
import xml.dom.minidom
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import prd_roast as pr  # noqa: E402

BEFORE = (ROOT / "examples/prd-roast/before.md").read_text(encoding="utf-8")
AFTER = (ROOT / "examples/prd-roast/after.md").read_text(encoding="utf-8")


def ids(text):
    return {b["id"] for b in pr.review(text)["burns"]}


class Review(unittest.TestCase):
    def test_examples(self):
        before = pr.review(BEFORE)
        self.assertEqual(before["grade"], "C")
        self.assertTrue(before["wins"] and before["burns"])
        self.assertEqual(pr.review(AFTER)["grade"], "A")

    def test_every_burn_has_a_fix(self):
        self.assertTrue(all(b["fix"] and b["roast"] for b in pr.review(BEFORE)["burns"]))

    def test_metric_needs_a_number(self):
        self.assertIn("metric", ids("Goal: increase retention a lot"))
        self.assertNotIn("metric", ids("Goal: increase retention from 20% to 30%"))

    def test_vague_word_with_a_number_is_fine(self):
        self.assertNotIn("vague", ids("Fast: loads in 2 seconds\nQuick: replies in 5 min"))

    def test_code_and_links_are_not_roasted(self):
        self.assertNotIn("buzzwords", ids("```\nleverage synergy robust\n```\n`seamless` https://x.com/leverage-synergy"))

    def test_ai_burn_only_for_ai_specs(self):
        self.assertIn("ai", ids("We add an AI chatbot"))
        self.assertNotIn("ai", ids("We add a chair. It is plain."))
        self.assertNotIn("ai", ids("We add an AI chatbot. Fallback: a person."))

    def test_roast_does_not_contradict_the_passes(self):
        def roast(text, id):
            return next(b["roast"] for b in pr.review(text)["burns"] if b["id"] == id)
        # risks are listed but the AI has no fallback: say so, and never claim the risk was ignored
        self.assertIn("lists risks, but", roast(BEFORE, "ai"))
        self.assertNotIn("lists risks", roast("We add an AI chatbot", "ai"))
        # the AI has a fallback but there is no risks section: do not claim nothing was considered
        self.assertIn("plans for the AI being wrong", roast("We add an AI chatbot. Fallback: a person.", "risks"))
        self.assertIn("No risks listed", roast("We add a chair.", "risks"))

    def test_owner_and_date(self):
        self.assertFalse({"owner", "date"} & ids("Owner: Sam. Target: Q3"))


    def test_empty_hype_is_an_f(self):
        self.assertEqual(pr.review("Leverage AI-powered synergy to delight. TBD. Fast, easy, simple.")["grade"], "F")


class Output(unittest.TestCase):
    def test_card_shows_passes_and_problems(self):
        svg = pr.to_svg(pr.review(BEFORE))
        self.assertIn("✓", svg)
        self.assertIn("✗", svg)
        self.assertIn(">Tool: prd-roast<", svg)
        self.assertIn("Spec graded: SmartInbox", svg)

    def test_card_is_valid_and_escaped(self):
        svg = pr.to_svg(pr.review("# <b>Tom & \"Co\"</b>\nleverage synergy"))
        xml.dom.minidom.parseString(svg)
        self.assertNotIn("<b>", svg)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            spec, card = Path(d) / "s.md", Path(d) / "c.svg"
            spec.write_text(BEFORE, encoding="utf-8")
            out = StringIO()
            with redirect_stdout(out), redirect_stderr(StringIO()):
                code = pr.main([str(spec), "--format", "json", "--card", str(card), "--min", "80"])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out.getvalue())["grade"], "C")
            self.assertTrue(card.exists())


if __name__ == "__main__":
    unittest.main()
