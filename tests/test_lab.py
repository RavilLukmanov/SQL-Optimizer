"""Produce deterministic SQL text only. No database driver or execution."""
import unittest
from pathlib import Path
from optimizer.verify import script

LAB = Path(__file__).resolve().parents[1]/'docs'/'oracle-lab'
DAY = "SELECT id FROM mvp_orders WHERE d >= DATE '2024-02-28' AND d < DATE '2024-03-01'"
JOIN = "SELECT o.id, c.city FROM mvp_orders o INNER JOIN mvp_clients c ON o.cid=c.cid"
CASES = {
    "control": (DAY,DAY),
    "boundary": (DAY, DAY.replace("< DATE '2024-03-01'", "<= DATE '2024-02-29'")),
    "duplicates": (JOIN, JOIN+' WHERE o.cid<>10'),
    "cte": ("WITH q AS (SELECT id FROM mvp_orders WHERE id>0) SELECT q.id FROM q",
            "WITH q AS (SELECT id FROM mvp_orders WHERE id>=1) SELECT q.id FROM q"),
}


def render(a,b):
    return """WHENEVER SQLERROR EXIT FAILURE ROLLBACK
BEGIN
  IF USER <> 'SQLMVP_LAB' OR SYS_CONTEXT('USERENV','CURRENT_SCHEMA') <> 'SQLMVP_LAB' THEN
    RAISE_APPLICATION_ERROR(-20010,'Wrong test schema');
  END IF;
END;
/
""" + script(a,b)


class Lab(unittest.TestCase):
    def test_snapshots(self):
        for name,pair in CASES.items():
            with self.subTest(name=name):
                sql=(LAB/(name+'.sql')).read_text()
                self.assertEqual(sql,render(*pair))
                self.assertEqual(sql.count(' MINUS '),2)
                self.assertNotIn('DROP ',sql)

    def test_fixture(self):
        s=(LAB/'setup.sql').read_text()
        self.assertLess(s.index('RAISE_APPLICATION_ERROR'),s.index('CREATE TABLE'))
        self.assertEqual(s.count('INTO mvp_orders VALUES'),6)
        self.assertEqual(s.count('INTO mvp_clients VALUES'),4)


if __name__ == '__main__':
    for name,pair in CASES.items():
        (LAB/(name+'.sql')).write_text(render(*pair))
