import hashlib
import platform
from pathlib import Path
import sys
import runpy

# Isolated mode (-I) intentionally excludes the script directory from imports.
WHEELS = runpy.run_path(str(Path(__file__).resolve().with_name("wheel_pins.py")))["WHEELS"]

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
    names = sorted(WHEELS)
    if sorted(x.name for x in folder.glob('*.whl')) != names:
        sys.exit('В папке wheels нужны только '+', '.join(names))
    sums = folder/'SHA256SUMS'
    if any((folder/n).is_symlink() or hashlib.sha256((folder/n).read_bytes()).hexdigest() != WHEELS[n] for n in names):
        sys.exit('Хеш оригинального wheel не совпадает. Используйте разрешённые оригинальные пакеты.')
    expected = ''.join(WHEELS[n]+'  '+n+'\n' for n in names)
    if not sums.is_file() or sums.read_bytes()!=expected.encode():
        sys.exit('Проверка SHA256SUMS не пройдена. Используйте свежую проверенную распаковку.')
