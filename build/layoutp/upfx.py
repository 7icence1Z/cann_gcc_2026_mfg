# -*- coding: utf-8 -*-
"""把本地 fixture 目录传到 /workspace/dsh/lay/fx_<name>/（分块 gzip，WAF 安全）。

    python -X utf8 -B build/layoutp/upfx.py c7n1024 c7n1880
"""
import gzip
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'build'))
import _devlab  # noqa: E402

REM = '/workspace/dsh/lay'
CHUNK = 10000
FILES = ['x.bin', 'y.bin', 'ptrx.bin', 'ptry.bin', 'ref.bin', 'meta.txt']
FXSRC = ROOT / 'build' / '_v549ab' / 'fx'


def put(local, rel):
    raw = pathlib.Path(local).read_bytes()
    gz = gzip.compress(raw, 9)
    key = (rel + '.gz').replace('/', '_')
    n = 0
    for off in range(0, len(gz), CHUNK):
        r = _devlab.put_bytes(gz[off:off + CHUNK], '%s/up/%s.p%03d' % (REM, key, n))
        if 'err' in r:
            raise RuntimeError('put %s failed: %s' % (rel, r['err']))
        n += 1
    print('  %-22s %6d B -> gz %5d / %d chunk  md5=%s'
          % (rel, len(raw), len(gz), n, hashlib.md5(raw).hexdigest()))


def main(argv):
    _devlab.sh('mkdir -p %s/up' % REM, timeout=60)
    for fx in argv:
        d = FXSRC / fx
        if not d.is_dir():
            print('NO LOCAL FX %s' % d)
            continue
        _devlab.sh('mkdir -p %s/fx_%s' % (REM, fx), timeout=60)
        for f in FILES:
            put(d / f, 'fx_%s/%s' % (fx, f))
        r = _devlab.sh('ls -l %s/fx_%s' % (REM, fx), timeout=60)
        print(r.get('out', '').strip())
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
