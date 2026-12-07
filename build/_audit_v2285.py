import pathlib, difflib

pkg = pathlib.Path('ops/radius/v2285-c3-c6-combo')
print('=== FILES ===')
tot = 0
for p in sorted(pkg.rglob('*')):
    if p.is_file():
        b = p.read_bytes()
        crlf = b.count(b'\r\n')
        rel = p.relative_to(pkg).as_posix()
        print(f'{rel}: {len(b)} B, CRLF={crlf}')
        if rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp', 'op_kernel/radius.cpp'):
            tot += len(b)
print(f'UPLOAD-4 TOTAL: {tot} B')

src = (pkg / 'op_kernel/radius.cpp').read_text(encoding='utf-8')
for tok in ['PRINTF', 'printf(', 'fprintf', 'stdio', 'stderr', 'cerr', 'cout', 'getenv', 'ArithProgression', 'Duplicate<int64_t>']:
    hits = [i + 1 for i, l in enumerate(src.splitlines()) if tok in l]
    if hits:
        print(f'FORBIDDEN {tok}: {hits}')

a = pathlib.Path('ops/radius/v2278-c6-rowdirect/op_kernel/radius.cpp').read_text(encoding='utf-8').splitlines()
b = src.splitlines()
print('=== DIFF vs v2278 (should be only v2281 + segA=false) ===')
for line in difflib.unified_diff(a, b, fromfile='v2278', tofile='v2285', n=2):
    print(line)
