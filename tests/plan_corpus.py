"""Synthetic fixtures. Truth is explicit, never inferred from the matcher."""
import json
from optimizer.xplan import compare

HEADER = '| Id | Operation | Name | Alias | Starts | E-Rows | A-Rows | Buffers | Used-Mem | Used-Tmp |'
def plan(rows, predicates=''):
    lines = [HEADER]
    for row in rows:
        cells = row.split('/')
        lines.append('|'+'|'.join(cells+['']*(10-len(cells)))+'|')
    if predicates:
        lines += ['Predicate Information (identified by operation id):', predicates]
    return '\n'.join(lines)

DEV = [
 ('aliases',plan(['0/SELECT','1/ TABLE ACCESS FULL/T/A']),plan(['0/SELECT','1/ TABLE ACCESS FULL/T/B']), '0:0'),
 ('siblings',plan(['0/UNION-ALL','1/ VIEW','2/  TABLE ACCESS FULL/A','3/ VIEW','4/  TABLE ACCESS FULL/B']),
  plan(['0/UNION-ALL','5/ VIEW','6/  TABLE ACCESS FULL/B','7/ VIEW','8/  TABLE ACCESS FULL/A']), '0:0 1:7 2:8 3:5 4:6'),
 ('whitespace',plan(['0/SELECT','1/ FILTER','2/ FILTER'],'1 - filter(X=1)\n2 - filter(X=2)'),
  plan(['0/SELECT','6/ FILTER','8/ FILTER'],'6 - filter(X =\n      2)\n8 - filter(X = 1)'), '0:0 1:8 2:6'),
 ('missing',plan(['0/SELECT','/ FILTER']),plan(['0/SELECT','2/ FILTER']),None),
]
CONTROL = [
 ('parallel',plan(['0/PX COORDINATOR','1/ PX SEND QC (RANDOM)/:TQ10000','2/  PX RECEIVE','3/   PX SEND HASH/:TQ10001','4/    TABLE ACCESS FULL/F']),
  plan(['8/PX COORDINATOR','6/ PX SEND QC (RANDOM)/:TQ10002','7/  PX RECEIVE','3/   PX SEND HASH/:TQ10003','5/    TABLE ACCESS FULL/F']),
  '0:8 1:6 2:7 3:3 4:5'),
 ('adaptive',plan(['0/SELECT STATEMENT','- * 1/ HASH JOIN','2/  TABLE ACCESS FULL/A','3/ NESTED LOOPS']),
  plan(['4/SELECT STATEMENT','- 7/ NESTED LOOPS','* 5/ HASH JOIN','8/  TABLE ACCESS FULL/A']), '0:4 1:5 2:8 3:7'),
 ('partition',plan(['0/PARTITION RANGE ITERATOR','2/ TABLE ACCESS FULL/SALES/S/400/1/800/2K']),
  plan(['0/PARTITION RANGE ITERATOR','4/ TABLE ACCESS FULL/SALES/S/800/1/800/9K']), '0:0 2:4'),
 ('spill',plan(['0/SORT ORDER BY///1/100/102/10/32K (0)/-']),
  plan(['1/SORT ORDER BY///1/100/102/50/64K (1)/2M']), '0:1'),
 ('reordered',plan(['0/UNION-ALL','1/ FILTER','2/  INDEX RANGE SCAN/I','3/ FILTER','4/  INDEX UNIQUE SCAN/J']),
  plan(['0/UNION-ALL','1/ FILTER','2/  INDEX UNIQUE SCAN/J','3/ FILTER','4/  INDEX RANGE SCAN/I']), '0:0 1:3 2:4 3:1 4:2'),
 ('indistinguishable',plan(['0/UNION-ALL','1/ TABLE ACCESS FULL/A','2/ TABLE ACCESS FULL/A']),
  plan(['0/UNION-ALL','1/ TABLE ACCESS FULL/A','2/ TABLE ACCESS FULL/A']), '0:0'),
 ('changed_alias',plan(['0/SELECT STATEMENT','* 1/ INDEX RANGE SCAN/IX/Z@SEL1']),
  plan(['0/SELECT STATEMENT','* 1/ INDEX RANGE SCAN/IX/Q@SEL1']), '0:0'),
 ('same_id_other_source',plan(['0/TABLE ACCESS FULL/A']),plan(['0/TABLE ACCESS FULL/B']), ''),
 ('wrapped',plan(['0/UNION-ALL','2/ TABLE ACCESS FULL/R','7/ TABLE ACCESS FULL/R'],"2 - filter(C='A B')\n7 - filter(C='AB')"),
  plan(['0/UNION-ALL','3/ TABLE ACCESS FULL/R','5/ TABLE ACCESS FULL/R'],"3 - filter(C = 'AB')\n5 - filter(C =\n      'A B')"), '0:0 2:5 7:3'),
 ('new_parent',plan(['0/SELECT','1/ TABLE ACCESS FULL/F']),plan(['0/SELECT','1/ SORT UNIQUE','2/  TABLE ACCESS FULL/F']), '0:0 1:2'),
 ('no_id',plan(['0/SELECT','*/ TABLE ACCESS FULL/F']),plan(['0/SELECT']),None),
 ('duplicate_id',plan(['0/SELECT','0/ HASH JOIN']),plan(['0/SELECT']),None),
 ('truncated',HEADER+'\n|1| TABLE ACCESS FULL|X|',plan(['0/SELECT']),None),
]


def score(cases):
    out = dict(tp=0,fp=0,fn=0,rejected_invalid=0,invalid=0,valid=0,rejected_valid=0,rows=[])
    for name,a,b,truth in cases:
        try:
            rows=compare(a,b)
        except ValueError:
            rows=None
        if truth is None:
            out['invalid']+=1
            out['rejected_invalid']+=int(rows is None)
            continue
        out['valid']+=1
        out['rejected_valid']+=int(rows is None)
        gold=set(truth.split())
        got={r['before']['id']+':'+r['after']['id'] for r in rows or [] if r['match']=='paired'}
        out['tp']+=len(got&gold)
        out['fp']+=len(got-gold)
        out['fn']+=len(gold-got)
        out['rows'].append(dict(case=name,expected=sorted(gold),reported=sorted(got)))
    for metric,extra in [('precision','fp'),('recall','fn')]:
        total=out['tp']+out[extra]
        out[metric]=out['tp']/total if total else None
    return out

if __name__=='__main__':
    print(json.dumps(dict(dev=score(DEV),control=score(CONTROL)),indent=2))
