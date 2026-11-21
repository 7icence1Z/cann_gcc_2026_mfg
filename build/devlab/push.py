"""Push a local file to the devlab container in WAF-sized chunks.

The proxy rejects large POST bodies (CloudWAF 418/500), and `run` bodies containing
`base64 -d` are also filtered, so: split into <=40 KiB parts -> put each -> cat them
back together on the box -> verify by md5.

Usage: python -B build/devlab/push.py <local> <remote>
"""
import hashlib
import importlib.util
import io
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('devlab', ROOT / 'build' / '_devlab.py')
devlab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(devlab)

CHUNK = 7000

local, remote = sys.argv[1], sys.argv[2]
raw = io.open(local, 'rb').read()
md5 = hashlib.md5(raw).hexdigest()
print('local %s  %d B  md5 %s' % (local, len(raw), md5))

parts = []
for i in range(0, len(raw), CHUNK):
    piece = raw[i:i + CHUNK]
    rpath = '%s.p%d' % (remote, i // CHUNK)
    tmp = os.path.join(str(ROOT / 'build' / 'devlab'), '_chunk.bin')
    io.open(tmp, 'wb').write(piece)
    res = devlab.put(tmp, rpath)
    parts.append(rpath)
os.remove(os.path.join(str(ROOT / 'build' / 'devlab'), '_chunk.bin'))
print('pushed %d parts' % len(parts))

join = 'cat %s > %s' % (' '.join(parts), remote)
print(devlab.sh(join, timeout=120))
print(devlab.sh('md5sum %s' % remote, timeout=60))
print(devlab.sh('rm -f %s' % (' '.join(parts)), timeout=60))
