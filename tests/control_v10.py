"""Paired sentinel tests. One predeclared target per pair, first SQL positive."""
from optimizer.analysis import analyze
import json

SCHEMA = {
    "EVENTS":{"columns":{"ID":"NUMBER","D":"DATE","TAG":"VARCHAR2(12 CHAR)","K":"NUMBER"}},
    "DETAILS":{"columns":{"ID":"NUMBER","D":"TIMESTAMP","TAG":"NUMBER","K":"NUMBER"},
               "unique":[["ID","K"]]},
}
PAIRS = [
("cte-key","Возможно лишний LEFT JOIN",
 "select e.id from events e left join details r on e.id=r.id and e.k=r.k",
 "with details as (select id,k from events union all select id,k from events) select e.id from events e left join details r on e.id=r.id and e.k=r.k"),
("partial","Проверьте кратность JOIN",
 "select e.id from events e join details r on r.id=e.id",
 "select e.id from events e join details r on r.id=e.id and r.k=e.k"),
("outer-or","Фильтр после LEFT JOIN",
 "select e.id from events e left join details r on e.id=r.id where 5<r.tag and (e.k=2 or e.k is null)",
 "select e.id from events e left join details r on e.id=r.id where 5<r.tag or e.k is null"),
("null-side","Сравнение с NULL",
 "select e.id from events e where exists(select 1 from details e where null<>e.k)",
 "select e.id from events e where exists(select 1 from details e where e.k is not null)"),
("empty-list","NOT IN и NULL",
 "select tag from events where tag not in ('OK','')",
 "select tag from events where tag not in ('OK','NEW')"),
("alias-date","midnight",
 "select E.id from events E where e.d between date '2020-02-28' and date '2020-02-29'",
 "select x.id from events x where exists(select 1 from details x where x.d between date '2020-02-28' and date '2020-02-29')"),
("alias-type","conversion",
 "select E.id from events E where exists(select 1 from details d where e.tag>7 and d.id=d.id)",
 "select x.id from events x where exists(select 1 from details X where X.tag>7 and X.id=3)"),
("quoted","conversion",
 'select e.id from events e where e.tag>7',
 'select e.id from events e join details "e" on e.id="e".id where "e".tag>7'),
("overlap","overlap",
 "with w as (select id,k from events) select id from w where (id=2) or (k=9)",
 "with w as (select id,k from events) select id from w where (id=2) or (id=9)"),
("count","exist_count",
 "select e.id from events e where not exists(select count(distinct r.k) from details r where r.id=e.id)",
 "select e.id from events e where not exists(select count(distinct r.k) from details r where r.id=e.id having count(*)>1)"),
("repeat-case","repeat",
 "select (select max(d.k) from details d where d.id=e.id),(select max(d.k) from details d where d.id=e.id) from events E",
 "select (select max(d.k) from details d where d.id=d.id),(select max(d.k) from details d where d.id=d.id) from events e join details E2 on E2.id=e.id"),
("cte-shape","conversion",
 "with w as (select id from details) select e.id from events e join w on w.id=e.id where e.tag<2",
 "with events as (select id,tag from details) select e.id from events e where e.tag<2"),
("date-not","midnight",
 "select d from events where d between date '2021-03-01' and date '2021-03-31'",
 "select d from events where d not between date '2021-03-01' and date '2021-03-31'"),
("scope-or","overlap",
 "select id from events where exists(select 1 from details where id=3 or k=8)",
 "select id from events where exists(select 1 from details where id=3 or ID=8)"),
]

def score():
    counts=dict(tp=0,fp=0,fn=0,tn=0)
    misses=[]
    for name,target,pos,neg in PAIRS:
        for sql,want in [(pos,True),(neg,False)]:
            result=analyze(sql,schema=SCHEMA)
            assert result["parsed"], name
            found=any(target in (x['title'],x.get('code')) for x in result['findings'])
            key=('t' if found==want else 'f')+('p' if found else 'n')
            counts[key]+=1
            if found!=want:
                misses.append([name,key])
    return dict(counts=counts,misses=misses)

if __name__=='__main__':
    print(json.dumps(score(),indent=2))
