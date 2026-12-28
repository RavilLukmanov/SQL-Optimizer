"""Mac synthetic loopback only. One fresh server per series, no real data."""
import hashlib
import http.client
import json
import platform
import statistics
import subprocess
import sys
import time

from optimizer.server import Handler, LIMIT, LocalServer


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()


def corpus():
    projection=', '.join(f'SUM(CASE WHEN f.kind={i} THEN f.amount ELSE 0 END) AS m{i}' for i in range(80))
    sql=f"SELECT f.cid, {projection} FROM facts f WHERE TRUNC(f.d)=DATE '2024-02-29' GROUP BY f.cid"
    schema=encode({'FACTS':{'columns':{'D':'DATE','CID':'NUMBER','KIND':'NUMBER','AMOUNT':'NUMBER'}}}).decode()
    yield 'sql80','/sql',dict(sql=sql,schema=schema,dialect='oracle')
    def plan(n,start=0):
        return '|Id|Operation|Name|Alias|Starts|E-Rows|A-Rows|Buffers|\n'+f'|{start}|UNION-ALL|||1|1|1|1|\n'+''.join(
            f'|{start+i}| TABLE ACCESS FULL|FACTS|F{i}|2|5|10|20|\n' for i in range(1,n))
    yield 'pair300','/plans',dict(before=plan(300),after=plan(300,500))
    csv='TABLE_NAME,COLUMN_NAME,DATA_TYPE\n'+''.join(f'FACTS{i//100},FIELD{i},NUMBER\n' for i in range(1500))
    yield 'csv1500','/import',dict(fmt='csv',raw=csv)
    cols={f'FIELD_{i:03d}':'NUMBER(12,2)' for i in range(300)}
    wide=encode({'FACTS':{'columns':cols}}).decode()
    yield 'repeat240','/plan',dict(plan=plan(240),schema=wide)
    yield 'limit1000','/plan',dict(plan=plan(1000),schema='')
    yield 'reject1001','/plan',dict(plan=plan(1001),schema='')
    body=dict(sql='SELECT 1 FROM dual',schema='',dialect='oracle')
    body['sql']+=' '*(LIMIT-len(encode(body)))
    yield 'limit96','/sql',body
    yield 'reject96','/sql',dict(body,sql=body['sql']+' ')


REPEATS=4
def serve():
    import resource
    with LocalServer(('127.0.0.1',0),Handler) as http:
        print(http.server_port,flush=True)
        for _ in range(REPEATS):
            http.handle_request()
            if sys.stdin.readline().strip()!='done':
                return
            print(json.dumps([resource.getrusage(x).ru_maxrss for x in (0,-1)]),flush=True)


def measure(name,path,obj):
    raw=encode(obj)
    ms=[];rss=[];sizes=set()
    with subprocess.Popen([sys.executable,'-B','-m','tests.perf_v21','serve'],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as worker:
        port=int(worker.stdout.readline())
        for _ in range(REPEATS):
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=8)
            start=time.perf_counter_ns()
            c.request('POST',path,raw,{'Content-Type':'application/json','X-Workbench':'1'})
            response=c.getresponse()
            payload=response.read()
            ms.append(round((time.perf_counter_ns()-start)/1e6,2))
            c.close()
            worker.stdin.write('done\n');worker.stdin.flush()
            rss.append(json.loads(worker.stdout.readline()))
            result=json.loads(payload)
            sizes.add(len(payload))
            assert response.status==(413 if name=='reject96' else 200)
            assert bool(result.get('error'))==name.startswith('reject'),name
            if not name.startswith('reject'):
                if path=='/sql': assert result['parsed']
                if path=='/import': assert sum(len(t['columns']) for t in result['schema'].values())==1500
                if path=='/plans': assert sum(n['match']=='paired' for n in result['nodes'])==300
                if path=='/plan': assert len(result['nodes'])==(240 if name=='repeat240' else 1000)
            time.sleep(.12)
        assert worker.wait(timeout=3)==0 and len(sizes)==1
    return dict(input=len(raw),sha256=hashlib.sha256(raw).hexdigest(),response=sizes.pop(),
                ms=ms,median_ms=round(statistics.median(ms),2),rss_bytes=rss,
                peak_mib=[round(max(v)/1048576,2) for v in zip(*rss)])


if __name__=='__main__':
    if sys.platform!='darwin': raise SystemExit('macOS RSS units required')
    if sys.argv[1:]==['serve']:
        serve()
    else:
        env=dict(mac=platform.mac_ver()[0],arch=platform.machine(),python=platform.python_version())
        for field in ('hw.memsize','hw.model','machdep.cpu.brand_string'):
            env[field]=subprocess.check_output(['sysctl','-n',field],text=True).strip()
        print(json.dumps(dict(env=env,series={n:measure(n,p,v) for n,p,v in corpus()}),indent=2))
