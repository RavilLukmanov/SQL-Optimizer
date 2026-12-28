"""Extract the SQL template, never evaluate a user's text or the WinForms executable."""
from pathlib import Path
import re
import unittest
import duckdb
import sqlglot
from sqlglot import exp
from tests.test_windows_source import compatible

ROOT=Path(__file__).resolve().parents[1]/'windows-v26'
CS=(ROOT/'Program.cs').read_text(encoding='utf-8-sig')
BAG=CS.split('BagSql=@"')[1].split('";')[0]
LEFT="SELECT o.id FROM demo.orders o WHERE TRUNC(o.placed_at, 'MM') = DATE '2024-02-01'"
RIGHT="SELECT o.id FROM demo.orders o WHERE (o.placed_at >= DATE '2024-02-01' AND o.placed_at < DATE '2024-03-01')"

class Windows26(unittest.TestCase):
    def test_delivery(self):
        self.assertEqual((ROOT/'Program.cs').read_bytes(),(ROOT/'Program-V26.cs.txt').read_bytes())
        self.assertEqual(CS.count('            check('),65)
        for token in ('verification.Text=Review.Manual;', 'verification.Text=Review.Verify(',
                      'generated!=proposed','if (!confirmed || String.IsNullOrEmpty(proposed))',
                      'type!="NUMBER" && type!="DATE" && type!="VARCHAR2"'):
            self.assertIn(token,CS)
        for token in ('System.Data','System.Net','System.IO','Process.Start','DllImport'):
            self.assertNotIn(token,CS)

    def test_oracle_syntax_probe(self):
        trees=sqlglot.parse(BAG.format('ID',LEFT,RIGHT),read='oracle')
        self.assertEqual(len(trees),1)
        self.assertIsInstance(trees[0],exp.Select)
        self.assertFalse(any(trees[0].find(t) for t in (exp.Insert,exp.Delete,exp.Update,exp.Create,exp.Drop)))
        self.assertEqual(len(list(trees[0].find_all(exp.Group))),3)

    def test_original_gate(self):
        def expr(start,stop,**names):
            text=CS.split(start,1)[1].split(stop,1)[0]
            return ''.join(x[2:-1] if x.startswith('@') else names[x] for x in re.findall(r'@"[^"]*"|\w+',text))
        ident=expr('const string IdText=',';')
        rule=compatible(expr('Match m=Pattern(',').Match(upper)',
            prefix=expr('string prefix=',';',IdText=ident),
            field=expr('string field=',';',IdText=ident),end=expr('string end=', ';\n')))
        self.assertEqual(rule.fullmatch(LEFT.upper())['projection'],'ID')
        for sql in (RIGHT,LEFT+' ORDER BY o.id',LEFT+' FETCH FIRST 1 ROW ONLY',
                    LEFT+'; DELETE FROM t',LEFT.replace('o.id','SYS_GUID()'),
                    LEFT.replace('o.id',':p'),LEFT.replace('o.id','&p'),
                    LEFT.replace('o.id','o.id, o.placed_at')):
            self.assertIsNone(rule.fullmatch(sql.upper()))

    def test_fixed_bags(self):
        with duckdb.connect(':memory:',config={'enable_external_access':'false','threads':1,'memory_limit':'128MB'}) as db:
            def result(a,b):
                return db.execute(BAG.format('ID',a,b)).fetchone()
            a='SELECT * FROM (VALUES (NULL),(NULL),(1),(1),(2)) t(id)'
            b='SELECT * FROM (VALUES (NULL),(1),(2),(2),(1)) t(id)'
            self.assertEqual(result(a,a),(5,5,0))
            self.assertEqual(result(a,b),(5,5,2))
            self.assertEqual(result(a,a+' WHERE FALSE'),(5,0,3))
            self.assertEqual(result(a+' WHERE FALSE',a+' WHERE FALSE'),(0,0,0))
            table="""(VALUES (0,TIMESTAMP '2024-01-31 23:59:59'),(1,TIMESTAMP '2024-02-01'),
             (1,TIMESTAMP '2024-02-29 23:59:59'),(NULL,TIMESTAMP '2024-02-15'),
             (2,TIMESTAMP '2024-03-01'),(3,NULL)) o(id,placed_at)"""
            old=LEFT.replace('demo.orders o',table).replace("TRUNC(o.placed_at, 'MM')","date_trunc('month',o.placed_at)")
            new=RIGHT.replace('demo.orders o',table)
            self.assertEqual(result(old,new),(3,3,0))
            self.assertEqual(result(old,new.replace(' < ',' <= ')),(3,4,1))
