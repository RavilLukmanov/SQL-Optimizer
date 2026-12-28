import unittest
from optimizer.static_worker import check
from tests.pilot_v12 import run


class Pilot(unittest.TestCase):
    def test_matrix(self):
        result=run()
        self.assertEqual(result['total'],24)
        self.assertEqual(result['passed'],24,result)

    def test_schema_duplicate(self):
        raw='{"T":{"columns":{"DEMO":"DATE","DEMO":"NUMBER"}}}'
        for path,data in [('/sql',dict(schema=raw,sql='select 1 from dual',dialect='oracle')),
                          ('/import',dict(fmt='json',raw=raw))]:
            error=check(path,data)['error']
            self.assertIn('повторяется ключ',error)
            self.assertNotIn('DEMO',error)

    def test_valid_csv(self):
        raw='\ufeffTABLE_NAME,COLUMN_NAME,DATA_TYPE\nT,C,"NUMBER(12,2)"\nT,D,\n'
        self.assertEqual(check('/import',dict(fmt='csv',raw=raw))['schema']['T']['columns'],
                         {'C':'NUMBER(12,2)','D':''})

    def test_extra_cell(self):
        result=check('/import',dict(fmt='csv',raw='table_name,column_name\nT,C,DEMO'))
        self.assertIn('CSV 2',result['error'])
        self.assertNotIn('DEMO',result['error'])
