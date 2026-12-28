import unittest

from optimizer.analysis import analyze
from optimizer.catalog import QUERY, SAMPLE
from optimizer.xplan import EXAMPLE, parse_plan


class Analysis(unittest.TestCase):
    def test_leap_day(self):
        r = analyze(QUERY, schema=SAMPLE)
        a, b = r["alternatives"]
        self.assertIn("< DATE '2024-03-01'", a["sql"])
        self.assertIn(" = '42'", a["sql"])
        self.assertIn(" = 42", b["sql"])
        self.assertIn("индекс", r["findings"][0]["detail"])

    def test_guards(self):
        for sql in [QUERY.replace("29", "30"), QUERY.replace("2024-02-29", "9999-12-31"),
                    QUERY.replace("placed_at)", "placed_at,'MM')"), QUERY.replace("TRUNC", "pkg.TRUNC"),
                    QUERY.replace("TRUNC", "/*+ test */ TRUNC"), QUERY.replace("orders o", "orders o, orders b")]:
            self.assertFalse(analyze(sql.split("  AND")[0], schema=SAMPLE)["alternatives"])
        self.assertFalse(analyze(QUERY)["alternatives"])
        self.assertFalse(analyze(QUERY, schema={"orders":{"columns":{"placed_at":"TIMESTAMP"}}})["alternatives"])

    def test_notes(self):
        r = analyze("select distinct upper(a), upper(a) from t join u on t.i=u.i where exists(select 1 from v where v.k=t.k)")
        self.assertEqual(len(r["findings"]), 4)
        self.assertFalse(analyze("select * from orders o join customers c on c.id=o.customer_id", schema=SAMPLE)["findings"])

    def test_refuse(self):
        for sql in ["select", "drop table t", "copy t to 'out'", "select 1; select 2", "select * into t from a"]:
            r = analyze(sql)
            self.assertTrue(r["warning"], sql)
            self.assertEqual(r["source"], sql)
        self.assertTrue(analyze("select 1", "unknown")["warning"])
        for dialect in ("duckdb","postgres"):
            self.assertTrue(analyze("select distinct c from t",dialect)["findings"])
        with self.assertRaises(ValueError):
            analyze(QUERY, schema={"orders": {"indexes": ["foo"]}})

    def test_display(self):
        plan = parse_plan("""Plan hash value: 42
| Id | Operation | Name | Rows | Bytes | Cost (%CPU)| Time |
| 0  | SELECT STATEMENT | | 10K | 220K | 12 (0) | 00:00:01 |""")
        self.assertFalse(plan["observed"])
        n = plan["nodes"][0]
        self.assertEqual((n["estimate"], n["cost"], n["elapsed"]), ("10K", "12 (0)", None))

    def test_cursor(self):
        r = parse_plan(EXAMPLE, SAMPLE)
        self.assertTrue(r["observed"])
        n = r["nodes"][1]
        self.assertIn("40×", n["notes"][0])
        self.assertIn("индекс", n["notes"][-1])
        self.assertIn("filter", n["predicate"])
        self.assertIsNone(n["cost"])
        with self.assertRaises(ValueError):
            parse_plan(EXAMPLE + "\n" + EXAMPLE)
        with self.assertRaises(ValueError):
            parse_plan("bad")
