"""Mac arm64 only. Two launches on an OS-assigned loopback port."""
import hashlib, subprocess, tempfile, sys
from pathlib import Path
from zipfile import ZipFile
from release import FILES

archive=Path(sys.argv[1])
print(hashlib.sha256(archive.read_bytes()).hexdigest(),flush=True)
with ZipFile(archive) as z:
    files=z.namelist()
    assert len(files)==len(FILES)+3 and not z.testzip()
    for f in files:
        assert f.startswith('SQL-Optimizer/') and '..' not in f
        if not f.startswith('SQL-Optimizer/wheels/'):
            assert f.split('/',1)[1] in FILES
            assert not any(x in z.read(f) for x in (b'/Users/',b'BEGIN PRIVATE KEY',b'AKIA'))
with tempfile.TemporaryDirectory(dir='.runtime') as tmp:
    subprocess.run(['unzip','-q',archive,'-d',tmp],check=True)
    root=Path(tmp)/'SQL-Optimizer'
    def prepare(ok):
        r=subprocess.run(['./Prepare Offline.command'],cwd=root)
        assert (r.returncode==0)==ok
        assert (root/'.venv').exists()==ok
    f=next((root/'wheels').glob('sqlglot*.whl'))
    data=f.read_bytes()
    f.unlink()
    prepare(False)
    f.write_bytes(data+b'!')
    prepare(False)
    f.write_bytes(data)
    prepare(True)
    for attempt in range(2):
        subprocess.run(['.venv/bin/python','-B','-c',"""
import threading,urllib.request,json,sys
from optimizer.server import LocalServer,Handler
import duckdb,sqlglot
assert all(x.__file__.startswith(sys.prefix+'/') for x in (duckdb,sqlglot))
with LocalServer(('127.0.0.1',0),Handler) as server:
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    url='http://127.0.0.1:'+str(server.server_port)
    from pathlib import Path
    assert urllib.request.urlopen(url,timeout=5).read()==Path('web/index.html').read_bytes()
    req=urllib.request.Request(url+'/sql',json.dumps(dict(sql='select a from t',schema='',dialect='oracle')).encode(),{'Content-Type':'application/json','X-Workbench':'1'})
    assert json.load(urllib.request.urlopen(req,timeout=6))['parsed']
    server.shutdown()
    thread.join(3)
    assert not thread.is_alive()
assert server.socket.fileno()==-1
print('HTTP + analysis + shutdown OK')
"""],cwd=root,check=True,timeout=18)
