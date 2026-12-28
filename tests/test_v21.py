import json
import unittest
from optimizer.xplan import parse_plan
from optimizer.server import LIMIT
from tests.perf_v21 import corpus, encode


class PlanResources(unittest.TestCase):
    def test_schema_shared_not_counters(self):
        text=('|Id|Operation|Name|Starts|A-Rows|\n'
              '|0|TABLE ACCESS FULL|T|1|0|\n'
              '|1| TABLE ACCESS FULL|U|1|7|\n'
              '|2| TABLE ACCESS FULL|t|2|42|\n'
              '|3| TABLE ACCESS FULL|T|||')
        schema={'T':{'columns':{'K':'DATE'},'indexes':[['K']]},'U':{'columns':{'C':'NUMBER'}}}
        nodes=parse_plan(text,schema)['nodes']
        self.assertEqual([n.get('schema_ref') for n in nodes],[None,None,'0','0'])
        self.assertEqual([n['per_start'] for n in nodes],[0,7,21,None])
        self.assertIn('K DATE',str(nodes[0]['notes']))
        self.assertIn('C NUMBER',str(nodes[1]['notes']))
        self.assertNotIn('K DATE',str(nodes[2]['notes']))
        self.assertNotIn('schema_ref',parse_plan(text)['nodes'][2])

    def test_size_regression(self):
        obj=next(v for k,_,v in corpus() if k=='repeat240')
        r=parse_plan(obj['plan'],json.loads(obj['schema']))
        self.assertEqual(len(r['nodes']),240)
        self.assertEqual(sum('schema_ref' in n for n in r['nodes']),238)
        self.assertEqual(json.dumps(r).count('FIELD_299'),1)
        self.assertLess(len(json.dumps(r)),300000)

    def test_limits(self):
        data={k:v for k,_,v in corpus()}
        self.assertEqual(len(encode(data['limit96'])),LIMIT)
        self.assertEqual(len(encode(data['reject96'])),LIMIT+1)
        self.assertEqual(len(parse_plan(data['limit1000']['plan'])['nodes']),1000)
        with self.assertRaisesRegex(ValueError,'1000'):
            parse_plan(data['reject1001']['plan'])
