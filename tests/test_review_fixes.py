"""Regression cases for public review; all inputs are synthetic."""
import tempfile
import unittest
from pathlib import Path
from optimizer.analysis import analyze
from optimizer.importer import load
from optimizer.xplan import EXAMPLE, parse_plan
from offline import verified_wheels
from release import FILES
from wheel_pins import WHEELS

HEADER = 'OWNER,TABLE_NAME,COLUMN_NAME,DATA_TYPE,KIND,KEY_NAME,POS,KEY_SIZE\n'
ROWS = 'APP,ORDERS,D,DATE,,,,\nAPP,ORDERS,ID,NUMBER,P,PK,1,1\nAPP,ORDERS,C,NUMBER,,,,\nAPP,ITEMS,ID,NUMBER,,,,'
DATE_SQL = "select * from {} o where trunc(o.d)=date '2024-01-01'"

def titles(sql, schema=None):
    return [f['title'] for f in analyze(sql, schema=schema)['findings']]

class ReviewFixes(unittest.TestCase):
    def setUp(self):
        self.schema = load('csv', HEADER+ROWS)

    def test_dictionary_exact_and_unique_basename(self):
        for name in ('app.orders','orders'):
            result = analyze(DATE_SQL.format(name), schema=self.schema)
            self.assertEqual(len(result['alternatives']),1)
            alt=result['alternatives'][0]
            self.assertIn("DATE '2024-01-02'", alt['sql'])
            self.assertIn('функциональный индекс',alt['detail'])
        self.assertIn('CURRENT_SCHEMA', analyze(DATE_SQL.format('orders'), schema=self.schema)['alternatives'][0]['detail'])

    def test_owner_ambiguity_and_missing_owner(self):
        self.schema['OTHER.ORDERS']={'columns':{'D':'NUMBER'}}
        self.assertFalse(analyze(DATE_SQL.format('orders'),schema=self.schema)['alternatives'])
        self.assertFalse(analyze(DATE_SQL.format('missing.orders'),schema=self.schema)['alternatives'])
        self.assertEqual(len(analyze(DATE_SQL.format('app.orders'),schema=self.schema)['alternatives']),1)
        for table in ('"APP".orders','app.orders@remote'):
            self.assertFalse(analyze(DATE_SQL.format(table),schema=self.schema)['alternatives'])
        self.assertFalse(analyze("with orders as (select d from app.orders) select * from orders o where trunc(o.d)=date '2024-01-01'",schema=self.schema)['alternatives'])

    def test_period_qualified(self):
        q = "select count(*) from app.orders o where trunc(o.d,'MM')=date '2024-01-01'"
        self.assertTrue(analyze(q,schema=self.schema)['alternatives'])

    def test_plan_name(self):
        plan = parse_plan(EXAMPLE,self.schema)
        self.assertIn('APP.ORDERS',str(plan['nodes'][1]['notes']))
        self.schema['OTHER.ORDERS']={'columns':{'D':'NUMBER'}}
        self.assertNotIn('Колонки по имени объекта',str(parse_plan(EXAMPLE,self.schema)['nodes'][1]['notes']))
        self.assertIn('Колонки по имени объекта',str(parse_plan(EXAMPLE.replace('ORDERS','APP.ORDERS'),self.schema)['nodes'][1]['notes']))

    def test_complete_primary_and_unique(self):
        self.assertEqual(self.schema['APP.ORDERS']['unique'],[['ID']])
        for kind in ('P','U'):
            s=load('csv',HEADER+f'APP,T,A,NUMBER,{kind},K,1,2\nAPP,T,B,DATE,{kind},K,2,2')
            self.assertEqual(s['APP.T']['unique'],[['A','B']])
            for bad in (f'APP,T,A,NUMBER,{kind},K,1,2',f'APP,T,A,NUMBER,{kind},K,1,',
                        f'APP,T,A,NUMBER,{kind},K,1,2\nAPP,T,B,DATE,{kind},K,1,2',
                        f'APP,T,A,NUMBER,{kind},K,1,2\nAPP,T,B,DATE,{kind},K,2,3',
                        f'APP,T,A,NUMBER,{kind},K,1,2\nAPP,T,A,NUMBER,{kind},K,2,2'):
                self.assertEqual(load('csv',HEADER+bad)['APP.T']['unique'],[])

    def test_join_key_and_legacy(self):
        query="select i.id from app.items i join app.orders o on i.id=o.id"
        self.assertNotIn('Проверьте кратность JOIN',titles(query,self.schema))
        for suffix in ('i.id=o.id(+)','o.id(+)=i.id','i.id=o.id'):
            q='select i.id from app.items i, app.orders o where '+suffix
            self.assertNotIn('Проверьте кратность JOIN',titles(q,self.schema))
        q='select i.id from app.items i, app.orders o where i.id=o.id(+) OR i.id=1'
        self.assertIn('Проверьте кратность JOIN',titles(q,self.schema))

    def test_left_null_rejection(self):
        base='select * from t left join r on t.id=r.id '
        for pred in ('r.x IN (1,2)','r.x BETWEEN 1 AND 2','r.x IS NOT NULL','r.x in (select x from u)','(r.x IN (1,2)) AND t.id>0'):
            self.assertIn('Фильтр после LEFT JOIN',titles(base+'where '+pred))
        for pred in ('r.x IS NULL','r.x IN (1,2) OR t.id=1','COALESCE(r.x,1)=1','r.x BETWEEN 1 AND 2 OR r.x IS NULL'):
            self.assertNotIn('Фильтр после LEFT JOIN',titles(base+'where '+pred))
        self.assertNotIn('Фильтр после LEFT JOIN',titles(base+'and r.x IS NOT NULL'))

    def test_cartesian(self):
        for q in ('select * from t,r','select * from t cross join r','select * from t,r where t.id>0','select * from t,r where t.id=1 and r.id=2'):
            self.assertIn('Возможное декартово произведение',titles(q))
        for q in ('select * from t,r where t.id=r.id','select * from t,r where t.id=r.id(+)','select * from t join r using(id)'):
            self.assertNotIn('Возможное декартово произведение',titles(q))

    def test_all_null(self):
        self.assertIn('<> ALL и NULL',titles('select * from t where n <> all (select n from r)'))
        self.assertNotIn('<> ALL и NULL',titles('select * from t where n = all (select n from r)'))

    def test_packaging(self):
        self.assertIn('LICENSE',FILES)
        self.assertIn('wheel_pins.py',FILES)
        for digest in WHEELS.values():
            self.assertIn(digest,Path('requirements.txt').read_text())
        with tempfile.TemporaryDirectory() as folder:
            for name in WHEELS:
                (Path(folder)/name).write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError,'SHA-256'):
                list(verified_wheels(folder))
