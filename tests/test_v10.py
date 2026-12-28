import unittest
from optimizer.analysis import analyze
from tests.control_v10 import SCHEMA, score


class OracleBoundaries(unittest.TestCase):
    def labels(self, sql, dialect='oracle'):
        result = analyze(sql, dialect, SCHEMA)
        self.assertTrue(result['parsed'])
        self.assertEqual(result['source'],sql)
        return {f.get('code') or f['title'] for f in result['findings']}

    def test_pairs(self):
        self.assertEqual(score()['counts'],dict(tp=14,tn=14,fp=0,fn=0))

    def test_cte_case(self):
        sql = 'with EVENTS as (select tag from details) select x.tag from events x where x.tag>=3'
        self.assertNotIn('conversion',self.labels(sql))

    def test_shadow_case(self):
        sql = 'select (select max(y.id) from details Y where y.tag>3), (select max(y.id) from details Y where y.tag>3) from events y'
        self.assertFalse({'repeat','Возможна корреляция','conversion'} & self.labels(sql))

    def test_or_alias(self):
        self.assertNotIn('overlap',self.labels('select id from events e where id=1 or E.id=3'))

    def test_not_range(self):
        self.assertNotIn('midnight',self.labels("select d from events where not (d between date '2020-02-28' and date '2020-02-29' or k=1)"))

    def test_empty_string_dialect(self):
        sql = "select tag from events where tag not in ('','A')"
        self.assertNotIn('NOT IN и NULL',self.labels(sql,'postgres'))
        self.assertIn('NOT IN и NULL',self.labels(sql))

    def test_left_or(self):
        sql = 'select a.k from events a left join details b on b.k=a.k where (b.id>1 or b.id is null) and a.k>1'
        self.assertNotIn('Фильтр после LEFT JOIN',self.labels(sql))

    def test_quoted_ref(self):
        sql = 'select e.id from events e join details "e" on e.id="e".id where "e".tag=3'
        self.assertNotIn('Несовпадение типов',self.labels(sql))
        self.assertFalse(analyze(sql,schema=SCHEMA)['alternatives'])
