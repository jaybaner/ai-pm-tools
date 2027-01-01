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


CASES = [  # who Pays, pRice, Today, Cost, Evidence, then Reach, adoption Number, Tactic
    ("PR--- ---","Clinics pay us $49 a month."),
    ("PR--- ---","We charge hospitals AED 500 per seat."),
    ("----- ---","Who pays: TBD\nPrice: ?"),
    ("----- ---","Who pays?\n\nPricing\n\nTimeline\nMay"),
    ("PR--- ---","Who pays?\nClinic owners\n\nPricing\n$49 a month\n\nTimeline\nMay"),
    ("----- ---","## Non-goals\n- Charging users $5\n- A referral programme by email"),
    ("----- ---","We don't know who pays or how much it costs to build yet."),
    ("----- ---","Nobody has decided the price. There is no evidence yet."),
    ("----- ---","Users can pay invoices by card in the app. Customers see the amount due."),
    ("----- ---","The user pays attention to the banner."),
    ("---C- ---","It costs $60,000 to build and $400 a month to run."),
    ("----- ---","It costs $60,000 to build."),
    ("---C- ---","Two engineers for six weeks. Hosting is about $200 a month."),
    ("----- ---","We interviewed 8 nurses."),
    ("----E ---","We interviewed 8 nurses and 6 want it."),
    ("P---- ---","Who pays: clinic owners"),
    ("----E ---","40 clinics are on the waitlist."),
    ("----- ---","We will interview 8 nurses."),
    ("----E ---","7 of 10 shops said yes."),
    ("----- ---","Evidence: none yet"),
    ("----- ---","Is there evidence? We have not asked anyone."),
    ("--T-- ---","Nurses currently track this in a spreadsheet."),
    ("-R--- ---","It is included in the Pro plan."),
    ("-R--- ---","Free for everyone."),
    ("-R--- ---","We take a 5% commission."),
    ("P---- ---","The tool is funded by the operations budget."),
    ("----- R--","We announce it in the newsletter."),
    ("----- -N-","Good looks like 30% weekly active usage."),
    ("----- --T","New users get a product tour."),
    ("----- RNT","GTM\nIn-app banner and email\nTarget: 40% of users try it in month one\nFree trial for 14 days"),
    ("----- ---","## Launch plan\nTBD"),
    ("PRTCE RNT","| Topic | Answer |\n|---|---|\n| Who pays | Clinic owner |\n| Price | $49 a month |\n| Used today | Existing tools and paper |\n| Cost to build | 3 engineers, 2 months |\n| Cost to run | $300 a month |\n| Evidence | 9 of 12 clinics asked for it |\n| Launch channel | Email |\n| Adoption | 30% of clinics |\n| Start | Free trial |"),
    ("PRT-- ---","Who pays\tClinic owner\nPrice\t$49 a month\nAlternatives\tPaper, rival apps"),
    ("----- ---","| Who pays | Price |\n|---|---|\n| TBD | TBD |"),
    ("----- ---","## Problem\nOnboarding takes too long. Users drop off at KYC.\n## Solution\nAn onboarding flow."),
    ("PR--- ---","We will sell it to banks at a price of 20,000 dirhams a year."),
    ("-R--- ---","The fee is £3 per order."),
    ("----- ---","Open questions\nWho pays: banks\nPrice: $4\n"),
    ("PR--- ---","Shops would pay $29 per month."),
    ("----- ---","The model runs on our servers. Build starts in May."),
]

PROOF = """In a survey of 210 clinic managers, 64% said they would switch.
Five customers have pre-paid for the first year.
Three design partners signed contracts in November.
We ran a fake-door test: 11% of visitors clicked Buy.
It is the most requested feature in our support queue, with 340 votes.
Sales lost 14 deals last quarter because we did not have this.
18 of 25 interviewees already pay for a rival tool.
We put up a landing page and 420 people joined the waiting list.
Two banks have signed a letter of intent.
Churned customers named this as their main reason for leaving (31%).
Beta users came back 4 days a week.
We spoke to 15 riders and 11 offered to pay on the spot.
Demand: 1,200 people signed up in the first week.
Our pilot with 3 hospitals renewed.
Customers ask for this on 1 in 4 sales calls.
Ten shops put down a $50 deposit.
Our concierge test had 9 paying customers.
Users hacked together their own version in spreadsheets, and 40 teams share it.
Evidence: 12 customer interviews, 9 would buy.
6 out of 8 testers chose it over the tool they use now.
Of the 30 dentists we called, 21 asked when they could have it.
Half of our trial users upgraded within a week.
We sold 60 annual plans before writing any code.
Four of the six hotels in the trial extended it.
Support logged 212 tickets about this in Q3.
Our Kickstarter raised $82,000 from 900 backers.
45% of visitors to the test page left their email.
A competitor has 20,000 paying users for the same job.
Interviews: 14 finance leads, 10 had tried to build it themselves.
We showed a prototype to 9 drivers and 7 wanted to keep it.
Retention in the beta was 62% after eight weeks.
27 schools applied for 5 pilot places.
Seven clients agreed to pay AED 2,000 each for early access.
Evidence: 31 of 50 parents said they would pay at least $5.
Since October, 17 landlords have emailed us asking for this.
Our waitlist has 1,340 names.
We phoned 20 pharmacies; 13 agreed to a paid trial.
In the January test, 9% of free users upgraded when they saw the price.
Nine nurses described the same workaround in interviews.
Two airports signed a contract worth AED 400,000.
Exit survey: 38% of people who cancelled named missing exports.
68 teams turned the beta on and 51 were still using it a month later.
We demoed it to 11 head teachers and 8 booked a second meeting.
Our biggest client renewed because we promised it, and 6 others asked about it.
Students queued for 40 minutes to try the prototype.
We interviewed 22 tenants. 16 said they would pay for faster repairs.
In the past year 73 customers emailed support about missing exports.
Six dealerships have paid for a six-month pilot.
Of 40 parents surveyed, 29 would buy it at $6.
The prototype had 310 sign-ups in four days.
Three hospitals wrote to us asking for it.
52% of trial users came back the next day.
Our top 5 accounts all named it in their renewal calls.
We sold it by hand to 7 cafes at $40 a month.
Win/loss calls: 9 of 21 lost deals cited this gap.
More than 2,000 people voted for it on the public roadmap.
Eleven drivers tried it for a week and ten kept it.
Poor expense tracking: 82% want better spending insights""".splitlines()
NOT_PROOF = [
    "We believe shops will love this.",
    "Everyone we know wants this.",
    "Customers want faster replies.",
    "The market is worth $4 billion.",
    "Our CEO thinks customers will pay for this.",
    "We plan to survey 50 users after launch.",
    "We will run a pilot with 3 hospitals in May.",
    "There is strong demand for AI tools.",
    "Users have asked for nothing like this.",
    "No customers have asked for this.",
    "We have not interviewed anyone who would pay.",
    "Evidence: gut feel",
    "Evidence: we think people want it.",
    "Nobody in the survey said they would pay.",
    "0 of 12 owners said they would pay.",
    "Gartner says AI spending will reach $300 billion.",
    "Competitors charge $20, so people must want it.",
    "Obviously people will buy it.",
    "Feedback has been positive.",
    "After launch we ask 20 users if they want to keep it.",
    "Users can request a refund and get a yes or no in 2 minutes.",
    "Customers signed up for an account see a dashboard.",
    "The survey feature lets users say what they want.",
    "Prove demand: interview 10 owners and ask if they would pay.",
    "Assumption: 30% of shops would buy it.",
    "Up to 500 users can join each workspace.",
    "We expect 40% of users to want this.",
    "The team interviewed 3 vendors for hosting.",
    "Users need 2 clicks to pay.",
    "12 stakeholders reviewed this document.",
    "Every one of our 9 managers loves the idea.",
    "Target: 200 sign-ups in month one.",
    "The pilot starts with 20 users in June.",
    "Customers pay $29 a month.",
    "The button is shown to users who signed up in the last 30 days.",
    "The market grows 12% a year.",
    "Two engineers asked for more time.",
    "People will switch because it is 3 times faster.",
    "Only 1 of 15 people wanted it.",
    "Send a survey to 100 users and see if they want it.",
    "The dashboard shows 10 saved reports.",
    "Cut churn from 8% to 5% by June.",
    "We spoke to legal and 2 issues were raised.",
    "Every shop needs this.",
    "We fixed 42 bugs last quarter.",
    "Analysts put the market at 90 million people.",
    "Interview at least 10 patients before we build.",
    "If 30% of users click it, we keep it.",
    "The form has 6 fields and takes 2 minutes.",
    "Three squads will share the work.",
    "We assume half of them would switch.",
    "Early feedback was great.",
    "Customers said they love our brand.",
    "Only 2 of 40 people clicked.",
    "Tiers: 5 users free, 20 users $49.",
    "Users upload up to 10 files.",
    "We are confident that customers will pay.",
    "The team agreed on 3 milestones.",
    "This will save each agent 2 hours a day.",
    "60% of tickets are about delivery.",
    "Our goal is for 500 shops to sign up.",
    "We talked about 4 options.",
    "Customers deserve better.",
    "The CEO asked for this twice.",
    "Launch to 10% of users, then 50%.",
    "We will know it works if 7 of 10 users finish.",
    "Research shows that people like saving time.",
    "The price was raised to $12.",
    "None of the 14 clinics we called wanted it.",
    "### 5.4 Analytics\nAsk for the numbers.",
    "- [Cite research (8 of 10 users said they would pay)]",
]

CHOSEN = [
    "We chose this over faster refunds and a loyalty scheme.",
    "We picked the returns problem ahead of search.",
    "This was chosen over two other requests from sales.",
    "We ranked 14 problems by cost, and this came first.",
    "Problems we considered: refunds, search, sign-up.",
    "## Why this problem\n\nIt costs more support time than the next three put together.",
    "Why this first?\nRefunds can wait until April\n\nTimeline\nMay",
    "We parked the mobile app to do this.",
    "| Topic | Answer |\n|---|---|\n| Why this problem | It beats refunds on cost |",
]
NOT_CHOSEN = [
    "We chose Postgres over MySQL.",
    "6 of 8 testers chose it over the tool they use now.",
    "## Why this problem\n\nTBD",
    "We have not compared this with other problems.",
    "We did not consider any alternatives.",
    "## Non-goals\n- We parked the mobile app",
    "Problems we considered: none",
    "The user picks an option from a list instead of typing.",
    "People move over from a rival tool.",
    "| Feature | RICE score |\n|---|---|\n| Bill pay | 127 |",
    "## Problem\nAgents answer the same question all day.",
]


class WouldAnyoneWantIt(unittest.TestCase):
    def test_what_counts(self):
        for want, text in CASES:
            said = [(i, pr.re.sub(pr.NEGATED, " ", t, flags=pr.re.I), t) for i, t in pr.facts(pr.Spec(text).lines)]
            marks = lambda letters, found: "".join(c if i else "-" for c, i in zip(letters, found))
            self.assertEqual(marks("PRTCE", pr.business(said)[1]) + " " + marks("RNT", pr.adoption(said)[1]), want, text)

    def test_evidence(self):
        proof = lambda text: any(pr.is_evidence(t) for _, t in pr.facts(pr.Spec(text).lines))
        for text in PROOF:
            self.assertTrue(proof(text), text)
        for text in NOT_PROOF:
            self.assertFalse(proof(text), text)

    def test_what_it_was_chosen_over(self):
        for text in CHOSEN:
            self.assertNotIn("choice", ids(text), text)
        for text in NOT_CHOSEN:
            self.assertIn("choice", ids(text), text)

    def test_grade_is_capped_without_a_business_case(self):
        bare = pr.re.sub(r"## Business case.*?(?=## Non-goals)", "", AFTER, flags=pr.re.S)
        self.assertEqual(pr.review(bare)["grade"], "C")
        self.assertEqual(pr.review(pr.re.sub(r"- Evidence:.*\n", "", AFTER))["grade"], "B")


if __name__ == "__main__":
    unittest.main()
