import unittest
from collections import Counter
import duckdb
import sqlglot
from tests.count_v14 import A,B,BAD,GOOD,STAR,ROWS,EXPECTED,evaluate,score
from optimizer.server import dispatch


class ReportChecks(unittest.TestCase):
    def test_frozen(self):
        self.assertEqual(score(),dict(eligible=5,generated=5,denied=30,unexpected=0))
        for pair in BAD:
            with self.subTest(pair=pair):
                result=evaluate(*pair)
                self.assertTrue(result.get('reason') and result.get('manual'))
                self.assertNotIn('sql',result)

    def test_query_syntax(self):
        for pair in GOOD:
            text=evaluate(*pair)['sql']
            bag='WITH '+text.split('\nWITH ')[1].split(';')[0]
            for query in (*pair,bag):
                sqlglot.parse_one(query,read='oracle',error_level=sqlglot.ErrorLevel.RAISE)

    def test_snapshot(self):
        for pair in GOOD:
            s=evaluate(*pair)['sql']
            self.assertEqual(s.count('SET TRANSACTION READ ONLY;'),1)
            self.assertLess(s.index('READ ONLY'),s.index('SYS.USER_TABLES'))
            self.assertLess(s.index('SYS.USER_TABLES'),s.index('DBMS_SQL.PARSE'))
            self.assertEqual(s.count('DBMS_SQL.DESCRIBE_COLUMNS2'),2)
            self.assertIn('col_precision',s)
            self.assertEqual(s.count('COUNT(*) sqlmvp_n'),2)
            self.assertEqual(s.count(' MINUS '),2)
            self.assertTrue(s.endswith('ROLLBACK;\n'))

    def test_confirmation(self):
        for table in ['', 'other', 'MVP_ORDERS;']:
            self.assertIn('manual',evaluate(A,B,table))
        self.assertIn('manual',dispatch('/verify',dict(before=A,after=B)))
        s=dispatch('/verify',dict(before=A,after=B,confirmed='mvp_orders'))['sql']
        self.assertIn("column_name='D' AND data_type = 'DATE'",s)
        self.assertIn('GROUP BY CLIENT_KEY, N',s)
        self.assertIn('SYS.USER_EXTERNAL_TABLES',s)
        self.assertIn("virtual_column='NO'",s)

    def test_rejections(self):
        for clause in [' WHERE o.idIS NULL', ' WHERE o.id=:p', ' WHERE o.id=1;',' WHERE o.id = sysdate',
                       ' WHERE TRUNC(o.id)=3',' WHERE o.nextval=1',' WHERE o.id=1 AND o.id IS NULL --x']:
            self.assertIn('manual',evaluate(STAR,STAR+clause))
        self.assertIn('manual',evaluate(STAR+' WHERE o.id=1',STAR+" WHERE o.id=DATE '2023-01-01'"))

    def test_synthetic_bags(self):
        # Only fixed DuckDB SQL, never the script or editor input.
        with duckdb.connect(':memory:',config={'enable_external_access':False,'threads':1,'memory_limit':'64MB'}) as db:
            db.execute("CREATE TABLE fixture(k INTEGER,v INTEGER)")
            db.executemany("INSERT INTO fixture VALUES (?,?)",ROWS)
            grouped=db.execute("SELECT k,count(*),count(v) FROM fixture GROUP BY k").fetchall()
            self.assertEqual(Counter(grouped),Counter(EXPECTED))
            self.assertEqual(db.execute("SELECT count(*),count(v),count(NULL),count(DISTINCT v) FROM fixture").fetchone(),(5,3,0,2))
            self.assertEqual(db.execute("SELECT count(*),count(v) FROM fixture WHERE false").fetchall(),[(0,0)])
            self.assertEqual(db.execute("SELECT k,count(*) FROM fixture WHERE false GROUP BY k").fetchall(),[])
            self.assertEqual(Counter(n for _,n,_ in grouped),Counter({2:2,1:1}))
