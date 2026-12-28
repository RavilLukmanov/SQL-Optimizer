import unittest
from optimizer.xplan import compare,parse_plan
from tests.plans_v11 import CASES,plan,score,blocks


class PlanEvidence(unittest.TestCase):
    def test_frozen(self):
        s=score(CASES)
        self.assertEqual((s['tp'],s['fp'],s['fn'],s['rejected_valid'],s['rejected_invalid']),(19,0,0,0,1))

    def test_ambiguous_descendants(self):
        rows=compare(*CASES[1][1:3])
        self.assertEqual(sum(r['match']=='ambiguous' for r in rows),12)
        self.assertTrue(all(r['buffer_delta'] is None for r in rows))

    def test_no_stats(self):
        for start in ('','0','-'):
            a=plan(['0/TABLE ACCESS FULL/F/X/'+start+'/1/900/20'])
            r=compare(a,a.replace('|20|','|40|'))[0]
            self.assertIsNone(r['before']['per_start'])
            self.assertIsNone(r['buffer_delta'])
            self.assertNotIn('900×',str(r['before']['notes']))

    def test_alias_sections(self):
        p=blocks(['0/SELECT STATEMENT','1/ TABLE ACCESS FULL/F'],' 0 - SEL$1\n 1 - SEL$1 / X@SEL$1','1 - filter(K=7)')
        x=parse_plan(p)['nodes']
        self.assertEqual((x[0]['block'],x[1]['alias'],x[1]['filter']),('SEL$1','X@SEL$1',['filter(K=7)']))

    def test_moved_no_delta(self):
        a=plan(['0/VIEW','1/ TABLE ACCESS FULL/F/X@SEL$1/1/2/3/4'])
        r=compare(a,a.replace('VIEW','SORT UNIQUE').replace('|4|','|9|'))[1]
        self.assertEqual(r['reason'],'relocated')
        self.assertIsNone(r['buffer_delta'])

    def test_separate_anchors(self):
        a=plan(['0/UNION-ALL','1/ VIEW/A','2/  FILTER','3/   TABLE ACCESS FULL/F/X@SEL$1','4/ VIEW/B'])
        b=plan(['0/UNION-ALL','1/ VIEW/A','4/ VIEW/B','2/  SORT UNIQUE','3/   TABLE ACCESS FULL/F/X@SEL$1'])
        self.assertNotIn('relocated',[r['reason'] for r in compare(a,b)])

    def test_disallow_malformed(self):
        with self.assertRaises(ValueError):
            parse_plan(blocks(['0/TABLE ACCESS FULL/F'],' 0 - SEL$1 / '))
