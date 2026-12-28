"""Frozen local acceptance checks. No real inputs, external endpoints or SQL execution."""
import contextlib
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
from unittest.mock import patch
from uuid import uuid4
from optimizer import server


def run():
    marker='DEMO_'+uuid4().hex[:12].upper()
    sql=dict(sql=f"select distinct {marker} from {marker} where {marker}='{marker}'",schema='',dialect='oracle')
    plan=dict(plan=f'|Id|Operation|Name|Alias|A-Time|Used-Tmp|\n|1|TABLE ACCESS FULL|{marker}|{marker}|{marker}|{marker}|\nPredicate Information:\n1 - filter(X=\'{marker}\')',schema='')
    status={}
    logs=io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        shutil.copytree(server.ROOT/'optimizer',root/'optimizer',ignore=shutil.ignore_patterns('__pycache__'))
        before={p.relative_to(root):p.read_bytes() for p in root.rglob('*') if p.is_file()}
        with server.LocalServer(('127.0.0.1',0),server.Handler) as http, patch.object(server,'ROOT',root), \
             contextlib.redirect_stderr(logs),contextlib.redirect_stdout(logs):
            thread=threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            def request(route,body,**headers):
                conn=HTTPConnection(*http.server_address,timeout=8)
                try:
                    conn.request('POST',route,body if isinstance(body,bytes) else json.dumps(body),
                                 {'Content-Type':'application/json','X-Workbench':'1',**headers})
                    response=conn.getresponse()
                    return response.status,json.loads(response.read())
                finally:
                    conn.close()
            try:
                for name,route,data,code,headers in [
                    ('host','/sql',sql,403,{'Host':'invalid.test'}),
                    ('origin','/sql',sql,403,{'Origin':'https://invalid.test'}),
                    ('route','/unknown',sql,400,{}),
                    ('root_type','/sql',[],400,{}),
                    ('value_type','/sql',dict(sql,sql=None),400,{}),
                    ('invalid_json','/sql',b'{',400,{}),
                    ('duplicate_key','/sql',b'{"sql":"a","sql":"b","schema":"","dialect":"oracle"}',400,{}),
                    ('large','/sql',dict(sql,sql=' '*server.LIMIT),413,{}),
                    ('wrong_demo','/run',{'id':[marker]},400,{})]:
                    actual,r=request(route,data,**headers)
                    status[name]=actual==code and marker not in str(r)
                for name,route,data in [
                    ('nested','/sql',dict(sql,sql='select '+'('*600+'1'+')'*600+' from dual')),
                    ('unsupported','/sql',dict(sql,sql='update '+marker+' set x=1')),
                    ('syntax','/sql',dict(sql,sql='select ( from '+marker)),
                    ('schema','/sql',dict(sql,schema='[')),
                    ('csv_short','/import',dict(fmt='csv',raw='TABLE_NAME,COLUMN_NAME,DATA_TYPE\nT,C')),
                    ('csv_quotes','/import',dict(fmt='csv',raw='TABLE_NAME,COLUMN_NAME,DATA_TYPE\nT,C,"DATE')),
                    ('csv_duplicate','/import',dict(fmt='csv',raw='TABLE_NAME,COLUMN_NAME,DATA_TYPE,data_type\nT,C,NUMBER,DATE')),
                    ('plan_id','/plan',dict(plan='|Id|Operation|\n|1|SELECT|\n|1| SORT|',schema='')),
                    ('plan_counter','/plan',dict(plan='|Id|Operation|Starts|\n|1|SELECT|'+marker+'|',schema=''))]:
                    _,r=request(route,data)
                    msg=r.get('error') or r.get('warning')
                    status[name]=bool(msg and marker not in msg and not r.get('parsed') and not r.get('alternatives'))
                ok,a=request('/sql',sql)
                status['repeat']=ok==200 and a.get('parsed') and (ok,a)==request('/sql',sql)
                _,b=request('/plan',plan)
                _,c=request('/plans',dict(before=plan['plan'],after=plan['plan']))
                for mode,result in [('sql',a),('plan',b),('pair',c)]:
                    payload=json.dumps([mode,dict(result=result,dialect='oracle')])
                    out=subprocess.check_output(['node','-e',
                        "const report=require('./web/evidence.js');console.log(JSON.stringify(report(...JSON.parse(require('fs').readFileSync(0,'utf8')))))"],
                        input=payload,text=True)
                    status['export_'+mode]=marker not in out and sql['sql'] not in out and bool(json.loads(out).get(
                        dict(sql='findings',plan='nodes',pair='pairs')[mode]))
            finally:
                http.shutdown()
                thread.join()
        status['server_logs']=marker not in logs.getvalue()
        after={p.relative_to(root):p.read_bytes() for p in root.rglob('*') if p.is_file()}
        status['worktree']=before==after
    return dict(passed=sum(map(bool,status.values())),total=len(status),checks=status)

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
