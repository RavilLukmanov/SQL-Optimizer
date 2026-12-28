"""Frozen query × rule labels for the eight V7 codes. Unlisted codes absent."""
from optimizer.analysis import analyze
RULES = 'exist_count midnight overlap branches repeat group sort conversion'.split()
SCHEMA = {'T':{'columns':{'D':'DATE','S':'VARCHAR2(30)','A':'NUMBER'}},
          'U':{'columns':{'D':'TIMESTAMP','S':'NUMBER'}}}
CASES = [
("shadow","select x.a from t x where exists(select 1 from u x where x.s>1 and x.d between date '2024-01-01' and date '2024-02-01')",""),
("cte","with c as (select * from t where s>2) select * from c where a=1 or s='A'","conversion overlap"),
("missing","select * from v x left join u y on x.a=y.s where x.s<3 or x.d is null",""),
("outer","select * from t x left join u y on x.a=y.s where x.s<=5 and y.s is null","conversion"),
("reverse","select * from t x where 10<x.s and x.a not in (select s from u)","conversion"),
("date","select * from t x where x.d between date '2024-02-28' and date '2024-02-29' and x.s>1","midnight conversion"),
("null","select * from t where s is null or s='1'",""),
("count","select * from t x where not exists (select count(y.s) from u y where y.s=x.a)","exist_count"),
("grouped","select * from t where exists (select count(*) from u group by s having count(*)>1)",""),
("duplicates","select distinct t.a from t join u on t.a=u.s group by t.a order by t.a","group sort"),
("rollup","select distinct a from t group by rollup(a)",""),
("union","select a from t where a=1 or s='X' union all select a from t where a is null","branches overlap"),
("correlated","select (select max(y.s) from u y where y.s=x.a),(select max(y.s) from u y where y.s=x.a) from t x","repeat"),
("local","select (select max(x.s) from u x),(select max(x.s) from u x) from t x",""),
("numeric","select * from t where a>1 and s>'9'",""),
("cte_shadow","with t as (select s from u) select * from t where s>3",""),
("incomplete","select * from t x join v y on x.a=y.a where s>2",""),
("order","select a,count(*) from t where d is not null group by a order by count(*) desc","sort"),
]

def score():
    tp=fp=fn=0
    for name,sql,labels in CASES:
        result=analyze(sql,schema=SCHEMA)
        assert result["parsed"], name
        got={f.get("code") for f in result["findings"]} & set(RULES)
        gold=set(labels.split())
        assert gold <= set(RULES)
        tp+=len(gold & got)
        fp+=len(got-gold)
        fn+=len(gold-got)
        if got!=gold:
            print(name,"FP",sorted(got-gold),"FN",sorted(gold-got))
    return tp,fp,fn

if __name__=="__main__":
    print("TP FP FN",score())
