import unittest
from datetime import datetime, timedelta
from optimizer.analysis import analyze
from optimizer.xplan import parse_plan, EXAMPLE, compare
from optimizer.verify import script

DAY = "select d from t where trunc(d) between date '2024-02-28' and date '2024-02-29'"


class Cases(unittest.TestCase):
    def test_period(self):
        r = analyze(DAY,schema={'t':{'columns':{'d':'DATE'}}})
        self.assertEqual(r['source'],DAY)
        self.assertIn("< DATE '2024-03-01'",r['alternatives'][0]['sql'])
        start,end=datetime(2024,2,28),datetime(2024,2,29)
        for d in [None,start-timedelta(seconds=1),start,end,end.replace(hour=23,minute=59,second=59),datetime(2024,3,1)]:
            old=None if d is None else start.date()<=d.date()<=end.date()
            new=None if d is None else start<=d<end+timedelta(days=1)
            self.assertEqual(old,new)

    def test_range_refusals(self):
        for q in [DAY.replace('28','30'),DAY.replace('29','27'),DAY.replace('2024-02-29','9999-12-31'),
                  DAY.replace('trunc(d)',"trunc(d,'MM')"),DAY+' fetch first 2 rows only']:
            self.assertFalse(analyze(q,schema={'t':{'columns':{'d':'DATE'}}})['alternatives'])
        for typ in ['TIMESTAMP WITH TIME ZONE','VARCHAR2','NUMBER']:
            self.assertFalse(analyze(DAY,schema={'t':{'columns':{'d':typ}}})['alternatives'])

    def test_empty_string(self):
        for q in ["select c from t where c=''","select c from t where ''<>c"]:
            self.assertIn('Пустая строка',str(analyze(q)['findings']))
            self.assertNotIn('Пустая строка',str(analyze(q,'postgres')['findings']))

    def test_outer(self):
        base='select a.id from a left join b on b.id=a.id '
        for term, flag in [('where b.n>0',True),('where b.n is null',False),
                           ('where b.n=1 or a.n=2',False),('and b.n=1',False)]:
            self.assertEqual('Фильтр после LEFT JOIN' in str(analyze(base+term)['findings']),flag)

    def test_no_speculation(self):
        for sql in ['select a.id from a where not exists(select 1 from b where a.id=b.id)',
                    'select id from t where id not in (1,null)',
                    'select count(case when n=1 then 1 else 0 end) from t',
                    'select distinct n from t order by n fetch first 2 rows only',
                    'select c from t where c=001']:
            r=analyze(sql,schema={'t':{'columns':{'c':'VARCHAR2'}}})
            self.assertTrue(r['findings'],sql)
            self.assertFalse(r['alternatives'])
            if 'c=001' in sql:
                # The generator has no schema. The analyzer must flag this conversion.
                self.assertIn('тип',str(r['findings']).lower())
            else:
                with self.assertRaises(ValueError):
                    script(sql,sql)

    def test_null_and_duplicates(self):
        keys=[1,1,None]
        self.assertEqual([i for i in [1,2] if any(i==k for k in keys)],[1])
        self.assertEqual([i for i in [1,2] for k in keys if k==i],[1,1])
        self.assertEqual([i for i in [1,2] if not any(i==k for k in keys)],[2])
        self.assertEqual([i for i in [1,2] if all(k is not None and k!=i for k in keys)],[])

    def test_split_predicate(self):
        p=EXAMPLE+'\n       access("ID"=1)\n  Column Projection Information\n  1 - BAD'
        n=parse_plan(p)['nodes'][1]
        self.assertEqual(n['access'],['access("ID"=1)'])
        self.assertTrue(n['filter'])
        self.assertNotIn('BAD',n['predicate'])
        self.assertEqual(n['per_start'],200)

    def test_zero(self):
        p=EXAMPLE.replace('|      2 |','|      0 |')
        n=parse_plan(p)['nodes'][1]
        self.assertIsNone(n['per_start'])
        self.assertIn('Starts = 0',str(n['notes']))

    def test_missing(self):
        p='| Id | Operation | Starts | A-Rows | Buffers |\n| 0 | SELECT | - | 0 | - |'
        n=parse_plan(p)['nodes'][0]
        self.assertIsNone(n['per_start'])
        self.assertIn('Starts',n['missing'])
        self.assertNotIn('A-Rows',n['missing'])

    def test_unmatched(self):
        p=EXAMPLE+'\n  9 - filter("N"=1)'
        self.assertIn('9',parse_plan(p)['orphan_ids'])
        self.assertEqual(compare(p,p.replace('ORDERS','T'))[1]['match'],'removed')
