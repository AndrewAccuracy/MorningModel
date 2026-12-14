"""Lossless cold storage for completed editorial snapshots."""
import gzip
import os
import time
from pathlib import Path
from tempfile import NamedTemporaryFile


def read_audit(path):
    if path.suffix == '.gz' or not path.exists():
        file = path if path.suffix == '.gz' else path.with_suffix('.json.gz')
        return gzip.decompress(file.read_bytes()).decode('utf-8')
    return path.read_text(encoding='utf-8')


def compress(root, dry_run=False):
    count = saved = 0
    directory = root / 'outputs/editorial'
    if directory.is_symlink() or directory.parent.is_symlink():
        return
    for path in directory.rglob('audit.json'):
        if path.is_symlink() or not path.is_file() or path.resolve() != path:
            continue
        stat = path.stat()
        target = path.with_suffix('.json.gz')
        if stat.st_mtime > time.time() - 86400 or target.exists() or target.is_symlink():
            continue
        raw = path.read_bytes()
        packed = gzip.compress(raw, compresslevel=6, mtime=0)
        if len(packed) >= len(raw):
            continue
        if not dry_run:
            with NamedTemporaryFile(dir=path.parent) as tmp:
                tmp.write(packed)
                tmp.flush()
                os.fsync(tmp.fileno())
                os.link(tmp.name, target)
            os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            if gzip.decompress(target.read_bytes()) != raw:
                raise ValueError(f'Failed verification: {target}')
            if path.stat().st_mtime_ns != stat.st_mtime_ns or path.read_bytes() != raw:
                continue
            path.unlink()
        count += 1
        saved += len(raw) - len(packed)
    print('Would compress' if dry_run else 'Compressed',count,'snapshots, savings',saved,'bytes')


if __name__ == '__main__':
    compress(Path(__file__).resolve().parents[1])
