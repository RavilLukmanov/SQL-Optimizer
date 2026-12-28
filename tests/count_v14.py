"""Frozen protocol labels. Eligible means comparable, never necessarily equal."""
import json
from optimizer.static_worker import check

STAR = "SELECT COUNT(*) AS n FROM mvp_orders o"
COL = STAR.replace('*','o.amount')
GROUP = "SELECT o.cid AS client_key, COUNT(*) AS n FROM mvp_orders o"
BY = " GROUP BY o.cid"
A = GROUP+" WHERE TRUNC(o.d) = DATE '2024-02-29'"+BY
B = GROUP+" WHERE (o.d >= DATE '2024-02-29' AND o.d < DATE '2024-03-01')"+BY
GOOD = [
 (STAR,COL),
 (STAR+' WHERE o.id < 0',COL+' WHERE o.id < 0'),
 (GROUP+BY,GROUP.replace('*','o.amount')+BY),
 (A,B),
 (GROUP.replace(' AS n',' AS n, COUNT(o.amount) AS nn')+BY,
  GROUP.replace(' AS n',' AS n, COUNT(o.amount) AS nn')+' WHERE o.amount IS NOT NULL'+BY),
]
BAD = [(STAR,STAR.replace('*',x)) for x in ['NULL','1','DISTINCT o.cid','f(o.id)','(SELECT id FROM t)','o.id+1','x.cid','o.nextval','o.id,o.cid']]
BAD += [(STAR,s) for s in [STAR.replace('mvp_orders','other'),STAR.replace(' AS n',''),
 STAR.replace(' AS n',' AS k'),STAR.replace('COUNT(*)','SUM(o.amount)'),STAR.replace('COUNT(*)','AVG(o.amount)'),
 STAR+' HAVING COUNT(*)>0',STAR+' WHERE o.id=:x',STAR+'; DELETE FROM t',
 STAR+' WHERE test(o.id)=1',STAR+' ORDER BY n',STAR+' WHERE o.id IN (SELECT id FROM t)',
 STAR+' WHERE o.d=DATE \'2023-02-29\'',STAR+' WHERE o.id=1 OR o.id=2',STAR+' -- note',
 STAR.replace('COUNT(*)','COUNT(*) OVER ()'),STAR+' JOIN t x ON o.id=x.id']]
BAD += [(GROUP+BY,s) for s in [GROUP+BY+',o.id',GROUP+' GROUP BY ROLLUP(o.cid)',
 GROUP.replace('client_key','n')+BY,GROUP.replace('o.cid','o.id')+' GROUP BY o.id',
 'SELECT COUNT(*) AS n, o.cid AS client_key FROM mvp_orders o'+BY]]

# Rows (group, nullable value). Expected bags include duplicate counts and NULL keys.
ROWS=[(1,5),(1,5),(2,None),(None,7),(None,None)]
EXPECTED=[(1,2,2),(2,1,0),(None,2,1)]

def evaluate(a,b,table='MVP_ORDERS'):
    return check('/verify',dict(before=a,after=b,confirmed=table))

def score():
    return dict(eligible=len(GOOD),generated=sum('sql' in evaluate(*p) for p in GOOD),
                denied=len(BAD),unexpected=sum('sql' in evaluate(*p) for p in BAD))

if __name__=='__main__':
    print(json.dumps(score()))
