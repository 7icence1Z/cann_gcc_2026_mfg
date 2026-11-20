import hashlib, pathlib

WORDS = ('PRINTF', 'printf', 'getenv', 'GetEnv')
for p in ['v202-faithful', 'v203-equalbatch', 'v204-emeter-faithful',
          'v205-row1local', 'v206-localboth']:
    d = pathlib.Path('ops/radius') / p
    k = d / 'op_kernel' / 'radius.cpp'
    b = k.read_bytes()
    up = [d / 'op_kernel' / 'radius_tiling.h',
          d / 'op_kernel' / 'tiling_key_radius.h',
          d / 'op_host' / 'radius.cpp', k]
    tot = sum(x.stat().st_size for x in up)
    crlf = sum(x.read_bytes().count(b'\r\n') for x in up)
    txt = b.decode('utf-8', 'replace')
    bad = [w for w in WORDS if w in txt]
    files = sorted(x.name for x in d.rglob('*') if x.is_file())
    print('%-22s kernel=%s %6dB upload=%6dB CRLF=%d files=%d bad=%s'
          % (p, hashlib.md5(b).hexdigest()[:8], len(b), tot, crlf, len(files), bad or '-'))
