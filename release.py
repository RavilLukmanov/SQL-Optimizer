"""Build only reviewed paths from committed blobs, never from the working tree."""
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZipInfo

FILES = ['LICENSE','wheel_pins.py','preflight.py','SQL Optimizer.command','Prepare Offline.command','requirements.txt','START.md',
         'start.sh','stop.sh','docs/dictionary.sql','web/index.html','web/ui.js','web/style.css','web/evidence.js']
FILES += ['optimizer/'+m+'.py' for m in
          '__init__ advice analysis bench cases catalog compare importer server static_worker validation verify xplan'.split()]
FILES += ['docs/oracle-lab/'+f for f in
          'README.md advice.sql boundary.sql control.sql cte.sql duplicates.sql plan.txt probes.sql setup.sql trust.sql'.split()]

def build():
    rev = subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    out = Path('dist')
    out.mkdir(exist_ok=True)
    name = out/('SQL-Optimizer-'+rev[:8]+'.zip')
    with ZipFile(name,'w') as archive:
        for path in sorted(FILES):
            entry = ZipInfo('SQL-Optimizer/'+path)
            entry.create_system = 3
            entry.external_attr = (0o100755 if path.endswith(('.command','.sh')) else 0o100644)<<16
            archive.writestr(entry,subprocess.check_output(['git','show',rev+':'+path]))
    return name

if __name__=='__main__':
    print(build())
