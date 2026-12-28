"""Freeze targets before changing analyzer. One qualified Gregorian period per report."""
import json
from optimizer.analysis import analyze
from optimizer.catalog import SAMPLE

BASE = "SELECT o.customer_id, COUNT(*) FROM orders o WHERE TRUNC(o.placed_at,'MM') = DATE '2024-02-01' GROUP BY o.customer_id"
def query(fmt, day):
    return BASE.replace("'MM'",repr(fmt)).replace('2024-02-01',day)

GOOD = [
    (BASE,'2024-02-01','2024-03-01'),
    (query('MM','2023-02-01'),'2023-02-01','2023-03-01'),
    (query('MM','2024-12-01'),'2024-12-01','2025-01-01'),
    (query('YYYY','2024-01-01'),'2024-01-01','2025-01-01'),
    (query('YEAR','2023-01-01'),'2023-01-01','2024-01-01'),
]
BAD = [(sql,SAMPLE) for sql in [
    query('MM','2024-02-29'),query('YYYY','2024-02-01'),query('MM','2023-02-29'),
    query('MM','1582-10-01'),query('MM','9999-12-01'),query('YEAR','9999-01-01'),
    query('MON','2024-02-01'),query('IYYY','2024-01-01'),query('Q','2024-01-01'),
    BASE.replace('o.placed_at','bad.placed_at'),BASE.replace('o.placed_at','placed_at'),
    BASE.replace('o.placed_at','o.placed_at+1'),BASE.replace('o.placed_at','o.customer_id'),
    BASE.replace("DATE '2024-02-01'",':d'),BASE.replace("'MM'",':fmt'),
    BASE.replace("DATE '2024-02-01'","'2024-02-01'"),
    BASE.replace(' GROUP',' AND o.customer_id=:x GROUP'),
    BASE.replace('orders o','orders o JOIN customers c ON c.id=o.customer_id'),
    'WITH x AS (SELECT * FROM orders) '+BASE.replace('orders o','x o'),
    BASE.replace('TRUNC','pkg.TRUNC'),BASE+' FETCH FIRST 1 ROW ONLY',
    BASE.replace(' WHERE',' WHERE NOT'),BASE.replace(' WHERE',' WHERE /* note */'),
]]+[(BASE,{}),(BASE,{'orders':{'columns':{'placed_at':'TIMESTAMP'}}})]

# Fixed rows with second resolution. Columns indicate February and calendar year.
ROWS = [
 ('2023-12-31 23:59:59',False,False),('2024-01-01 00:00:00',False,True),
 ('2024-01-31 23:59:59',False,True),('2024-02-01 00:00:00',True,True),
 ('2024-02-29 23:59:59',True,True),('2024-02-29 23:59:59',True,True),
 ('2024-03-01 00:00:00',False,True),('2024-12-31 23:59:59',False,True),
 ('2025-01-01 00:00:00',False,False),(None,None,None),
]

def score():
    good=bad=0
    for sql,lo,hi in GOOD:
        result=analyze(sql,schema=SAMPLE)
        replacement=f"(o.placed_at >= DATE '{lo}' AND o.placed_at < DATE '{hi}')"
        expected=sql[:sql.index('TRUNC')]+replacement+sql[sql.index(' GROUP'):]
        good+=int([x['sql'] for x in result['alternatives']]==[expected])
    for sql,schema in BAD:
        bad+=int(bool(analyze(sql,schema=schema)['alternatives']))
    return dict(exact=good,positive=len(GOOD),unexpected=bad,negative=len(BAD))

if __name__=='__main__':
    print(json.dumps(score()))
