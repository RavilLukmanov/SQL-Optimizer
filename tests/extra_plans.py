from tests.plan_corpus import plan,score
import json
PAIRS=[
 ('partition_wrapper',plan(['0/SELECT','1/ TABLE ACCESS FULL/T/X']),plan(['6/SELECT','7/ PARTITION RANGE ALL','8/  TABLE ACCESS FULL/T/X']),'0:6 1:8'),
 ('px_ambiguous',plan(['0/PX RECEIVE','1/ PX SEND HASH/:TQ10001','2/ PX SEND HASH/:TQ10002']),plan(['3/PX RECEIVE','4/ PX SEND HASH/:TQ20001','5/ PX SEND HASH/:TQ20002']),'0:3'),
 ('alias_swap',plan(['0/HASH JOIN','1/ TABLE ACCESS FULL/T/L','2/ TABLE ACCESS FULL/T/R']),plan(['7/HASH JOIN','1/ TABLE ACCESS FULL/T/R','2/ TABLE ACCESS FULL/T/L']),'0:7 1:2 2:1'),
 ('px_branch',plan(['0/UNION-ALL','1/ PX RECEIVE','2/  TABLE ACCESS FULL/X','3/ PX RECEIVE','4/  TABLE ACCESS FULL/Y']),plan(['8/UNION-ALL','7/ PX RECEIVE','6/  TABLE ACCESS FULL/Y','5/ PX RECEIVE','4/  TABLE ACCESS FULL/X']),'0:8 1:5 2:4 3:7 4:6'),
 ('join_change',plan(['0/SELECT','1/ HASH JOIN','2/  TABLE ACCESS FULL/T/A','3/  TABLE ACCESS FULL/U/B']),plan(['0/SELECT','1/ NESTED LOOPS','3/  TABLE ACCESS FULL/U/B','4/  TABLE ACCESS FULL/T/A']),'0:0 2:4 3:3'),
 ('alias_missing',plan(['0/SELECT','1/ INDEX RANGE SCAN/I/X']),plan(['0/SELECT','1/ INDEX RANGE SCAN/I']),'0:0'),
 ('inactive_swap',plan(['0/SELECT','- 1/ FILTER','2/ FILTER']),plan(['0/SELECT','3/ FILTER','- 4/ FILTER']),'0:0')]
if __name__=='__main__':
    print(json.dumps(score(PAIRS),indent=2))
