"""Package original, hash-pinned upstream wheels from a supplied directory."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile, ZipInfo
from release import build
from wheel_pins import WHEELS


def verified_wheels(folder):
    folder = Path(folder)
    if {p.name for p in folder.glob("*.whl")} != set(WHEELS):
        raise ValueError("Supply exactly the two pinned original arm64 wheels.")
    for name, digest in sorted(WHEELS.items()):
        path = folder / name
        if path.is_symlink() or not path.is_file():
            raise ValueError("Not a regular wheel: " + name)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Wheel SHA-256 mismatch: " + name)
        yield name, data


def bundle(folder):
    wheels = list(verified_wheels(folder))
    source = build()
    target = source.with_name(source.stem+'-arm64-offline.zip')
    with ZipFile(source) as src, ZipFile(target,'w') as dst:
        for entry in src.infolist():
            dst.writestr(entry,src.read(entry))
        hashes = []
        for filename,data in wheels:
            hashes.append(WHEELS[filename]+'  '+filename)
            dst.writestr(ZipInfo('SQL-Optimizer/wheels/'+filename),data)
        dst.writestr(ZipInfo('SQL-Optimizer/wheels/SHA256SUMS'),'\n'.join(hashes)+'\n')
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheels', type=Path, help='Directory of approved original PyPI wheels')
    print(bundle(parser.parse_args().wheels))
