"""Source checks and V21 reference answers. Does not run the C# binary."""
import json
import re
import unittest
from pathlib import Path

from optimizer.analysis import analyze
from optimizer.xplan import parse_plan

ROOT = Path(__file__).resolve().parents[1]/'windows'
CS = (ROOT/'Program.cs').read_text(encoding='utf-8-sig')


def example(key):
    expr = CS.split('const string '+key+' =',1)[1].split(';',1)[0]
    return ''.join(json.loads(x) for x in re.findall(r'"(?:[^"\\]|\\.)*"',expr))


def compatible(pattern):
    # Translate the three .NET-specific constructs used by this subset.
    return re.compile(pattern.replace(r'\z',r'\Z').replace(r'\k<a>',r'(?P=a)')
                      .replace('(?<','(?P<'))


class WindowsReference(unittest.TestCase):
    def test_text_copy(self):
        self.assertEqual(CS.count('[STAThread]'),1)
        self.assertEqual(CS.count('static void Main('),1)
        self.assertGreaterEqual(CS.count('            check('),94)
        self.assertNotRegex(CS,r'System\.(IO|Net|Data|Diagnostics)|DllImport|WebBrowser|Process\.Start')

    def test_reference_plan(self):
        nodes=parse_plan(example('SamplePlan'))['nodes']
        self.assertEqual([n['per_start'] for n in nodes],[400,200,None])
        self.assertEqual(nodes[1]['estimate'],'5')
        self.assertEqual(nodes[1]['buffers'],'60')

    def test_reference_traps(self):
        sql=example('Trap')
        r=analyze(sql,schema={'F':{'columns':{'N':'NUMBER'}},
            'R':{'columns':{'C':'VARCHAR2(8)'},'unique':[['C']]}})
        titles={i['title'] for i in r['findings']}
        self.assertTrue({'Проверьте кратность JOIN','NOT IN и NULL','EXISTS проверяет строку COUNT'} <= titles)
        self.assertEqual(r['alternatives'],[])
