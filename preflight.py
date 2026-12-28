import hashlib
import platform
from pathlib import Path
import sys

if sys.version_info[:2] != (3,12) or sys.implementation.name!='cpython':
    sys.exit('Требуется CPython 3.12.')
if sys.argv[1:] == ['installed']:
    from importlib.metadata import version, PackageNotFoundError
    try:
        if version('duckdb')!='2.0.1' or version('sqlglot')!='30.41.0':
            sys.exit('Нужны DuckDB 2.0.1 и SQLGlot 30.41.0.')
        import duckdb, sqlglot
    except (PackageNotFoundError, ImportError, OSError):
        sys.exit('Не удалось загрузить библиотеки. Проверьте архитектуру и разрешения, см. START.md.')
else:
    if sys.platform!='darwin' or platform.machine()!='arm64' or int(platform.mac_ver()[0].split('.')[0])<11:
        sys.exit('Нужны macOS 11+ и Python arm64 без Rosetta.')
    folder=Path('wheels')
    names=['duckdb-2.0.1-cp312-abi3-macosx_11_0_arm64.whl','sqlglot-30.41.0-py3-none-any.whl']
    if sorted(x.name for x in folder.glob('*.whl'))!=names:
        sys.exit('В папке wheels нужны только '+', '.join(names))
    sums=folder/'SHA256SUMS'
    expected=''.join(hashlib.sha256((folder/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in names)
    if not sums.is_file() or sums.read_bytes()!=expected.encode():
        sys.exit('Проверка SHA256SUMS не пройдена. Используйте свежую проверенную распаковку.')
