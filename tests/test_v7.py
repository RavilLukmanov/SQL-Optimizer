import unittest
from optimizer.analysis import analyze
from optimizer.static_worker import check
from optimizer.xplan import EXAMPLE

SCHEMA = {"T":{"columns":{"D":"DATE","S":"VARCHAR2"}}}
CASES = {
    "overlap": ("select * from t where a=1 or b=2", "select * from t where a=1 or a=2"),
    "branches": ("select a from t where a>0 union all select a from t where a<5",
                 "select a from t where a>0 union all select a from u where a<5"),
    "exist_count": ("select * from t where not exists(select count(*) from u)",
                    "select * from t where exists(select count(*) from u having count(*)>0)"),
    "repeat": ("select (select max(x) from u where u.a=t.a),(select max(x) from u where u.a=t.a) from t",
               "select (select max(x) from u where u.a=t.a),(select max(x) from u where u.b=t.a) from t"),
    "group": ("select distinct a,b from t group by b,a","select distinct a from t group by a,b"),
    "sort": ("select a from t group by a order by a","select a from t group by a"),
    "midnight": ("select * from t where d between date '2024-02-01' and date '2024-02-29'",
                 "select * from t where d>=date '2024-02-01' and d<date '2024-03-01'"),
    "conversion": ("select * from t where s>10", "select * from t where s>'10'"),
}

class Advice(unittest.TestCase):
    def test_labels(self):
        for code, pair in CASES.items():
            for sql, expected in zip(pair, [{code},set()]):
                with self.subTest(sql=sql):
                    r = analyze(sql, schema=SCHEMA)
                    self.assertTrue(r["parsed"])
                    self.assertEqual({x["code"] for x in r["findings"] if x.get("code")},expected)

    def test_evidence(self):
        def run(plan):
            return check('/review',dict(sql='select a from t',schema='',dialect='oracle',plan=plan))
        self.assertIn("200",run(EXAMPLE)["priority"])
        self.assertNotIn("200",run(EXAMPLE.replace("*  1","-  1"))["priority"])
        self.assertNotIn("200",run(EXAMPLE.replace(" 2 |","   |"))["priority"])
        self.assertIn("error",run("<script>alert(1)</script>"))

    def test_scope_and_metadata(self):
        for sql in (
            "select * from t where d between date '2024-02-01' and date '2024-02-29'",
            "select * from t where s>10",
            "select * from t where exists(select count(*) from u group by a)",
            "select * from t where exists(select count(*) from u offset 1 rows)",
            "select distinct a from t group by rollup(a)",
            "select (select max(x) from u),(select max(x) from u) from t",
        ):
            with self.subTest(sql=sql):
                result = analyze(sql)
                self.assertTrue(result["parsed"])
                self.assertFalse(any(f.get("code") for f in result["findings"]))
