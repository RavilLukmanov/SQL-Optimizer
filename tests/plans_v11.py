"""Frozen correspondence criteria. Empty gold means no defensible pairs."""
import json
from tests.plan_corpus import plan, score

def blocks(rows, aliases, pred=''):
    return (plan(rows,pred)+'\nQuery Block Name / Object Alias (identified by operation id):\n'
            '------------------------------------------------------------\n'+aliases)

def px(a,b,offset):
    i=offset
    return plan([f'{i}/UNION-ALL',f'{i+1}/ PX RECEIVE',f'{i+2}/  PX SEND HASH/:TQ1000{i+1}',
                 f'{i+3}/   TABLE ACCESS FULL/F/{a}',f'{i+4}/ PX RECEIVE',
                 f'{i+5}/  PX SEND HASH/:TQ1000{i+2}',f'{i+6}/   TABLE ACCESS FULL/F/{b}'])

CASES=[
 ('px_deep_swap',px('L','R',0),px('R','L',7),'0:7 1:11 2:12 3:13 4:8 5:9 6:10'),
 ('px_indistinguishable',px('X','X',0),px('X','X',7),'0:7'),
 ('block_swap',blocks(['0/UNION-ALL','1/ TABLE ACCESS FULL/F','2/ TABLE ACCESS FULL/F'],
    '  1 - SEL$1 / X@SEL$1\n  2 - SEL$2 / X@SEL$2'),
    blocks(['3/UNION-ALL','4/ TABLE ACCESS FULL/F','5/ TABLE ACCESS FULL/F'],
    '  4 - SEL$2 / X@SEL$2\n  5 - SEL$1 / X@SEL$1'),'0:3 1:5 2:4'),
 ('new_block',blocks(['1/TABLE ACCESS FULL/F'],'  1 - SEL$1 / X@SEL$1'),
    blocks(['1/TABLE ACCESS FULL/F'],'  1 - SEL$2 / X@SEL$2'),''),
 ('missing_block',blocks(['1/TABLE ACCESS FULL/F'],'  1 - SEL$1 / X@SEL$1'),plan(['5/TABLE ACCESS FULL/F']),''),
 ('parent_change',plan(['0/SELECT STATEMENT','1/ HASH JOIN','2/  TABLE ACCESS FULL/F/X@SEL$1','3/  TABLE ACCESS FULL/F/Y@SEL$1'],'2 - filter(K=5)'),
    plan(['4/SELECT STATEMENT','5/ NESTED LOOPS','6/  TABLE ACCESS FULL/F/Y@SEL$1','7/  TABLE ACCESS FULL/F/X@SEL$1'],'7 - filter(K = 5)'),'0:4 2:7 3:6'),
 ('parent_weak',plan(['0/HASH JOIN','1/ TABLE ACCESS FULL/F/X']),plan(['2/NESTED LOOPS','3/ TABLE ACCESS FULL/F/X']),''),
 ('moved_predicate_changed',plan(['0/VIEW','1/ TABLE ACCESS FULL/F/X@SEL$1'],'1 - filter(K=1)'),
    plan(['2/SORT UNIQUE','3/ TABLE ACCESS FULL/F/X@SEL$1'],'3 - filter(K=2)'),''),
 ('metrics_unknown',plan(['0/SELECT STATEMENT','1/ TABLE ACCESS FULL/F/X//5/100/8']),
    plan(['2/SELECT STATEMENT','3/ TABLE ACCESS FULL/F/X/2/5//-']),'0:2 1:3'),
 ('predicate_swap',plan(['0/UNION-ALL','1/ TABLE ACCESS FULL/F','2/ TABLE ACCESS FULL/F'],"1 - filter(K='A B')\n2 - filter(K='AB')"),
    plan(['5/UNION-ALL','6/ TABLE ACCESS FULL/F','7/ TABLE ACCESS FULL/F'],"6 - filter(K = 'AB')\n7 - filter(K =\n      'A B')"),'0:5 1:7 2:6'),
 ('same_alias_twice',plan(['0/VIEW','1/ TABLE ACCESS FULL/F/A@SEL$1','2/ TABLE ACCESS FULL/F/A@SEL$1']),
    plan(['3/SORT UNIQUE','4/ TABLE ACCESS FULL/F/A@SEL$1']),''),
 ('conflict',blocks(['0/TABLE ACCESS FULL/F'],'  0 - SEL$1 / X@SEL$1\n  0 - SEL$2 / X@SEL$2'),
    plan(['1/TABLE ACCESS FULL/F']),None),
]
if __name__=='__main__':
    print(json.dumps(score(CASES),indent=2))
