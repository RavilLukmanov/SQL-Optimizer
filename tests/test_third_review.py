"""Small regressions from the third independent review."""
import unittest
from optimizer.analysis import analyze

CROSS = 'Возможное декартово произведение'
LEFT = 'Фильтр после LEFT JOIN'

def titles(sql):
    return [f['title'] for f in analyze(sql)['findings']]

class ThirdReview(unittest.TestCase):
    def test_unqualified_single_filter(self):
        for sql in ('select * from t,r where flag=1',
                    'select * from t,r,s where t.id=r.id and code=1'):
            self.assertIn(CROSS,titles(sql))
        for sql in ('select * from t,r where id=code',
                    'select * from t,r where t.id=code',
                    'select * from t,r where t.id=r.id and flag=1'):
            self.assertNotIn(CROSS,titles(sql))

    def test_escape_and_any(self):
        q = 'select * from t left join r on t.id=r.id where '
        for p in ("r.x LIKE 'a!%' ESCAPE '!'","r.x NOT LIKE 'a!%' ESCAPE '!'",
                  "r.x = ANY (SELECT x FROM s)","r.x > ANY (SELECT x FROM s)"):
            with self.subTest(p=p):
                self.assertIn(LEFT,titles(q+p))
        for p in ("NOT (r.x = ANY (SELECT x FROM s))","r.x = ALL (SELECT x FROM s)",
                  "NVL(r.x,'a') LIKE 'a!%' ESCAPE '!'","r.x IS NULL OR r.x = ANY (SELECT x FROM s)"):
            with self.subTest(p=p):
                self.assertNotIn(LEFT,titles(q+p))

    def test_owner_note_only_when_relevant(self):
        sql = "select * from orders o where trunc(o.d)=date '2024-01-01'"
        schema = {'orders':{'columns':{'d':'DATE'}}}
        self.assertNotIn('Имя без OWNER', analyze(sql,schema=schema)['alternatives'][0]['detail'])
        schema['app.orders']={'columns':{'d':'NUMBER'}}
        self.assertIn('Имя без OWNER', analyze(sql,schema=schema)['alternatives'][0]['detail'])
        self.assertIn('Имя без OWNER', analyze(sql,schema={'app.orders':{'columns':{'d':'DATE'}}})['alternatives'][0]['detail'])
