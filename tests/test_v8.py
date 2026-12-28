import unittest
from tests.control_v8 import score
from optimizer.analysis import analyze


class Control(unittest.TestCase):
    def test_frozen(self):
        self.assertEqual(score(),(13,0,0))

    def test_type_boundary(self):
        for typ,expected in [('VARCHAR2(20 CHAR)',True),('NUMBER(8)',False),('CHARACTER_DATA',False)]:
            r=analyze("select a from u where 2>=s",schema={'U':{'columns':{'S':typ}}})
            self.assertEqual(any(f.get('code')=='conversion' for f in r['findings']),expected)
            self.assertFalse(r['alternatives'])
