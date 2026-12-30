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
        self.assertEqual(before["grade"], "D")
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

    def missing(self, text):
        """What each risk lacks, by first letter: s = spot it, f = fallback, o = owner."""
        short = dict(zip(pr.NEEDS, "sfo"))
        return ["".join(short[m] for m in g["missing"]) for g in pr.risk_gaps(pr.Spec(text).lines)]

    def test_each_risk_needs_a_signal_a_fallback_and_an_owner(self):
        for want, text in {
            "sfo": "Replies go stale.",
            "fo": "Replies go stale. We check 20 a week.",
            "o": "Replies go stale. We check 20 a week and roll back if needed.",
            "": "Replies go stale. We check 20 a week and roll back if needed. Owner: Sam.",
            "so": "Replies go stale. Fallback: a person answers. Owner: TBD",
            "f": "Replies go stale. Alerts fire at 5%. No fallback yet. Sam owns this.",
        }.items():
            self.assertEqual(self.missing(f"## Risks\n\n- {text}\n"), [want], text)

    def test_words_about_the_risk_are_not_a_plan(self):
        self.assertEqual(self.missing("## Risks\n- Users switch to a rival\n- It is not monitored\n- The model fails to detect fraud\n- Nobody owns the data"), ["sfo"] * 4)

    def test_risks_in_other_shapes(self):
        table = "## Risks\n| Risk | Signal | Mitigation | Owner |\n|---|---|---|---|\n| Stale | edits | hide it | Sam |\n| Slow | | cache | TBD |\n"
        self.assertEqual(self.missing(table), ["", "so"])
        self.assertEqual(self.missing("## Risks\n### Stale\nWe check daily.\n### Slow\nOwner: Sam\n## Goals\n- Grow"), ["fo", "sf"])
        self.assertEqual(self.missing("Risks\n\n\u2022 Stale\n\u2022 Slow\n\nTimeline\n\n\u2022 May"), ["sfo", "sfo"])  # pasted from Word
        self.assertEqual(self.missing("**Risks:** it goes stale"), ["sfo"])
        self.assertEqual(self.missing("## Risks\nOwner for all of these: Sam\n- Stale\n  - Fallback: a person\n- Slow"), ["s", "sf"])
        self.assertEqual(self.missing("Risk level: low\n## Risks\n- Stale\n- Slow"), ["sfo", "sfo"])
        self.assertEqual(self.missing("## Goals\n- Grow at-risk accounts"), [])

    def test_specs_pasted_from_a_doc(self):
        top = "KYC Recovery PRD\n\nProblem\nPeople drop out.\n\n"
        for text in (
            "Risks\nRisk\tMitigation\tOwner\nOutage\tQueue and retry\tPM\nUsers ignore nudges\tCap at three\tEng lead\n\nTimeline\nMay",
            "Risks\n- Risk 1: Outage\n- Mitigation: retry\n- Owner: PM\n- Risk 2: Users ignore nudges\n- Mitigation: cap at three\n- Owner: Eng lead",
            "6. Risks\nRisk 1: Outage\nMitigation: retry\nOwner: PM\nRisk 2: Users ignore nudges\nMitigation: cap at three\nOwners: PM / Eng lead\n7. Timeline\nMay",
            "Risks\n\nRisk 1: Outage\n\nMitigation: retry\n\nOwner: PM\n\nRisk 2: Users ignore nudges\n\nMitigation \u2013 cap at three\n\nOwner(s): Eng lead",
        ):
            gaps = pr.risk_gaps(pr.Spec(top + text).lines)
            self.assertEqual([(g["risk"], g["missing"]) for g in gaps], [("Outage", ["a way to spot it"]), ("Users ignore nudges", ["a way to spot it"])], text)
        self.assertEqual(self.missing("## Risks\n- Outage. Mitigation: retry. Owners: TBD"), ["so"])
        self.assertEqual(pr.review(top)["title"], "KYC Recovery PRD")

    def test_roles_are_quoted_back_not_called_missing(self):
        owner = next(b for b in pr.review("KYC PRD\n\nOwners: PM / Eng lead\n")["burns"] if b["id"] == "owner")
        self.assertIn("PM / Eng lead", owner["roast"])

    def test_goal_without_the_word_goal(self):
        self.assertNotIn("metric", ids("Success metrics\nKYC completion: 75%"))
        self.assertNotIn("metric", ids("KYC completion 62% \u2192 75%"))
        self.assertIn("metric", ids("Non-goals\nA 20% discount"))

    def test_mitigation_burn(self):
        self.assertIn("mitigation", ids(BEFORE))
        self.assertNotIn("mitigation", ids("We add a chair."))  # no risks listed is its own roast
        self.assertIn("Every risk has a way to spot it, a fallback and an owner.", pr.review(AFTER)["wins"])
        for text in (pr.to_text(pr.review(BEFORE)), pr.to_md(pr.review(BEFORE))):
            self.assertIn("Shop policies change", text)

    def test_owner_and_date(self):
        self.assertFalse({"owner", "date"} & ids("Owner: Sam. Target: Q3"))

    def test_a_role_is_not_a_name(self):
        table = "| Risk | Owner |\n|---|---|\n| Users leave | {} |"
        for spec in ["Owner: Sam", "Owner: sam lee", "**Owner:** Sam Lee (PM)", "Owner: PM, Sam Lee", "Owner: @sam", "PM: Sam Lee", "Eng lead: Priya",
                     "| Owner | Sam |\n|---|---|\n| Date | 5 May |", table.format("Sam"), table.format("PM") + "\n| Bad match | Sam |"]:
            self.assertNotIn("owner", ids(spec), spec)
        for spec in ["Owner: PM", "Owner: TBD", "Owner:", "Owner: ?", "Owner: PM. Target: Q3", "Owner: TBD, Target: Q3", "Owner: PM / Eng lead", "Owner: Onboarding team",
                     "Eng lead: reviews the queue", table.format("PM") + "\n| Bad match | Eng lead |", table.format("TBD"), "No one here"]:
            self.assertIn("owner", ids(spec), spec)
        roast = next(b for b in pr.review("Owner: Eng lead")["burns"] if b["id"] == "owner")
        self.assertIn("Eng lead", roast["roast"])
        self.assertIn("next to the role", roast["fix"])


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
            self.assertEqual(json.loads(out.getvalue())["grade"], "D")
            self.assertTrue(card.exists())


if __name__ == "__main__":
    unittest.main()
