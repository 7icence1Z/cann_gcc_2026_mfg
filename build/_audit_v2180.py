import re, sys, io

NEW = r'ops/radius/v2180-c4-g40/op_kernel/radius.cpp'
OLD = r'ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp'

t = open(NEW, encoding='utf-8').read()
lines = t.split('\n')

def show(name, pat, limit=60, flags=0):
    ms = [(i + 1, l.rstrip()) for i, l in enumerate(lines) if re.search(pat, l, flags)]
    print('== %s: %d' % (name, len(ms)))
    for ln, l in ms[:limit]:
        print('   L%-5d %s' % (ln, l.strip()[:170]))
    print()

show('And(', r'(?<![A-Za-z_])And\s*\(')
show('Select(', r'(?<![A-Za-z_])Select\s*\(')
show('CAST_FLOOR', r'CAST_FLOOR')
show('Duplicate<int64>', r'Duplicate\s*\([^;]*int64_t')
show('Muls<int32>', r'Muls\s*\([^;]*int32_t')
show('PRINTF/getenv', r'PRINTF|getenv|std::getenv')
show('syncAll', r'syncAll\s*\(|SyncAll\s*\(')
# unsigned -> float casts: (float)(  ... ) where inner begins with an unsigned-ish expr
show('float-cast of paren expr', r'\(float\)\s*\(', limit=200)
show('(float) of bare var', r'\(float\)[A-Za-z_]')
show('uint32_t decls', r'uint32_t\s+\w+\s*=', limit=200)
