import unittest
from optimizer.importer import load
from optimizer.xplan import compare, parse_plan, EXAMPLE
from optimizer.static_worker import check

class Import(unittest.TestCase):
    def test_keys(self):
        rows='owner,table_name,column_name,data_type,kind,key_name,pos,nullable,num_nulls\nA,T,C,DATE,I,X,2,Y,0\nA,T,B,NUMBER,I,X,1,N,0\nB,T,B,DATE,,,,,'
        t=load('csv',rows)
        self.assertEqual(t['A.T']['indexes'],[['B','C']])
        self.assertEqual(t['A.T']['details']['C']['num_nulls'],'0')
        self.assertEqual(t['B.T']['columns']['B'],'DATE')

    def test_empty(self):
        for fmt in ['csv','xlsx','json']:
            self.assertIn('error',check('/import',dict(fmt=fmt,raw='')))

    def test_zero(self):
        self.assertTrue(parse_plan('| Id | Operation | Starts |\n|0| SELECT |0|')['observed'])

    def test_tree(self):
        n=compare(EXAMPLE,EXAMPLE.replace('*  1','-  1').replace('400','401'))[1]
        self.assertEqual(n['changes'],['inactive','actual'])
        self.assertEqual(n['before']['parent'],'0')

    def test_xlsx(self):
        import base64, io, zipfile
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            z.writestr('xl/worksheets/sheet1.xml','''<worksheet><sheetData>
            <row><c r="A1"><is><t>TABLE_NAME</t></is></c><c r="C1"><is><t>COLUMN_NAME</t></is></c></row>
            <row><c r="A2"><is><t>T</t></is></c><c r="C2"><is><t>X</t></is></c></row>
            </sheetData></worksheet>''')
        self.assertIn('X',load('xlsx',base64.b64encode(data.getvalue()))['T']['columns'])

    def test_foreign(self):
        t=load('json','[{"table_name":"c","column_name":"b","kind":"R","key_name":"fk","pos":2,"ref_table":"U.T","ref_column":"a"}]')
        self.assertEqual(t['C']['keys'][0]['parts'][0]['target'],'U.T')
        self.assertFalse(t['C']['unique'])
