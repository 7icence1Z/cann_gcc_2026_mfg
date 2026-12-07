"""Static red-line + change-surface report for a radius package (no NPU needed).

usage: devlab9502_static.py <pkg> [<pkg> ...]
"""
import difflib
import os
import re
import sys

BASE = os.path.join('ops', 'radius')
REF = 'v2136-c2-thin-unlock'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
PATS = [
    ('PRINTF', r'PRINTF'),
    ('printf', r'\bprintf\s*\('),
    ('getenv', r'getenv\s*\('),
    ('SyncAll', r'SyncAll'),
    ('SyncAll(non-core)', r'AscendC::SyncAll\s*\(\s*\)'),
    ('Muls<int32', r'Muls\s*<\s*int32'),
    ('Muls<int64', r'Muls\s*<\s*int64'),
    ('Duplicate<int64', r'Duplicate\s*<\s*int64'),
    ('Select(', r'\bSelect\s*\('),
    ('float(unsigned)', r'\(float\)\s*\(\s*[A-Za-z_][\w\.\[\]]*\s*[\)]'),
    ('noinline', r'__attribute__\s*\(\(\s*noinline'),
    ('workspace_set', r'GetWorkspaceSizes'),
    ('AIV_ONLY', r'AIV_ONLY'),
    ('GetCoreNumAiv', r'GetCoreNumAiv'),
    ('USE_CSR', r'USE_CSR'),
    ('RadiusGlobalCSR', r'RadiusGlobalCSR'),
    ('DataCopyPad', r'DataCopyPad'),
    ('GatherMask', r'GatherMask'),
    ('sort_mrsort', r'MrgSort|Sort32'),
]


def read(pkg, f):
    p = os.path.join(BASE, pkg, f)
    if not os.path.exists(p):
        return None
    with open(p, 'r', encoding='utf-8', errors='replace') as fh:
        return fh.read()


def main():
    pkgs = sys.argv[1:] or ['v2155-csr-fold-vec']
    ref = {f: read(REF, f) for f in FILES}
    for pkg in pkgs:
        print('=' * 78)
        print('PKG', pkg)
        for f in FILES:
            cur = read(pkg, f)
            if cur is None:
                print('  MISSING', f)
                continue
            r = ref.get(f)
            if r is None:
                print('  no-ref ', f, len(cur))
                continue
            if r == cur:
                print('  same    %-34s %7d B (== %s)' % (f, len(cur), REF))
                continue
            rl, cl = r.splitlines(), cur.splitlines()
            sm = difflib.SequenceMatcher(None, rl, cl, autojunk=False)
            ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
            added = removed = 0
            for tag, i1, i2, j1, j2 in ops:
                removed += i2 - i1
                added += j2 - j1
            print('  DIFF    %-34s %7d B -> %7d B  hunks=%d  +%d/-%d lines'
                  % (f, len(r), len(cur), len(ops), added, removed))
            if f == 'op_kernel/radius.cpp':
                for tag, i1, i2, j1, j2 in ops[:14]:
                    head = (cl[j1] if j1 < len(cl) else '').strip()[:110]
                    print('      @%d %s  +%d/-%d  %s'
                          % (i1 + 1, tag.upper(), j2 - j1, i2 - i1, head))
        print('  --- pattern census (ref -> pkg) ---')
        for name, pat in PATS:
            cr = sum(len(re.findall(pat, ref[f] or '')) for f in FILES)
            cc = sum(len(re.findall(pat, read(pkg, f) or '')) for f in FILES)
            mark = '  <<<' if cc != cr else ''
            print('    %-20s %4d -> %4d%s' % (name, cr, cc, mark))
        # workspace literal check
        for f in FILES:
            t = read(pkg, f) or ''
            for m in re.finditer(r'GetWorkspaceSizes[^;]{0,80};', t):
                print('    WS:', m.group(0).replace('\n', ' '))


main()
