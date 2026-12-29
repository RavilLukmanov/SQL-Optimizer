"""Independent review regressions: plan counters and unquoted Oracle identifiers."""
import math
import re
import unittest
from pathlib import Path

from optimizer.server import dispatch
from optimizer.verify import RESERVED_NAMES, script
from optimizer.xplan import EXAMPLE, number

class PlanCounters(unittest.TestCase):
    def test_metric_units_and_boundaries(self):
        for suffix, scale in zip("KMGTPE", range(1, 7)):
            for spelling in (suffix, suffix.lower(), " "+suffix):
                for mantissa in ("0", "1", "10", "2.125"):
                    with self.subTest(suffix=spelling, mantissa=mantissa):
                        self.assertEqual(number(mantissa+spelling), float(mantissa)*1000**scale)
        self.assertEqual(number("42"),42)
        self.assertEqual(number("1.5"),1.5)
        self.assertEqual(number("1\tM"),1e6)
        self.assertEqual(number("42 "),42)
        self.assertTrue(math.isfinite(number("9"*20+"E")))
        self.assertEqual(number("0E"),0)

    def test_large_delta_not_erased_by_float_rounding(self):
        plan=EXAMPLE.replace("|      60 |","| 1000000000000000000 |")
        for a,b,expected in (
            ("1000000000000000000","1000000000000000001",1),
            ("1000000000000000001","1000000000000000000",-1),
            ("1E","1000000000000000001",1),
        ):
            left=plan.replace("1000000000000000000",a)
            right=plan.replace("1000000000000000000",b)
            pair=dispatch("/plans",{"before":left,"after":right})
            self.assertNotIn("error",pair)
            self.assertTrue(all(x["buffer_delta"]==expected for x in pair["nodes"] if x["match"]=="paired"))
            self.assertTrue(any(x["match"]=="paired" for x in pair["nodes"]))

    def test_bad_metrics(self):
        for malformed in ("","-1T","+1T","1TT","1Q","1e3","1,5T","1.T",".1T",
                          "123456789012345678901E","1 T x","１T"):
            with self.subTest(malformed=malformed):
                self.assertIsNone(number(malformed))
        for malformed in ("1Q","1e3","123456789012345678901E"):
            plan=EXAMPLE.replace("|      5 |",f"| {malformed} |")
            self.assertIn("счётчик",dispatch("/plan",{"plan":plan,"schema":""})["error"])

    def test_large_metrics_at_entrypoints(self):
        plan=EXAMPLE.replace("|      5 |","|    10T |").replace("|    400 |","|     1P |").replace("|      60 |","|     2E |")
        parsed=dispatch("/plan",{"plan":plan,"schema":""})
        self.assertNotIn("error",parsed)
        n=parsed["nodes"][1]
        self.assertEqual((n["estimate"],n["actual"],n["buffers"]),("10T","1P","2E"))
        self.assertEqual(n["per_start"],5e14)
        self.assertTrue(all(math.isfinite(x) for x in (n["per_start"],number(n["estimate"]),number(n["buffers"]))))
        pair=dispatch("/plans",{"before":plan,"after":plan.replace("|     2E |","|     3E |")})
        self.assertNotIn("error",pair)
        # Pair comparison retains the compact values and computes a finite delta.
        paired=[p for p in pair["nodes"] if p["match"]=="paired"]
        self.assertTrue(paired)
        self.assertTrue(all(p["buffer_delta"]==1e18 for p in paired))

class ReservedWords(unittest.TestCase):
    def test_reserved_names_all_grammar_positions(self):
        for query in (
            "SELECT COMMENT FROM T","SELECT SIZE FROM T","SELECT ACCESS FROM T",
            "SELECT ID FROM ACCESS","SELECT ID FROM COMMENT.T",
            "SELECT ID FROM T WHERE SIZE=1","SELECT ID FROM T WHERE TRUNC(COMMENT)=DATE '2024-01-01'",
            "SELECT ID,ACCESS FROM T ORDER BY ID,ACCESS FETCH FIRST 3 ROWS ONLY",
            "SELECT A.COMMENT,B.X FROM T A INNER JOIN R B ON A.ID=B.ID",
            "SELECT A.ID FROM T A INNER JOIN R B ON A.SIZE=B.ID",
            "SELECT A.ID FROM T A INNER JOIN R B ON A.ID=B.ID WHERE B.ACCESS=1",
            "SELECT ACCESS.ID FROM T ACCESS INNER JOIN R B ON ACCESS.ID=B.ID",
            "WITH SIZE AS (SELECT ID FROM T) SELECT SIZE.ID FROM SIZE",
            "WITH Q AS (SELECT COMMENT FROM T) SELECT Q.COMMENT FROM Q",
            "SELECT NULL FROM T","SELECT CURRENT_DATE FROM T","SELECT SQLMVP_N FROM T",
            'SELECT "COMMENT" FROM T','SELECT "comment" FROM T'):
            with self.subTest(query=query):
                r=dispatch("/verify",{"before":query,"after":query})
                self.assertNotIn("sql",r)
                self.assertIn("manual",r)
    def test_count_report_reserved(self):
        for q in (
            "SELECT T.SIZE AS K, COUNT(*) AS N FROM T T GROUP BY T.SIZE",
            "SELECT COUNT(*) AS ACCESS FROM T T",
            "SELECT COUNT(T.COMMENT) AS N FROM T T",
            "SELECT COUNT(*) AS N FROM T T WHERE T.SIZE=1",
        ):
            with self.subTest(q=q):
                r=dispatch("/verify",{"before":q,"after":q,"confirmed":"T"})
                self.assertNotIn("sql",r)
                self.assertIn("manual",r)

    def test_nonreserved_and_quoted_do_not_get_rewritten(self):
        q="SELECT COMMENT_ID, SIZE_KB, ACCESS_COUNT FROM APP.ORDERS WHERE SIZE_KB=5"
        s=script(q,q)
        self.assertIn(q,s)
        self.assertNotIn('"COMMENT_ID"',s)
        for q in ("SELECT ID FROM T WHERE TRUNC(D)=DATE '2024-01-01'",
                  "SELECT A.ID,B.CODE FROM T A INNER JOIN R B ON A.ID=B.ID",
                  "WITH Q AS (SELECT ID FROM T) SELECT Q.ID FROM Q"):
            self.assertIn("DBMS_SQL.PARSE",script(q,q))

    def test_all_oracle_names_rejected_and_python_csharp_guard_consistent(self):
        cs=(Path(__file__).resolve().parents[1]/"windows"/"Program.cs").read_text(encoding="utf-8-sig")
        body=cs.split("ReservedNames = new HashSet<string>((",1)[1].split(").Split",1)[0]
        self.assertEqual(set(" ".join(re.findall(r'"([^"]+)"',body)).split()),RESERVED_NAMES)
        for name in RESERVED_NAMES:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    script(f"SELECT {name} FROM T",f"SELECT {name} FROM T")
