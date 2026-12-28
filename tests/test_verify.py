import unittest
from optimizer.verify import script

class Verify(unittest.TestCase):
    def test_dates(self):
        q="select d from t where trunc(d)=date '2024-02-29'"
        s=script(q,"select d from t where d>=date '2024-02-29' and d<date '2024-03-01'")
        self.assertEqual(s.count(' MINUS '),2)
        self.assertIn('COUNT(*)',s)
        self.assertEqual(s.count('PROMPT A'),9)

    def test_top(self):
        q='select a,b from t order by b,a fetch first 3 rows only'
        self.assertIn('sqlmvp_pos',script(q,q))

def reject(q):
    def test(self):
        with self.assertRaises(ValueError):
            script(q,q)
    return test

for i,q in enumerate(['','delete from t','select * from t','select a from t; drop table t',
 'select f(a) from t','select seq.nextval from t','select sysdate from dual','select a from t@link',
 'select a from t for update','select a from t where a=:p','select a,a from t',
 'select a,b from t order by b fetch first 1 rows only',"select a from t where a=date '2023-02-29'"]):
    setattr(Verify,f'test_block_{i}',reject(q))
