"""Backlog Funeral lives in its web page. This runs the page's own rules in Node."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "docs/backlog-funeral/index.html").read_text(encoding="utf-8")
ENGINE = re.search(r'<script id="engine">(.*?)</script>', PAGE, re.S).group(1)
NOW = "Date.UTC(2027, 0, 1)"


def js(code):
    """Runs code after the engine and returns what it evaluates to. T(text) reads and reviews an export."""
    helper = f"""
    const T = (text, days = 180) => {{ const d = read(text); return {{ ...d, ...review(d.tickets, {{ days, now: {NOW} }}) }}; }};
    const E = text => {{ try {{ read(text); return null; }} catch (e) {{ return e.message; }} }};
    const D = (v, dmy) => {{ const t = when(v, dmy); return t === null ? null : new Date(t).toISOString().slice(0, 10); }};
    console.log(JSON.stringify((() => {code})()));"""
    done = subprocess.run(["node", "-"], input=ENGINE + helper, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


def one(title, touched="2025-01-01", status="To Do", priority="Medium", owner="Sam", key="A-1"):
    return f'Key,Summary,Status,Priority,Assignee,Created,Updated\n{key},"{title}",{status},{priority},{owner},2024-12-01,{touched}'


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class BacklogFuneral(unittest.TestCase):
    def cause(self, *a, **k):
        r = js(f"T({json.dumps(one(*a, **k))})")
        return (r["bury"] + r["look"])[0]["cause"] if r["dead"] else None

    def test_dates(self):
        for text, want in {
            "2025-03-12": "2025-03-12", "2025-03-12T09:14:00.000+0400": "2025-03-12", "2025/3/2 10:00": "2025-03-02",
            "12/Mar/25 9:14 AM": "2025-03-12", "12-Mar-2025": "2025-03-12", "12 March 2025": "2025-03-12",
            "Mar 12, 2025": "2025-03-12", "Wed, 12 Mar 2025": "2025-03-12", "March 1st, 2025": "2025-03-01",
            "31/02/2025": None, "soon": None, "": None, "2025-13-01": None,
        }.items():
            self.assertEqual(js(f"D({json.dumps(text)}, true)"), want, text)
        self.assertEqual(js('[D("03/04/2025", true), D("03/04/2025", false)]'), ["2025-04-03", "2025-03-04"])

    def test_day_or_month_first_is_read_from_the_whole_column(self):
        self.assertEqual(js('[dayFirst(["03/04/25", "25/04/25"]), dayFirst(["03/04/25", "04/25/25"]), dayFirst(["03/04/25"]), dayFirst(["2025-01-01"])]'),
                         [True, False, None, False])

    def test_who_is_dead(self):
        self.assertIsNone(self.cause("Fix the map", touched="2026-12-20"))
        self.assertIsNone(self.cause("Fix the map", touched="2026-07-10"))  # 175 days
        self.assertEqual(self.cause("Fix the map", touched="2026-07-04"), "age")  # 181 days
        self.assertEqual(self.cause("Fix the map", touched="2026-11-20", status="In Progress"), "stuck")
        self.assertIsNone(self.cause("Fix the map", touched="2026-12-20", status="In Progress"))

    def test_causes(self):
        for want, title in {"quick": "Quick win: reorder tabs", "dark": "Dark mode", "ai": "Add AI to search", "rewrite": "Checkout v2",
                            "discuss": "Spike: try maps", "vip": "CEO wants a globe", "vague": "Misc", "age": "Show the delivery slot"}.items():
            self.assertEqual(self.cause(title), want, title)
        self.assertEqual(self.cause("Show the delivery slot", owner=""), "alone")
        self.assertEqual(self.cause("Show the delivery slot", owner="Unassigned"), "alone")
        self.assertEqual(self.cause("Update the email footer"), "age")  # "email" must not count as AI

    def test_no_owner_column_is_not_no_owner(self):
        self.assertEqual(js('T("Title,Updated\\nShow the delivery slot,2024-01-01").bury[0].cause'), "age")

    def test_risky_and_urgent_tickets_are_never_in_the_bury_list(self):
        for row in (one("Password reset leaks the email"), one("Refund fails"), one("Slow page", priority="High"), one("Slow page", priority="P1"),
                    one("Slow page", priority="1 - Critical"), one("Slow page", status="In Progress")):
            r = js(f"T({json.dumps(row)})")
            self.assertEqual((len(r["bury"]), len(r["look"])), (0, 1), row)
        self.assertEqual(js(f"T({json.dumps(one('Slow page', priority='0'))}).bury.length"), 1)

    def test_twins(self):
        text = "Key,Title,Updated\nA-1,Export the basket to PDF,2024-01-01\nA-2,Export basket to a PDF,2026-12-01\nA-3,Export the order history,2024-01-01"
        r = js(f"T({json.dumps(text)})")
        self.assertEqual({t["key"]: t["cause"] for t in r["bury"]}, {"A-1": "twin", "A-3": "age"})
        same = "Key,Title,Updated\nA-1,Export basket PDF,2024-01-01\nA-2,Export basket PDF,2024-01-01"
        self.assertEqual(sorted(t["cause"] for t in js(f"T({json.dumps(same)})")["bury"]), ["age", "twin"])  # one of the pair is kept as the original

    def test_closed_tickets_are_left_out(self):
        text = "Key,Title,Status,Resolution,Updated\nA-1,One thing,Done,,2024-01-01\nA-2,Two things,To Do,Won't Do,2024-01-01\nA-3,Red things,To Do,Unresolved,2024-01-01"
        r = js(f"T({json.dumps(text)})")
        self.assertEqual((r["closed"], r["total"], r["dead"]), (2, 1, 1))

    def test_messy_exports(self):
        jira = 'Summary,Issue id,Issue key,Status,Assignee,Created,Updated,Labels,Labels,Description\r\n"Say ""hi"", then leave",10001,SHOP-1,To Do,,12/Mar/24 9:14 AM,13/Mar/24 9:14 AM,web,gdpr,"Line one\r\nline, two"\r\n'
        r = js(f"T({json.dumps(chr(0xFEFF) + jira)})")
        self.assertEqual((r["total"], r["look"][0]["key"], r["look"][0]["title"]), (1, "SHOP-1", 'Say "hi", then leave'))
        self.assertEqual(js('T("Title\\tUpdated\\nOne thing\\t2024-01-01").dead'), 1)
        self.assertEqual(js('T("Title;Updated\\nOne, two and three;2024-01-01").bury[0].title'), "One, two and three")
        gh = [{"number": 7, "title": "Map is blank", "assignees": [], "labels": [{"name": "bug"}], "createdAt": "2024-01-01T00:00:00Z", "updatedAt": "2024-02-01T00:00:00Z"}]
        self.assertEqual(js(f"T({json.dumps(json.dumps(gh))}).bury[0].cause"), "alone")

    def test_errors_say_what_to_do(self):
        self.assertIn("Paste your export", js('E("  ")'))
        self.assertIn("title column", js('E("a,b\\n1,2")'))
        self.assertIn("Updated or Created", js('E("Title,Status\\nx,y")'))
        self.assertIn("no tickets", js('E("Title,Updated")'))
        self.assertIn("read the dates", js('E("Title,Updated\\nOne thing,soon")'))
        self.assertIn("already closed", js('E("Title,Status,Updated\\nOne thing,Done,2024-01-01")'))
        self.assertIn("JSON", js('E("[{")'))

    def test_percent_never_lies_at_the_edges(self):
        self.assertEqual(js("[percent(0, 9), percent(1, 900), percent(899, 900), percent(9, 9), percent(1, 2), percent(0, 0)]"), [0, 1, 99, 100, 50, 0])

    def test_jira_search_and_plain_list(self):
        self.assertEqual(js('search([{key: "AB-1"}, {key: "AB-2"}])'), "key in (AB-1, AB-2)")
        self.assertEqual(js('search([{key: "#7", title: "Map"}])'), "#7 Map")

    def test_download_is_safe_to_open_in_a_spreadsheet(self):
        row = one("=HYPERLINK(1)").replace('"=', '"=')
        self.assertIn('"\'=HYPERLINK(1)"', js(f"toCsv(T({json.dumps(row)}))"))

    def test_card_has_no_ticket_titles_and_is_valid(self):
        import xml.dom.minidom
        for dead, total in ((0, 5), (1, 500), (12, 24), (499, 500), (5, 5)):
            rows = "\n".join(f"S-{i},Secret plan {i}x,{'2024-01-01' if i < dead else '2026-12-30'}" for i in range(total))
            svg = js(f"card(T({json.dumps('Key,Title,Updated' + chr(10) + rows)}), '<b>&me')")
            xml.dom.minidom.parseString(svg)
            self.assertNotIn("Secret", svg)
            stones, flowers = svg.count(">RIP<"), svg.count('fill="#ffd24a"')
            self.assertEqual(stones + flowers, 24)
            self.assertEqual((stones > 0, flowers > 0), (dead > 0, dead < total))

    def test_big_backlog_is_quick(self):
        self.assertEqual(js("""{ const rows = ['Key,Title,Updated'];
            for (let i = 0; i < 3000; i++) rows.push(`B-${i},Customer export page number ${i} shows an error,2024-01-0${1 + i % 9}`);
            const t = Date.now(), r = T(rows.join('\\n')); return [r.dead, Date.now() - t < 20000]; }"""), [3000, True])


if __name__ == "__main__":
    unittest.main()
