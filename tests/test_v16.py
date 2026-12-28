"""Additional negative controls, separate from frozen correspondence labels."""
import unittest

from optimizer.xplan import compare
from tests.plan_corpus import plan


class WeakEvidence(unittest.TestCase):
    def only_root(self, left, right):
        for a,b in ((left,right),(right,left)):
            rows=compare(plan(a),plan(b))
            pairs=[(r['before']['id'],r['after']['id']) for r in rows if r['match']=='paired']
            self.assertEqual(pairs,[('0','0')])
            self.assertTrue(all(r['buffer_delta'] is None for r in rows))

    def test_same_id_and_counters_do_not_identify_partition_leaf(self):
        leaf='8/ TABLE ACCESS FULL/T/X/1/5/20/60'
        self.only_root(['0/SELECT',leaf],
                       ['0/SELECT','7/ PARTITION RANGE ALL',leaf.replace('/ TABLE','/  TABLE')])

    def test_short_join_aliases_even_with_reused_ids(self):
        a='2/  TABLE ACCESS FULL/T/A/1/5/20/60'
        b='3/  TABLE ACCESS FULL/U/B/1/5/20/60'
        self.only_root(['0/SELECT','1/ HASH JOIN',a,b],
                       ['0/SELECT','1/ NESTED LOOPS',b,a])

    def test_different_blocks_same_short_alias(self):
        self.only_root(['0/SELECT','1/ HASH JOIN','2/  TABLE ACCESS FULL/T/A@SEL$1'],
                       ['0/SELECT','1/ NESTED LOOPS','2/  TABLE ACCESS FULL/T/A@SEL$2'])
