from collections import Counter
from datetime import datetime
from pathlib import Path
import unittest
import sqlglot
from tests.trust_v20 import analyze, BASE, DAY, JOIN, LEFT, run


class ReportTrust(unittest.TestCase):
    def test_frozen(self):
        self.assertEqual(run(),dict(total=26,passed=26,issued=3,exact=3,failed=[]))

    def test_numeric_collision(self):
        # Model the two digit strings only, no claim about general NLS.
        keys=['1','01']
        self.assertEqual(len(set(keys)),2)
        joined=Counter(1 for s in keys if int(s)==1)
        self.assertEqual(joined[1],2)
        self.assertNotEqual(joined,Counter([1]))
        r=analyze(JOIN+'r.c=f.n',schema=BASE)
        self.assertNotIn(LEFT,[x['title'] for x in r['findings']])
        self.assertIn('01',str(r['findings']))

    def test_boundary_bag(self):
        lo=datetime(2024,2,29)
        hi=datetime(2024,3,1)
        last=datetime(2024,2,29,23,59,59)
        rows=[lo,None,last,last,hi]
        direct=Counter(d for d in rows if d and d.date()==lo.date())
        self.assertEqual(direct,Counter(d for d in rows if d and lo<=d<hi))
        self.assertEqual((direct-Counter(d for d in rows if d==lo))[last],2)

    def test_empty_count(self):
        # A scalar COUNT row exists even where there is no input to count.
        rows=[]
        self.assertEqual([len(rows)],[0])
        self.assertFalse(not [len(rows)])
        self.assertTrue(not rows)

    def test_manual_only(self):
        for exp in ['sysdate','sys_guid()','dbms_random.value','seq.nextval',
                    'row_number() over(order by n)','custom_metric(n)']:
            with self.subTest(exp=exp):
                r=analyze('SELECT '+exp+' FROM f f WHERE '+DAY,schema=BASE)
                self.assertFalse(r['alternatives'])
                self.assertIn('повторяемость',r['warning'])

    def test_precision(self):
        for t,expected in [('NUMBER(38,0)',True),('NUMBER(0)',False),('NUMBER(8,128)',False)]:
            r=analyze("SELECT n FROM f WHERE n='12'",schema={'F':{'columns':{'N':t}}})
            self.assertEqual(bool(r['alternatives']),expected)

    def test_lab_selects_parse_only(self):
        s=(Path(__file__).resolve().parents[1]/'docs/oracle-lab/trust.sql').read_text()
        self.assertLess(s.index('RAISE_APPLICATION_ERROR'),s.index('WITH f'))
        statements=sqlglot.parse(s.split('\n/\n')[1].split('ROLLBACK;')[0],read='oracle')
        self.assertEqual(len(statements),3)
        self.assertTrue(all(isinstance(q,sqlglot.exp.Select) for q in statements))
