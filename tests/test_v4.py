import unittest
from optimizer.verify import script
from optimizer.analysis import analyze
from optimizer.static_worker import check

J = 'select o.id, c.city from orders o inner join customers c on o.cid=c.id'
C = 'with q as (select id, city from customers where id>0) select q.id, q.city from q'

class Practical(unittest.TestCase):
    def test_join(self):
        s = script(J, J+' and o.region=c.region')
        self.assertEqual(s.count(' MINUS '),2)
        self.assertIn('GROUP BY ID, CITY',s)

    def test_cte(self):
        s = script(C,C.replace('>0','>=1'))
        self.assertEqual(s.count('PROMPT A'),9)
        self.assertNotIn('FROM (WITH',s)
        self.assertIn('WITH Q AS',s)

    def test_refusals(self):
        for q in [J.replace('o.id','id'),J.replace('c.city','c.id'),J.replace('c.city','x.city'),
                  J.replace('inner','left'),J.replace('c.id','o.id'),J+' or o.id=c.id',
                  J.replace('c.city','c.nextval'),J+';drop table t',C.replace('q.city','q.bad'),
                  C.replace('customers','q'),C.replace('city from customers','f(id) from customers')]:
            with self.subTest(q=q), self.assertRaises(ValueError):
                script(q,q)

    def test_manual(self):
        q='select sum(n) from t where d=:p7 and id=&p8'
        r=check('/verify',dict(before=q,after=q))
        self.assertNotIn('sql',r)
        for token in (':p7','&p8','NULL','тип'):
            self.assertIn(token,r['manual'])

    def test_ranges(self):
        for op,expected in [('>=',">= DATE '2024-02-29'"),('<',"< DATE '2024-02-29'"),
                            ('<=',"< DATE '2024-03-01'"),('>',">= DATE '2024-03-01'")]:
            q=f"select d from t where trunc(d) {op} date '2024-02-29'"
            for typ in ['DATE','TIMESTAMP','NUMBER']:
                r=analyze(q,schema={'t':{'columns':{'d':typ}}})
                self.assertEqual(r['source'],q)
                if typ=='DATE':
                    a=r['alternatives'][0]
                    self.assertIn(expected,a['sql'])
                    self.assertEqual(a['status'],'гипотеза')
                else:
                    self.assertFalse(r['alternatives'])

    def test_counterexample(self):
        from datetime import datetime
        noon = datetime(2024,2,29,12)
        midnight = noon.replace(hour=0)
        self.assertTrue(noon.date() <= midnight.date())
        self.assertFalse(noon <= midnight)
        self.assertLess(noon, datetime(2024,3,1))

    def test_join_filter(self):
        s = script(J+" where o.d>=date '2024-02-29'",J+" where c.city is not null")
        self.assertIn('C.CITY IS NOT NULL',s)
        for tail in [' where id=1',' where o.id=:x',' where o.id=abs(1)',' where o.id=1;',' where o.d is null or 1=1']:
            with self.assertRaises(ValueError):
                script(J,J+tail)

    def test_no_range(self):
        for condition in ["trunc(d,'MM') < date '2024-03-01'","trunc(d) > date '9999-12-31'",
                          "trunc(d) <= :p","trunc(d) < date '2024-02-30'"]:
            self.assertFalse(analyze('select d from t where '+condition,schema={'t':{'columns':{'d':'DATE'}}})['alternatives'])
