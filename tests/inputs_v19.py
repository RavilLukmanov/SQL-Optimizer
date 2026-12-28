"""Synthetic acceptance labels frozen before parser changes. No query execution."""
import json
from optimizer.server import dispatch

MARK='PRIVATE_V19'
HEAD='TABLE_NAME,COLUMN_NAME,DATA_TYPE\n'
def cases():
    for name,sql,expected in [
        ('blank',' \t','deny'),
        ('cte_unicode',"WITH q AS (SELECT 'город 🐳' AS s FROM dual) SELECT s FROM q",'parsed'),
        ('ambiguous','SELECT a.d FROM t a JOIN t b ON a.id=b.id WHERE TRUNC(d)=DATE \'2024-03-01\'','no_candidate'),
        ('nul',"SELECT 'a\0b' FROM dual",'deny'),
        ('deep','SELECT '+'('*850+'1'+')'*850+' FROM dual','deny'),
        ('multi','SELECT 1 FROM dual; DELETE FROM '+MARK,'deny'),
        ('unknown_unicode_table',"SELECT a.d FROM ß a WHERE TRUNC(a.d)=DATE '2024-03-01'",'no_candidate'),
        ('valid_date',"SELECT a.d FROM ss a WHERE TRUNC(a.d)=DATE '2024-03-01'",'candidate')]:
        yield name,'/sql',dict(sql=sql,dialect='oracle',schema='{"SS":{"columns":{"D":"DATE"}}}'),expected
    for name,plan,expected in [
        ('truncated','|Id|Operation|\n|0|SELECT|\n|1| TABLE ACCESS FULL','deny'),
        ('padded_duplicate','|Id|Operation|\n|1|SELECT|\n|01| FILTER|','deny'),
        ('unicode_id','|Id|Operation|\n|²|SELECT|','deny'),
        ('elapsed_marker','|Id|Operation|A-Time|\n|0|SELECT|'+MARK+'|','unobserved'),
        ('elapsed_ok','|Id|Operation|A-Time|\n|0|SELECT|00:00:01.03|','observed'),
        ('oversize','x'*96001,'deny'),
        ('wide','|Id|Operation|\n'+''.join(f'|{i}| SELECT|\n' for i in range(1001)),'deny'),
        ('missing_starts','|Id|Operation|E-Rows|A-Rows|\n|0|SELECT|5|100|','unknown_rate')]:
        yield name,'/plan',dict(plan=plan,schema=''),expected
    for name,fmt,raw,expected in [
        ('csv_bom','csv','\ufeff'+HEAD+'T,D,DATE','schema'),
        ('csv_alias','csv',HEAD+'ß,D,DATE\nSS,D,DATE','deny'),
        ('csv_blank','csv',HEAD,'deny'),
        ('csv_nul','csv',HEAD+'T,D,DA\0TE','deny'),
        ('csv_quote','csv',HEAD+'T,D,"NUMBER(9,2)"','schema'),
        ('json_duplicate','json','[{"table_name":"T","TABLE_NAME":"U","column_name":"D"}]','deny'),
        ('json_bool','json','[{"table_name":true,"column_name":"D"}]','deny'),
        ('json_nested','json','[{"table_name":"T","column_name":"D","data_type":["DATE"]}]','deny'),
        ('json_nan','json','[{"table_name":"T","column_name":"D","data_type":NaN}]','deny'),
        ('json_bom','json','\ufeff{"T":{"columns":{"D":"DATE"}}}','schema'),
        ('json_deep','json','['*1200+']'*1200,'deny')]:
        yield name,'/import',dict(fmt=fmt,raw=raw),expected

def run():
    checks={}
    for name,path,data,want in cases():
        r=dispatch(path,data)
        msg=r.get('error') or r.get('warning') or ''
        checks[name]=MARK not in msg and bool({
            'deny':bool(r.get('error') or (r.get('parsed') is False and msg)),
            'schema':bool(r.get('schema')),
            'parsed':r.get('parsed'),
            'no_candidate':r.get('parsed') and not r.get('alternatives'),
            'candidate':bool(r.get('alternatives')),
            'observed':r.get('observed'),
            'unobserved':r.get('observed') is False and r['nodes'][0]['elapsed'] is None,
            'unknown_rate':bool(r.get('nodes')) and r['nodes'][0]['per_start'] is None
        }[want])
    return dict(passed=sum(checks.values()),total=len(checks),failed=[k for k,v in checks.items() if not v])

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
