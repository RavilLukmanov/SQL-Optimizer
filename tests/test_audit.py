import unittest
from optimizer.analysis import analyze
from optimizer.xplan import parse_plan, EXAMPLE

class Audit(unittest.TestCase):
    def test_projection(self):
        self.assertNotIn('bad',parse_plan(EXAMPLE+'\nColumn Projection Information:\n 1 - bad')['nodes'][1]['predicate'])

    def test_missing(self):
        self.assertFalse(parse_plan('| Id | Operation | A-Rows |\n|0| SELECT | - |')['observed'])

    def test_reverse(self):
        self.assertTrue(analyze("select * from t where DATE '2024-02-29'=trunc(d)",schema={'t':{'columns':{'d':'DATE'}}})['alternatives'])

    def test_scope(self):
        q="with x as (select a from t where a=&p7) select * from x union all select * from t where a=:p8"
        self.assertTrue(analyze(q,schema={'t':{'columns':{'a':'NUMBER'}}})['parsed'])

    def test_null(self):
        self.assertTrue(analyze('select * from t where a not in (select b from u)')['findings'])

def predicate(expr, op):
    def test(self):
        q=f"select {expr} from t"
        self.assertFalse(analyze(q)['findings'])
        self.assertTrue(analyze("select * from t"+f" where {expr} {op}")['findings'])
    return test

for f in ['to_char(a)','nvl(a,0)','substr(a,1,2)','upper(a)','lower(a)','abs(a)','round(a)','trim(a)','length(a)','coalesce(a,b)']:
    for i,op in enumerate(["='x'",'>1','<=3','<>2','between 1 and 2','in (1,2)',"like 'A%'"]):
        setattr(Audit,'test_'+f.split('(')[0]+str(i),predicate(f,op))

class Scope(unittest.TestCase):
    def titles(self,q):
        s={'A.T':{'columns':{'id':'NUMBER','k':'NUMBER'},'unique':[['id','k']]},'u':{'columns':{'id':'DATE','k':'NUMBER'}}}
        return [r['title'] for r in analyze(q,schema=s)['findings']]

    def test_shadow(self):
        self.assertEqual(self.titles("select * from a.t x where exists(select 1 from u x where x.id='1')"),['Несовпадение типов'])

    def test_composite(self):
        q='select u.id from u left join a.t t on t.id=u.id'
        self.assertEqual(self.titles(q),['Проверьте кратность JOIN'])
        # The old positive fixture compared DATE to NUMBER (incompatible).
        self.assertEqual(self.titles(q+' and u.id=t.k'),['Проверьте кратность JOIN'])
        valid='select u.id from u left join a.t t on t.id=u.k and u.k=t.k'
        self.assertEqual(self.titles(valid),['Возможно лишний LEFT JOIN'])

    def test_union(self):
        self.assertFalse(self.titles("select upper(a) from t union select upper(a) from u"))

    def test_chain(self):
        q="with a as (select id from a.t t where t.id='1'), b as (select id from a) select * from b union all select * from b"
        self.assertEqual(self.titles(q),['Строка для NUMBER'])

    def test_parameters(self):
        q='select * from u where id between &p7 and &p8 or id between :p7 and :p8'
        r=analyze(q)
        self.assertTrue(r['parsed'])
        self.assertEqual(r['source'],q)
        self.assertFalse(r['alternatives'])

    def test_conditional(self):
        self.assertFalse(self.titles('select count(case when id=1 then 1 end) from u'))
        self.assertEqual(self.titles('select count(case when id=1 then 1 else 0 end) from u'),['Условная агрегация'])
