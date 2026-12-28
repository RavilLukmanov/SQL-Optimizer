"""Source checks and V21 reference answers. Does not run the C# binary."""
import json
import re
import unittest
from pathlib import Path

from optimizer.analysis import analyze
from optimizer.xplan import parse_plan

ROOT = Path(__file__).resolve().parents[1]/'windows-v22'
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
        self.assertEqual((ROOT/'Program.cs').read_bytes(),(ROOT/'Program.cs.txt').read_bytes())
        self.assertEqual(CS.count('[STAThread]'),1)
        self.assertEqual(CS.count('static void Main('),1)
        self.assertEqual(CS.count('            check('),14)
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

    def test_date_pattern(self):
        ident=CS.split('const string id = @"')[1].split('"')[0]
        expr=CS.split('string pattern = ',1)[1].split('Match m =',1)[0]
        pattern=compatible(''.join(ident if x=='id' else x[2:-1] for x in
            re.findall(r'@"[^"]*"|\bid\b',expr)))
        q=example('Example')
        for source,end in [(q,'2024-03-01'),(q.replace('MM','YYYY').replace('02-01','01-01'),'2025-01-01'),
                           (q.replace(", 'MM'",'').replace('02-01','02-29'),'2024-03-01')]:
            m=pattern.fullmatch(source.upper())
            self.assertEqual(m['field'],'O.PLACED_AT')
            r=analyze(source,schema={'orders':{'columns':{'placed_at':'DATE','id':'NUMBER'}}})
            self.assertEqual(len(r['alternatives']),1)
            self.assertIn(end,r['alternatives'][0]['sql'])
        for other in [q+' OR 1=1',q+'; SELECT 2 FROM dual',q.replace('o.placed','x.placed'),
                      q.replace('MM','IW'),q.replace("DATE '2024-02-01'",':d'),q+' -- note']:
            self.assertIsNone(pattern.fullmatch(other.upper()))

    def test_hint_patterns(self):
        rules=re.findall(r'Hint\(b,s,@"([^"]+)"',CS)
        self.assertEqual(len(rules),11)
        self.assertEqual([i for i,r in enumerate(rules) if compatible(r).search(example('Trap').upper())],[1,2,3])
