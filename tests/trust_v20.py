"""Synthetic pairs. Expected replacement is exact SQL or None for manual review.
An optional title tests only one decision, not overall diagnostic quality.
"""
import json
from optimizer.analysis import analyze

BASE={'F':{'columns':{'N':'NUMBER','D':'DATE','C':'VARCHAR2(8)','X':'','TS':'TIMESTAMP','BAD':'NUMBER(99)'}},
      'R':{'columns':{'N':'NUMBER','C':'VARCHAR2(8)','D':'DATE','K':'NUMBER'},
           'unique':[['N'],['C'],['D','K']]}}
LEFT='Возможно лишний LEFT JOIN'
FILTER='Фильтр после LEFT JOIN'
WHERE='SELECT f.n FROM f f WHERE '
DAY="TRUNC(f.d)=DATE '2024-02-29'"
RANGE="(f.d >= DATE '2024-02-29' AND f.d < DATE '2024-03-01')"
JOIN='SELECT f.n FROM f f LEFT JOIN r r ON '
PAIRS=[
 ('day_or',WHERE+DAY+' OR f.n IS NULL',WHERE+RANGE+' OR f.n IS NULL'),
 ('last_second',WHERE+"TRUNC(f.d)<=DATE '2024-12-31'",WHERE+"f.d < DATE '2025-01-01'"),
 ('overflow',WHERE+"TRUNC(f.d)=DATE '9999-12-31'",None),
 ('time_zone',WHERE+"TRUNC(f.ts)=DATE '2024-02-29'",None),
 ('integer',WHERE+"f.n='001'",WHERE+'f.n = 1'),
 ('numeric_nls',WHERE+"f.n='1,25'",None),
 ('date_nls',WHERE+"TRUNC(f.d)='01/02/24'",None),
 ('text_code',WHERE+"f.c='001'",None),
 ('type_missing',WHERE+"f.x='001'",None),
 ('bad_precision',WHERE+"f.bad='1'",None),
 ('sample','SELECT f.n FROM f SAMPLE (10) f WHERE '+DAY,None),
 ('volatile','SELECT SYS_GUID(), f.n FROM f f WHERE '+DAY,None),
 ('top',WHERE+DAY+' FETCH FIRST 1 ROW ONLY',None),
 ('left_number',JOIN+'r.n=f.n',None,LEFT,True),
 ('left_conversion',JOIN+'r.c=f.n',None,LEFT,False),
 ('left_unknown',JOIN+'r.n=f.x',None,LEFT,False),
 ('left_linguistic',JOIN+'r.c=f.c',None,LEFT,False),
 ('left_partial',JOIN+'r.d=f.d',None,LEFT,False),
 ('left_complete',JOIN+'r.d=f.d AND r.k=f.n',None,LEFT,True),
 ('left_filter',JOIN+'r.n=f.n WHERE r.k=1',None,FILTER,True),
 ('left_or',JOIN+'r.n=f.n WHERE r.k=1 OR r.k IS NULL',None,FILTER,False),
 ('count_empty',WHERE+'NOT EXISTS (SELECT COUNT(*) FROM r r WHERE r.k=f.n)',None,'EXISTS проверяет строку COUNT',True),
 ('count_group',WHERE+'NOT EXISTS (SELECT COUNT(*) FROM r r WHERE r.k=f.n GROUP BY r.c)',None,'EXISTS проверяет строку COUNT',False),
 ('not_in',WHERE+'f.n NOT IN (SELECT r.k FROM r r)',None,'NOT IN и NULL',True),
 ('scalar','SELECT (SELECT COUNT(*) FROM r r WHERE r.k=f.n) FROM f f',None,'Возможна корреляция',True),
 ('else_zero','SELECT COUNT(CASE WHEN f.n>0 THEN 1 ELSE 0 END) FROM f f',None,'Условная агрегация',True),
]
def run():
    failures=[]
    emitted=hits=0
    for name,q,want,*label in PAIRS:
        r=analyze(q,schema=BASE)
        actual=[a['sql'] for a in r['alternatives']]
        emitted+=len(actual)
        hits+=int(bool(want) and actual==[want])
        if (not r['parsed'] or r['source']!=q or actual!=([want] if want else []) or
            any(a['status']!='гипотеза' for a in r['alternatives']) or
            (label and (label[0] in [n['title'] for n in r['findings']])!=label[1])):
            failures.append(name)
    return dict(total=len(PAIRS),passed=len(PAIRS)-len(failures),issued=emitted,exact=hits,failed=failures)
if __name__=='__main__':
    print(json.dumps(run(),indent=2))
