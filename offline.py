"""Repack the two reviewed local installations. No cache, downloads or build hooks."""
import base64
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from importlib.metadata import distribution
from release import build

PINS = {
    "duckdb": ("2.0.1","cp312-abi3-macosx_11_0_arm64","a4cec7df832795daf68bb30e525538fe737d80ee7156741ba1b53a6216dde613"),
    "sqlglot": ("30.41.0","py3-none-any","ac1ac4168967eb81b138c554fa6e24929ec699bb77a913a7e5b3a40bad256a4a")
}

def wheel(name):
    version,tag,pin = PINS[name]
    d = distribution(name)
    info = f"{name}-{version}.dist-info/"
    record = info+"RECORD"
    if d.version != version or hashlib.sha256(d.locate_file(record).read_bytes()).hexdigest()!=pin:
        raise ValueError("Unexpected local installation: "+name)
    buf = io.BytesIO()
    rows = []
    with ZipFile(buf,'w') as z:
        for f in sorted(d.files):
            path = str(f)
            if path in (record,info+'INSTALLER',info+'REQUESTED'):
                continue
            if f.is_absolute() or '..' in f.parts or f.locate().is_symlink():
                raise ValueError(path)
            data = f.locate().read_bytes()
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')
            if digest!=f.hash.value or len(data)!=f.size or b'/Users/' in data.replace(b'/Users/runner/',b'').replace(b'%SystemDrive%/Users/John',b'') or b'-----BEGIN PRIVATE KEY' in data:
                raise ValueError(path)
            rows.append(f'{path},sha256={digest},{len(data)}')
            z.writestr(ZipInfo(path),data,compress_type=ZIP_DEFLATED)
        z.writestr(ZipInfo(record),'\n'.join(rows+[record+',,','']))
    return f'{name}-{version}-{tag}.whl',buf.getvalue()

def bundle():
    source=build()
    target=source.with_name(source.stem+'-arm64-offline.zip')
    hashes=[]
    wheels=[wheel(n) for n in PINS]
    with ZipFile(source) as src, ZipFile(target,'w') as dst:
        for entry in src.infolist():
            dst.writestr(entry,src.read(entry))
        for filename,data in wheels:
            hashes.append(hashlib.sha256(data).hexdigest()+'  '+filename)
            dst.writestr(ZipInfo('SQL-Optimizer/wheels/'+filename),data)
        dst.writestr(ZipInfo('SQL-Optimizer/wheels/SHA256SUMS'),'\n'.join(hashes)+'\n')
    return target

if __name__=='__main__':
    print(bundle())
