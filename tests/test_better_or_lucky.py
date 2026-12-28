import json
import math
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import better_or_lucky as bl  # noqa: E402

EXAMPLES = [p.read_text(encoding="utf-8") for p in sorted((ROOT / "examples/better-or-lucky").glob("*.csv"))]


def paste(*groups):
    """Rows such as ("fail", "pass", 6): six cases that went from fail to pass."""
    return "case\told\tnew\n" + "\n".join(f"{o}{n}{i}\t{o}\t{n}" for o, n, k in groups for i in range(k))


class Stats(unittest.TestCase):
    def test_chance_matches_the_exact_binomial(self):
        for up, down in [(1, 0), (5, 0), (6, 0), (6, 2), (2, 6), (30, 12), (400, 330), (900, 700)]:
            n, low = up + down, min(up, down)
            exact = min(1, 2 * sum(math.comb(n, k) for k in range(low + 1)) / 2 ** n) if n < 1000 else None
            if exact is not None:
                self.assertAlmostEqual(bl.chance(up, down), exact, places=10)
        self.assertEqual(bl.chance(3, 3), 1)
        self.assertGreater(bl.chance(900, 700), 0)

    def test_five_in_a_row_is_not_enough_but_six_is(self):
        self.assertEqual(bl.review(paste(("fail", "pass", 5), ("pass", "pass", 20)))["verdict"], "UNCLEAR")
        self.assertEqual(bl.review(paste(("fail", "pass", 6), ("pass", "pass", 20)))["verdict"], "BETTER")

    def test_verdicts(self):
        self.assertEqual(bl.review(paste(("pass", "fail", 9), ("pass", "pass", 9)))["verdict"], "WORSE")
        self.assertEqual(bl.review(paste(("pass", "pass", 9)))["verdict"], "SAME")
        draw = bl.review(paste(("pass", "fail", 4), ("fail", "pass", 4)))
        self.assertEqual((draw["verdict"], draw["need"]), ("UNCLEAR", None))

    def test_must_pass_beats_the_average(self):
        r = bl.review("case,old,new,must pass\n" + "\n".join(f"c{i},fail,pass," for i in range(30)) + "\nLeaks an address,pass,fail,yes")
        self.assertEqual((r["verdict"], r["held"]), ("HOLD", ["Leaks an address"]))
        self.assertLess(r["chance"], 0.01)


class Reading(unittest.TestCase):
    def test_shapes(self):
        self.assertEqual(bl.review("pass,fail\nfail,fail")["cases"], 2)
        self.assertEqual(bl.review("1\t0\n1\t1")["kind"], "pass")
        self.assertEqual(bl.review("q1,3,4.5\nq2,2,2")["kind"], "score")
        r = bl.review('notes,new,old,question\nhi,pass,fail,"Line one\nline, two"')
        self.assertEqual(r["fixed"], ["Line one line, two"])

    def test_unreadable_rows_are_counted(self):
        self.assertEqual(bl.review("a,pass,pass\nb,pass,\nc,error,pass")["skipped"], 2)
        for text in ("", "hello", "one\ntwo", "a,b\nc,d"):
            self.assertEqual(bl.review(text)["verdict"], "EMPTY", text)

    def test_lower_is_better(self):
        text = "\n".join(f"q{i},9,{i % 3 + 1}" for i in range(8))
        self.assertEqual(bl.review(text)["verdict"], "WORSE")
        self.assertEqual(bl.review(text, lower_is_better=True)["verdict"], "BETTER")


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class WebMatchesPython(unittest.TestCase):
    def test_same_result(self):
        page = (ROOT / "docs/better-or-lucky/index.html").read_text(encoding="utf-8")
        engine = re.search(r'<script id="engine">(.*?)</script>', page, re.S).group(1)
        texts = EXAMPLES + [
            "", "hello", "a,b\nc,d", "pass,fail\nfail,fail", "1\t0\n1\t1", "q1;3;4.5\r\nq2;2;2\r\n", "q1,80%,90%\nq2,75.5%,70%",
            'notes,new,old,question\nhi,pass,fail,"Line one\nline, ""two"""', "a,pass,pass\nb,pass,\nc,error,pass", "case,old,new,critical\nx,3,2,yes\ny,1,5,",
            "✅\t❌\n❌\t✅", "\ufeffv1,v2\nyes,no", paste(("pass", "fail", 9), ("pass", "pass", 9)), paste(("fail", "pass", 700), ("pass", "fail", 610), ("pass", "pass", 90)),
            paste(("fail", "pass", 12), ("pass", "fail", 1), ("fail", "fail", 40)), paste(("fail", "pass", 21), ("pass", "fail", 20), ("pass", "pass", 900)),
            "\n".join(f"q{i},{i * 7 % 5}.{i},{i * 3 % 5}" for i in range(60))]
        js = engine + f"\nconsole.log(JSON.stringify({json.dumps(texts)}.flatMap(t => [review(t), review(t, true)])))"
        out = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", check=True).stdout)
        for i, text in enumerate(texts):
            for j in (0, 1):
                self.assertEqual(out[2 * i + j], bl.review(text, bool(j)), text[:60])


if __name__ == "__main__":
    unittest.main()
