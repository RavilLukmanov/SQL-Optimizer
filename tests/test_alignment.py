from optimizer.xplan import compare, EXAMPLE
import unittest
class Alignment(unittest.TestCase):
    def test_renumber(self):
        r = compare(EXAMPLE,EXAMPLE.replace('*  1','*  7').replace('1 -','7 -'))
        self.assertEqual(len(r),2)
        self.assertEqual(r[1]['changes'],[])
        self.assertEqual(r[1]['after']['id'],'7')

    def test_other_object(self):
        r = compare(EXAMPLE,EXAMPLE.replace('ORDERS','CLIENTS'))
        self.assertEqual(len(r),3)

    def test_ambiguous(self):
        row = next(x for x in EXAMPLE.splitlines() if 'TABLE ACCESS' in x)
        p = EXAMPLE.split('Predicate Information')[0].replace(row,row+'\n'+row.replace('*  1','*  2'))
        self.assertTrue(all(x['match']=='ambiguous' for x in compare(p,p)[1:]))

    def test_predicate(self):
        self.assertIn('predicate',compare(EXAMPLE,EXAMPLE.replace('2024','2025'))[1]['changes'])

    def test_parent_renumber(self):
        new = EXAMPLE.replace('|   0','|  10')
        self.assertEqual([x['match'] for x in compare(EXAMPLE,new)],['paired','paired'])
        self.assertEqual(compare(EXAMPLE,new)[1]['changes'],[])

    def test_distinct_predicates(self):
        row = next(x for x in EXAMPLE.splitlines() if 'TABLE ACCESS' in x)
        p = EXAMPLE.replace(row,row+'\n'+row.replace('*  1','*  2'))+'\n   2 - filter(X=2)'
        q = p.replace('1 -','3 -').replace('2 -','1 -').replace('3 -','2 -')
        self.assertEqual(compare(p,q)[1]['after']['id'],'2')
