"""V24 delivery and independent Python fixture checks, not WinForms execution."""
import json
import re
import unittest
from pathlib import Path
from optimizer.xplan import parse_plan, compare

ROOT = Path(__file__).resolve().parents[1]/'windows-v24'
CS = (ROOT/'Program.cs').read_text(encoding='utf-8-sig')

def fixture(name):
    expr = CS.split('const string '+name+' =',1)[1].split(';',1)[0]
    return ''.join(json.loads(x) for x in re.findall(r'"(?:[^"\\]|\\.)*"',expr))

BEFORE, AFTER = map(fixture,['SamplePlan','AfterPlan'])

class Windows24(unittest.TestCase):
    def test_delivery(self):
        self.assertEqual((ROOT/'Program.cs').read_bytes(),(ROOT/'Program-V24.cs.txt').read_bytes())
        self.assertEqual(CS.count('            check('),36)
        self.assertIn('Review.Compare(plan.Text,after.Text)',CS)
        for field in ['plan','after']:
            self.assertIn(field+'.TextChanged+=delegate { ResetResult(); };',CS)
        for token in ('System.Net','System.IO','System.Data','Process.Start','DllImport'):
            self.assertNotIn(token,CS)

    def test_reference_values(self):
        a,b=[parse_plan(p)['nodes'] for p in (BEFORE,AFTER)]
        self.assertEqual([n['per_start'] for n in b],[400,30,400])
        self.assertEqual([n['buffers'] for n in (a[1],b[2])],['60','42'])
        self.assertNotEqual(a[1]['elapsed'],b[2]['elapsed'])
        self.assertEqual(b[2]['elapsed'],'00:00:00.02')

    def test_reference_pairs(self):
        for after,expected in [
            (AFTER,[('0','0'),('1','2')]),
            (AFTER.replace('ORDERS','OTHER'),[('0','0')]),
            (AFTER.replace('INDEX RANGE SCAN | IX_NEW','TABLE ACCESS FULL | ORDERS'),[('0','0')])
        ]:
            pairs=[(n['before']['id'],n['after']['id']) for n in compare(BEFORE,after)
                   if n['before'] and n['after']]
            self.assertEqual(pairs,expected)
