import unittest
import duckdb
from tests.periods_v13 import BASE, BAD, GOOD, SAMPLE, ROWS, analyze, query, score


class Periods(unittest.TestCase):
    def test_frozen(self):
        self.assertEqual(score(),dict(exact=5,positive=5,unexpected=0,negative=25))

    def test_explanations(self):
        for sql,schema in BAD:
            with self.subTest(sql=sql):
                r=analyze(sql,schema=schema)
                self.assertEqual(r['source'],sql)
                self.assertTrue(any(f['title']=='TRUNC по периоду' and f['detail'] for f in r['findings']))

    def test_patch_only(self):
        for sql,lo,hi in GOOD:
            sql=sql.replace('COUNT(*)','COUNT(*) AS n').replace('WHERE ','WHERE\n (').replace(' GROUP',') GROUP')+';'
            r=analyze(sql,schema=SAMPLE)
            self.assertEqual(r['source'],sql)
            a,=r['alternatives']
            self.assertEqual(a['status'],'гипотеза')
            start,end=a['span']
            self.assertEqual(a['sql'],sql[:start]+f"(o.placed_at >= DATE '{lo}' AND o.placed_at < DATE '{hi}')"+sql[end:])

    def test_more_guards(self):
        for sql in [BASE.replace('COUNT(*)','custom_fn(o.customer_id)'),BASE.replace('o.customer_id','z.customer_id'),
                    BASE.replace('orders o','orders@link o'), BASE.replace(' GROUP',' OR 1=1 GROUP'),
                    BASE.replace('MM','MONTH'),BASE.replace('MM','Y'),BASE.replace('MM','RRRR'),
                    BASE.replace('MM','YY'),BASE.replace('o.placed_at','"o".placed_at'),
                    BASE.replace('DATE ', 'TIMESTAMP '),BASE.replace('COUNT(*)','&x')]:
            with self.subTest(sql=sql):
                self.assertFalse(analyze(sql,schema=SAMPLE)['alternatives'])

    def test_upper_limit(self):
        sql=query('MM','9999-11-01')
        self.assertIn("DATE '9999-12-01'",analyze(sql,schema=SAMPLE)['alternatives'][0]['sql'])

    def test_fixed_duckdb_boundary_model(self):
        # This fixed TIMESTAMP model never receives an editor query or Oracle SQL.
        with duckdb.connect(':memory:',config={'enable_external_access':False,'threads':1,'memory_limit':'64MB'}) as db:
            result=db.execute("""
                SELECT date_trunc('month',d)=DATE '2024-02-01',
                       d>=DATE '2024-02-01' AND d<DATE '2024-03-01',
                       date_trunc('year',d)=DATE '2024-01-01',
                       d>=DATE '2024-01-01' AND d<DATE '2025-01-01'
                FROM (SELECT unnest(?::TIMESTAMP[]) AS d) t
            """,[[r[0] for r in ROWS]]).fetchall()
            self.assertEqual(result,[(m,m,y,y) for _,m,y in ROWS])
