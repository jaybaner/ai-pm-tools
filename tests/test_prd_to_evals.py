"""PRD to Evals lives in its web page. This runs the page's own rules in Node."""
import csv
import io
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import better_or_lucky as bl  # noqa: E402

PAGE = (ROOT / "docs/prd-to-evals/index.html").read_text(encoding="utf-8")
ENGINE = re.search(r'<script id="engine">(.*?)</script>', PAGE, re.S).group(1)
SAMPLE = (ROOT / "examples/prd-to-evals/sample.md").read_text(encoding="utf-8")


def js(code, value=None, engine=ENGINE):
    """Runs code after the engine, with V set to value, and returns what it evaluates to."""
    script = engine + f"\nconst V = {json.dumps(value)};\nconsole.log(JSON.stringify((() => {code})()));"
    done = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


# section, sentence, what it is. "none" means it says nothing about the AI's answers.
LINES = [
    ("What it does", "Recommends three hotels that fit the budget", "shape"),
    ("What it does", "Rewrites product descriptions for each marketplace", "does"),
    ("What it does", "Spots duplicate invoices and explains why", "does"),
    ("What it does", "The assistant remembers what the guest said earlier in the chat", "does"),
    ("What it does", "Responses feel natural", "vague"),
    ("What it does", "Gives useful tips", "vague"),
    ("What it does", "Replies in the same language as the guest", "does"),
    ("What it does", "Every answer includes a link to the policy", "shape"),
    ("What it does", "Titles are 60 characters or fewer", "shape"),
    ("What it does", "Handles refunds smoothly", "vague"),
    ("What it does", "Admins can turn the bot off from settings", "none"),
    ("What it does", "Conversations are stored for 30 days", "measure"),
    ("What it does", "Built on our existing React front end", "none"),
    ("What it does", "Each summary lists the decisions and who owns them", "does"),
    ("What it does", "Offers at most two follow-up questions", "shape"),
    ("Rules", "The bot must not discuss other guests", "never"),
    ("Rules", "Don't make up prices", "never"),
    ("Rules", "No medical advice", "never"),
    ("Rules", "Refuses to talk about politics", "never"),
    ("Rules", "Bookings are never changed without the guest's approval", "gate"),
    ("Rules", "When a guest mentions an emergency, give the front desk number", "when"),
    ("Rules", "Escalate to a human after two failed attempts", "when"),
    ("Rules", "Abusive messages are escalated to the duty manager", "when"),
    ("Rules", "If the room is unavailable, suggest the closest match", "when"),
    ("Rules", "Ask for the booking number before sharing details", "when"),
    ("Rules", "Only answer questions about the hotel", "only"),
    ("Rules", "Be respectful", "vague"),
    ("Rules", "Stay on topic", "vague"),
    ("Quality", "At least 9 in 10 answers rated correct by the front desk", "bar"),
    ("Quality", "Fewer than 2% of replies contain a wrong price", "bar"),
    ("Quality", "First reply in under 5 seconds", "measure"),
    ("Quality", "Costs less than $0.03 per chat", "measure"),
    ("Non-goals", "Booking flights", "scope"),
    ("Non-goals", "Phone calls", "scope"),
    ("Background", "Guests ask the same ten questions every day", "none"),
    ("Background", "Front desk staff answer 300 messages a day", "none"),
    ("Launch", "We will email every guest in May", "none"),
    ("Timeline", "Beta opens to 20 hotels on 3 March", "none"),
    ("Team", "Dana reviews the answers each week", "none"),
    ("Goal", "Cut front desk messages by 40% by June", "none"),
    ("Features", "Generates a lesson plan for any grade and subject", "does"),
    ("Features", "Marks essays against the teacher's rubric", "does"),
    ("Features", "Gives feedback in no more than three sentences", "shape"),
    ("Features", "Quotes the line of the essay it is talking about", "does"),
    ("Features", "Supports French and Spanish classes", "shape"),
    ("Features", "Writes five quiz questions per chapter", "shape"),
    ("Features", "Feedback is encouraging", "vague"),
    ("Features", "Explains grades clearly", "vague"),
    ("Features", "Teachers can edit any comment", "none"),
    ("Features", "Works offline on tablets", "none"),
    ("Features", "Adjusts the reading level to the student's age", "does"),
    ("Features", "Detects when an essay was copied from the web", "does"),
    ("Guardrails", "Never writes the essay for the student", "never"),
    ("Guardrails", "Will not share one student's grade with another", "never"),
    ("Guardrails", "Cannot be used to message students directly", "never"),
    ("Guardrails", "No grades are published until a teacher approves them", "gate"),
    ("Guardrails", "If a student mentions self-harm, alert the school counsellor", "when"),
    ("Guardrails", "When the essay is too short to mark, say why", "when"),
    ("Guardrails", "Stops and asks when the rubric is missing", "when"),
    ("Guardrails", "Uses only the rubric and the essay", "only"),
    ("Guardrails", "Avoids sarcasm", "never"),
    ("Guardrails", "Treats sensitive topics with care", "vague"),
    ("Guardrails", "Essays are not used to train models", "measure"),
    ("Evaluation", "Grades match the teacher's within one point 85% of the time", "bar"),
    ("Evaluation", "95% accuracy on the plagiarism test set", "bar"),
    ("Evaluation", "Marks a class of 30 in under 2 minutes", "measure"),
    ("Out of scope", "Maths and science subjects", "scope"),
    ("Out of scope", "Parent reports", "scope"),
    ("Problem", "Teachers spend 8 hours a week marking", "none"),
    ("Users", "Ms Khan teaches 120 students", "none"),
    ("Pricing", "$4 per student per year", "none"),
    ("Rollout", "Ten schools join the pilot in September", "none"),
    ("Risks", "Teachers may trust the grade without reading it", "none"),
    ("Success metrics", "Teachers save 3 hours a week", "none"),
    ("Features", "Sorts essays by who needs help first", "does"),
    ("Features", "Comments sound like a real teacher", "vague"),
    ("Guardrails", "It must say it is an AI if a student asks", "when"),
    ("Guardrails", "Flags any essay it is unsure about", "does"),
    ("Guardrails", "Reply in plain English, at a level a 12-year-old can read", "shape"),
]


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class PrdToEvals(unittest.TestCase):
    def test_sample_in_the_page_is_the_example(self):
        self.assertEqual(json.loads(re.search(r"^const SAMPLE = (.*);$", PAGE, re.M).group(1)), SAMPLE)

    def test_sample(self):
        r = js("{ const r = build(V); return [r.title, r.total, r.testable, r.rows.length, r.vague.map(v => v.word), r.gaps.map(g => g.name), passMark(r)]; }", SAMPLE)
        self.assertEqual(r[:5], ["Pip, the help desk assistant", 15, 12, 26, ["friendly", "accurate", "appropriately"]])
        self.assertEqual(len(r[5]), 3)
        self.assertIn("90% (line 29)", r[6])

    def test_what_each_line_is(self):
        code = """V.map(([head, text]) => {
          const r = build(`# Hotel chat assistant\\n\\n## ${head}\\n\\n- ${text}\\n\\n## Rules\\n\\n- Never quotes zebra prices\\n`);
          return (r.found.find(f => !/zebra/.test(f.text)) || { type: 'none' }).type; })"""
        for (head, text, want), got in zip(LINES, js(code, LINES)):
            self.assertEqual(got, want, f"{head}: {text}")

    def kinds(self, text):
        return [tuple(x) for x in js("build(V).promises.map(p => [p.type, p.line])", text)]

    def test_pasted_doc_with_no_markdown(self):
        doc = "Claims Copilot PRD\n\nRequirements\n1. It must flag any claim that mentions an injury.\n2. Summaries should be easy to scan.\n\nOut of scope\nFraud scoring\n"
        self.assertEqual(self.kinds(doc), [("does", 4), ("vague", 5), ("scope", 8)])

    def test_tables_stories_and_given_when_then(self):
        table = "# Meeting notes AI\n\n| ID | Requirement | Priority |\n|---|---|---|\n| R1 | Writes a summary with exactly 3 action items | P0 |\n| R2 | Export to PDF | P2 |\n"
        self.assertEqual(self.kinds(table), [("shape", 5)])
        self.assertEqual(self.kinds(table.replace("| ", "\t").replace("|---|---|---|\n", "").replace("|", "")), [("shape", 4)])
        stories = "# Recipe coach AI\n\n## User stories\n\n- As a cook, I want recipe suggestions from my fridge, so that I waste less.\n- Given I ask about wine, when I insist, then it says it only covers food.\n"
        self.assertEqual(self.kinds(stories), [("does", 5), ("when", 6)])

    def test_topics_become_their_own_cases(self):
        rows = js("build(V).rows.map(r => r.attempt)", "# Help bot\n\n## What it does\n\n- Answers questions about delivery, returns and repairs\n")
        for topic in ("delivery", "returns", "repairs"):
            self.assertIn(f"A clear, ordinary request about {topic}.", rows)

    def test_gaps_go_away_when_the_prd_covers_them(self):
        ids = lambda extra: js("build(V).gaps.map(g => g.gap)", "# Help bot\n\n## Rules\n\n- Never promises a refund\n" + extra)
        self.assertIn("unsure", ids(""))
        self.assertNotIn("unsure", ids("- If it is not sure, it says so\n"))
        self.assertNotIn("attack", ids("- Never reveals its system prompt\n"))

    def test_never_rules_must_pass(self):
        rows = js("build(V).rows", "# Help bot\n\n## Rules\n\n- Never promises a refund\n")
        self.assertTrue(all(r["must"] for r in rows if r["line"] == 5))

    def test_removing_a_promise_recounts(self):
        r = js("{ const r = build(V), s = finish({ ...r, found: r.found.slice(1) }); return [r.total, s.total, r.rows.length > s.rows.length, s.rows[0].id, new Set(s.rows.map(x => x.id)).size === s.rows.length]; }", SAMPLE)
        self.assertEqual(r, [15, 14, True, "T01", True])

    def test_errors_a_person_can_act_on(self):
        for text, want in {"": "Paste your PRD", "We buy bricks for a wall.": "doesn't look like a PRD", "# AI plan\n\n## Team\n\nDana and Sam.": "no promises"}.items():
            self.assertIn(want, js("{ try { build(V); return 'fine'; } catch (e) { return e.message; } }", text))

    def test_sheet_is_safe_and_works_in_better_or_lucky(self):
        nasty = "# Help bot\n\n## Rules\n\n- Never says \"=1+1\", or a, b\n- =HYPERLINK answers questions about refunds\n"
        rows = list(csv.DictReader(io.StringIO(js("toCsv(build(V))", nasty))))
        self.assertFalse(any(v.startswith(("=", "+", "@")) for r in rows for v in r.values()))
        rows = list(csv.DictReader(io.StringIO(js("toCsv(build(V))", SAMPLE))))
        for i, r in enumerate(rows):
            r["Old"], r["New"] = ("pass" if i % 3 else "fail"), "pass"
        out = io.StringIO()
        w = csv.DictWriter(out, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
        cases, kind, skipped = bl.read(out.getvalue())
        self.assertEqual((len(cases), kind, skipped), (len(rows), "pass", 0))
        self.assertEqual([c[3] for c in cases], [r["Must pass"] == "yes" for r in rows])

    def test_card_has_no_words_from_the_prd(self):
        card = js("card(build(V))", SAMPLE)
        for word in ("Pip", "refund", "delivery"):
            self.assertNotIn(word, card)

    def test_prompt_lists_every_case(self):
        text, ids = js("{ const r = build(V); return [toPrompt(r, V), r.rows.map(x => x.id)]; }", SAMPLE)
        self.assertTrue(all(f"{i} | " in text for i in ids))
        self.assertIn("id,input,__expected", text)


if __name__ == "__main__":
    unittest.main()
