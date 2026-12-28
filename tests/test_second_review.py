"""Independent review regressions and conservative exclusions."""
import unittest
from optimizer.analysis import analyze
from optimizer.xplan import EXAMPLE, parse_plan
from optimizer.verify import script, wrap_sql
from sqlglot import parse_one

TITLE = 'Фильтр после LEFT JOIN'
CROSS = 'Возможное декартово произведение'
MULT = 'Проверьте кратность JOIN'
def findings(q, schema=None):
    return [f['title'] for f in analyze(q, schema=schema)['findings']]

class SecondReview(unittest.TestCase):
    def test_exact_name_precedence(self):
        q="select * from orders o where trunc(o.d)=date '2024-01-01'"
        schema={'orders':{'columns':{'d':'DATE'}},'app.orders':{'columns':{'d':'NUMBER'}}}
        self.assertTrue(analyze(q,schema=schema)['alternatives'])
        schema['orders']['columns']['d']='NUMBER'
        schema['app.orders']['columns']['d']='DATE'
        self.assertFalse(analyze(q,schema=schema)['alternatives'])

    def test_materialized_view(self):
        for op in ('MAT_VIEW ACCESS FULL','MAT_VIEW REWRITE ACCESS FULL'):
            self.assertIn('Колонки по имени объекта',str(parse_plan(EXAMPLE.replace('TABLE ACCESS FULL',op),{'orders':{'columns':{'d':'DATE'}}})['nodes'][1]['notes']))
        self.assertNotIn('Колонки по имени объекта',str(parse_plan(EXAMPLE.replace('TABLE ACCESS FULL','INDEX RANGE SCAN'),{'orders':{'columns':{'d':'DATE'}}})['nodes'][1]['notes']))

    def test_null_rejecting(self):
        base='select * from t left join r on t.id=r.id where '
        for p in ("r.d >= DATE '2024-01-01'",'r.d > SYSDATE','r.x > -1','r.x = t.y','r.x = :b',
                  "TRUNC(r.d) = DATE '2024-01-01'","r.x LIKE 'A%'","r.x NOT LIKE 'A%'","r.x NOT IN (1,2)",
                  'r.x NOT BETWEEN 1 AND 2','t.y < r.x','not (r.x = 1)','r.x is not null'):
            with self.subTest(p=p):
                self.assertIn(TITLE,findings(base+p))
        for p in ('r.x is null','nvl(r.x,1)=1','r.x=1 OR t.y=1','r.x NOT IN (select x from u)',
                  'r.x <> ALL (select x from u)','r.x = ALL (select x from u)','pkg.trunc(r.d)=1','1 NOT BETWEEN r.x AND 0'):
            with self.subTest(p=p):
                self.assertNotIn(TITLE,findings(base+p))

    def test_disconnected_graph(self):
        for q in ('select * from t,r,s where r.id=s.id',
                  'select * from t,r,s,u where t.id=r.id and s.id=u.id',
                  'select * from t join r on t.id=r.id cross join s',
                  'select * from t, r where t.id=1 and r.id=2'):
            with self.subTest(q=q):
                self.assertIn(CROSS,findings(q))
        for q in ('select * from t,r,s where t.id=r.id and r.id=s.id',
                  'select * from t,r,s where t.id=s.id and r.id=s.id',
                  'select * from t cross join r where t.id=r.id',
                  'select * from t join r using(id),s where r.id=s.id',
                  'select * from t,r where t.id=r.id OR t.x=r.x'):
            with self.subTest(q=q):
                self.assertNotIn(CROSS,findings(q))

    def test_right_and_full_multiplicity(self):
        schema={'t':{'columns':{'id':'NUMBER'}},'r':{'columns':{'id':'NUMBER'},'unique':[['id']]}}
        for side in ('right','full'):
            q=f'select * from t {side} join r on t.id=r.id'
            self.assertIn(MULT,findings(q,schema))
        schema['t']['unique']=[['id']]
        for side in ('right','full'):
            q=f'select * from t {side} join r on t.id=r.id'
            self.assertNotIn(MULT,findings(q,schema))
        del schema['r']['unique']
        self.assertIn(MULT,findings('select * from t full join r on t.id=r.id',schema))
        self.assertNotIn(MULT,findings('select * from t right join r on t.id=r.id',schema))
        self.assertIn(MULT,findings('select * from t join s on t.id=s.id right join r on t.id=r.id',schema))

    def test_long_sqlplus_lines(self):
        cols=', '.join(f'COLUMN_NUMBER_{i:02d}_LONG_NAME' for i in range(50))
        q='select '+cols+' from t where TRUNC(COLUMN_NUMBER_00_LONG_NAME)=DATE \'2024-01-01\''
        result=script(q,q)
        self.assertLessEqual(max(map(len,result.splitlines())), 1000)
        self.assertIn("DATE '2024-01-01'",result)
        self.assertEqual(result.count("PROMPT "),18)
        # Compact comma-separated lists must not create one giant word.
        compact = q.replace(', ', ',')
        result = script(compact,compact)
        self.assertLessEqual(max(map(len,result.splitlines())),1000)
        self.assertEqual(parse_one(q,read='oracle'),parse_one(wrap_sql(q),read='oracle'))
        self.assertEqual(parse_one(compact,read='oracle'),parse_one(wrap_sql(compact),read='oracle'))
        for body in ("select a.id,b.d from t a inner join r b on a.id=b.id where b.d>=DATE '2024-01-01'",
                     "with c as (select id,d from t where id>1) select c.id,c.d from c",
                     "select id,d from t order by id,d fetch first 3 rows only"):
            sql=script(body,body)
            self.assertLessEqual(max(map(len,sql.splitlines())),1000)
            self.assertEqual(parse_one(body,read='oracle'),parse_one(wrap_sql(body),read='oracle'))

