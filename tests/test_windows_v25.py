"""Probe the actual C# patterns with Python re. No CLR execution."""
import re
import unittest
from pathlib import Path
from tests.test_windows_source import compatible

ROOT=Path(__file__).resolve().parents[1]/'windows-v25'
CS=(ROOT/'Program.cs').read_text(encoding='utf-8-sig')
def expr(start,stop,**names):
    code=CS.split(start,1)[1].split(stop,1)[0]
    return ''.join(x[2:-1] if x.startswith('@') else names[x]
                   for x in re.findall(r'@"[^"]*"|\w+',code))

ID=expr('const string IdText=',';')
CSV=compatible(expr('Regex CsvLine=Pattern(',');',IdText=ID))
prefix=expr('string prefix=',';',IdText=ID)
field=expr('string field=',';',IdText=ID)
end=expr('string end=', ';\n')
def pattern(start):
    return compatible(expr(start,').Match(upper)',prefix=prefix,field=field,end=end))
DATE=pattern('Match m=Pattern(')
LITERAL=pattern('if (!trunc) m=Pattern(')
SQL="SELECT O.ID FROM DEMO.ORDERS O WHERE TRUNC(O.PLACED_AT,'MM') = DATE '2024-02-01'"

class Windows25(unittest.TestCase):
    def test_qualified(self):
        m=DATE.fullmatch(SQL)
        self.assertEqual((m['table'],m['projection'],m['col'],m['unit']),('DEMO.ORDERS','ID','PLACED_AT','MM'))
        for old,new in [('DEMO.',''),('O.ID','X.ID'),('O.PLACED','Y.PLACED'),
                        ('ORDERS','"ORDERS"'),('SELECT','WITH T AS (SELECT 1 FROM DUAL) SELECT'),
                        ('ORDERS','ORDERS@LINK'),('MM','IW')]:
            self.assertIsNone(DATE.fullmatch(SQL.replace(old,new)))
        self.assertNotEqual(DATE.fullmatch(SQL.replace('DEMO','OTHER'))['table'],'DEMO.ORDERS')

    def test_literal(self):
        q=SQL.split('TRUNC')[0]
        self.assertTrue(LITERAL.fullmatch(q+"O.ID='01'")['str'])
        self.assertIsNone(LITERAL.fullmatch(q+"O.ID=1")['str'])
        self.assertIsNone(LITERAL.fullmatch(q+"X.ID=1"))

    def test_csv(self):
        for row in ['DEMO,ORDERS,ID,NUMBER,N','DEMO,ORDERS,D,DATE,Y','A,B,C,TIMESTAMP(6),N']:
            self.assertTrue(CSV.fullmatch(row))
        for row in ['A,B,C,DATE,X','a,B,C,DATE,Y','A,"B",C,DATE,N','A,B,C,DATE,N,','A,B,C,OBJECT,N']:
            self.assertIsNone(CSV.fullmatch(row))

    def test_delivery(self):
        self.assertEqual((ROOT/'Program.cs').read_bytes(),(ROOT/'Program-V25.cs.txt').read_bytes())
        self.assertEqual(CS.count('            check('),52)
        for name in ('metadata','sql'):
            self.assertIn(name+'.TextChanged+=delegate { confirmed.Checked=false; ResetResult(); };',CS)
        for fragment in ['map.ContainsKey(key)','!map.TryGetValue(key,out c)','if (c[3]!="DATE")','if (!confirmed)','out candidate,metadata.Text']:
            self.assertIn(fragment,CS)
