import json
import time
import unittest
from unittest.mock import patch
from optimizer.xplan import compare, parse_plan, predicate_key
from optimizer.server import dispatch
from tests.plan_corpus import DEV,CONTROL,score,plan


class Plans(unittest.TestCase):
    def test_dev(self):
        s=score(DEV)
        self.assertEqual((s['fp'],s['fn'],s['rejected_invalid']),(0,0,1))

    def test_quote(self):
        self.assertNotEqual(predicate_key("filter(c='A = B')"),predicate_key("filter(c='A=B')"))

    def test_missing(self):
        left=plan(['0/SORT///2/8/16/-/32K (0)/-'])
        right=plan(['1/SORT///2/8/16/50/64K (1)/2M'])
        r=compare(left,right)[0]
        self.assertIsNone(r['buffer_delta'])
        self.assertIsNone(r['before']['temp'])
        self.assertEqual(r['after']['memory'],'64K (1)')
        self.assertEqual(r['after']['temp'],'2M')

    def test_adaptive(self):
        p=plan(['0/SELECT','-* 1/ TABLE ACCESS FULL/A//0/12/0/0'])
        n=compare(p,p)[1]
        self.assertIsNone(n['buffer_delta'])
        self.assertIsNone(n['before']['per_start'])

    def test_stats(self):
        p=plan(['0/SELECT///1/1/2/100'])
        self.assertEqual(compare(p,p.replace('100','200'))[0]['buffer_delta'],100)

    def test_guard(self):
        for s in ['bad','\0', 'a'*96001,plan(['0/SELECT']*2),plan(['0/']),'| Id | Operation | Starts | Starts |']:
            with self.assertRaises(ValueError):
                parse_plan(s)

    def test_hostile_text(self):
        # Only static worker may be reached. Deliberately inert synthetic strings.
        p=plan(['0/SELECT','1/ FILTER','2/ FILTER'],"1 - filter('<img onerror=TEST>')\n2 - filter('"+'x'*18000+"')")
        start=time.monotonic()
        with patch('optimizer.bench.run',side_effect=AssertionError):
            r=dispatch('/plans',dict(before=p,after=p))
            self.assertEqual(len(r['nodes']),3)
            for bad in ['<script>TEST</script>', 'DROP TABLE test', 'ATTACH test', 'A'*30000]:
                r=dispatch('/plan',dict(plan=bad,schema=''))
                self.assertIn('error',r)
                self.assertNotIn(bad,json.dumps(r))
        self.assertLess(time.monotonic()-start,26)

    def test_frozen_control(self):
        s=score(CONTROL)
        self.assertEqual((s['tp'],s['fp'],s['fn']),(23,0,1))
        self.assertEqual((s['rejected_invalid'],s['rejected_valid']),(3,0))
