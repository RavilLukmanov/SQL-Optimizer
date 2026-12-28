from dataclasses import replace
from decimal import Decimal
import unittest
from unittest.mock import patch

from optimizer import bench, server
from optimizer.cases import CASES
from optimizer.compare import compare, reviewed, contract


class Evidence(unittest.TestCase):
    def test_exact(self):
        def result(*values, typ="DECIMAL(20,10)"):
            return (("a",typ),), [(x,) for x in values]
        a = result(None, None, Decimal("1.0000000001"))
        b = result(Decimal("1.0000000001"), None, None)
        self.assertEqual(compare(CASES["day"],a,b)[0], "match")
        self.assertEqual(compare(CASES["top"],a,b)[0], "different")
        for changed in [result(None, Decimal("1.0000000001")), result(None,None,Decimal("1.0000000002")),
                        result(None,None,1,typ="INTEGER")]:
            self.assertEqual(compare(CASES["day"],a,changed)[0], "different")
        f = result(1.0, typ="DOUBLE")
        self.assertEqual(compare(CASES["day"],f,f)[0], "unchecked")

    def test_determinism(self):
        for sql in ["SELECT random()", "SELECT * FROM sales LIMIT 2", "SELECT id FROM sales ORDER BY amount FETCH FIRST 1 ROW ONLY", "?!"]:
            changed = replace(CASES["top"],after=sql)
            self.assertFalse(contract(changed))
            self.assertEqual(compare(changed,None,None)[0],"unchecked")

    def test_deny_execution(self):
        with patch("subprocess.run") as proc:
            for sql in ["DROP TABLE sales", "INSERT INTO sales VALUES (1)", "ATTACH 'x'", "COPY t TO 'x'",
                        "LOAD httpfs", "INSTALL httpfs", "SELECT read_blob('secret')",
                        "SELECT * FROM read_csv('x')", "SELECT nextval('s')", "day; SELECT 1", "SELECT 1"]:
                self.assertFalse(reviewed(sql))
                with self.assertRaises(ValueError):
                    server.dispatch("/run",{"id":sql})
            with self.assertRaises(ValueError):
                server.dispatch("/run", {"id":"day","sql":"SELECT 1"})
            proc.assert_not_called()

    def test_static_only(self):
        with patch.object(bench,"run") as worker:
            r = server.dispatch("/sql",dict(sql="SELECT read_blob('x')",schema="",dialect="duckdb"))
            self.assertFalse(r["alternatives"])
            worker.assert_not_called()

    def test_series(self):
        for key in CASES:
            with self.subTest(key=key):
                r = bench.run(key)
                self.assertEqual(r["status"],"different" if key in ("duplicates","nulls") else "match")
                for v in r["versions"]:
                    self.assertTrue(v["plan"])
                    self.assertEqual(len(v["times"]),8)
                if key == "day":
                    self.assertEqual(r["versions"][0]["sample"],["(2882, 10646661.00)"])
                if key == "duplicates":
                    self.assertIn("(1, NULL)",r["detail"])
                if key == "nulls":
                    self.assertIn("(3)",r["detail"])

    def test_noise(self):
        self.assertIn("шум",bench.verdict("match", [[1]*8,[1.03]*8]))
        self.assertIn("неприменимо",bench.verdict("unchecked",[[1]*8,[2]*8]))
