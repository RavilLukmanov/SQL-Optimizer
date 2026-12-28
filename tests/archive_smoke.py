import sys,tempfile,subprocess,os,hashlib
from pathlib import Path
from release import build, FILES
p=build()
h=hashlib.sha256(p.read_bytes()).hexdigest()
assert hashlib.sha256(build().read_bytes()).hexdigest()==h
print(len(FILES),h,flush=True)
with tempfile.TemporaryDirectory(dir='.runtime') as d:
    subprocess.run(['unzip','-q',str(p),'-d',d],check=True)
    root=Path(d)/'SQL-Optimizer'
    assert os.access(root/'SQL Optimizer.command',os.X_OK)
    assert {str(x.relative_to(root)) for x in root.rglob('*') if x.is_file()}==set(FILES)
    subprocess.run([sys.executable,'-B','-c',"""
from optimizer.server import LocalServer,Handler
import threading,urllib.request,json
with LocalServer(('127.0.0.1',0),Handler) as s:
    threading.Thread(target=s.serve_forever,daemon=True).start()
    def ask(path,data=None):
        r=urllib.request.Request('http://127.0.0.1:'+str(s.server_port)+path,data and json.dumps(data).encode(),{'Content-Type':'application/json','X-Workbench':'1'})
        return urllib.request.urlopen(r,timeout=12).read()
    assert b'sqlFile' in ask('/')
    example=json.loads(ask('/examples'))
    r=json.loads(ask('/review',dict(sql=example['sql'],schema=json.dumps(example['schema']),dialect='oracle',plan=example['plan'])))
    assert '200' in r['priority'] and len(r['alternatives'])==2
    print('fresh HTTP review OK')
    s.shutdown()
"""],cwd=root,check=True)
