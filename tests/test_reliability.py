import unittest
from optimizer.verify import script


class Reliability(unittest.TestCase):
    def test_orders(self):
        q = 'select a,b from t order by {} fetch first 3 rows only'
        for order in ['b,a', 'a,b,b', 'a']:
            with self.subTest(order=order), self.assertRaises(ValueError):
                script(q.format('a,b'), q.format(order))

    def test_projection(self):
        for name in ['null','current_user','sysdate','rownum','seq.nextval','random()','user_fn(id)','level']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                q = f'select {name} from t'
                script(q,q)

    def test_predicates(self):
        for predicate in ['(id=1','id=1)','id=null','id=1 OR id=2',"d=date '2023-02-29'",'id=f()','current_user=1']:
            with self.subTest(predicate=predicate), self.assertRaises(ValueError):
                q = 'select id from t where '+predicate
                script(q,q)

    def test_bag_and_types(self):
        q = 'select id from t where (id is null)'
        s = script(q,q)
        self.assertEqual(s.count('COUNT(*)'),2)
        self.assertEqual(s.count(' MINUS '),2)
        self.assertIn('col_scale',s)
        self.assertIn('col_precision',s)
        self.assertIn('col_charsetform',s)
        with self.assertRaises(ValueError):
            script(q,'select d from t')
