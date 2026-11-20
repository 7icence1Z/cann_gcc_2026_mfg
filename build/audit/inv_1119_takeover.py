# -*- coding: utf-8 -*-
"""Inventory: md5 + sizes of the v273/v299..v304 four uploadable files, plus
a structural diff between v273 and its descendants on the kernel side."""
import hashlib, io, os, difflib

PKGS = ['v273-v202-lineowner', 'v299-output-k-fallback', 'v300-logical-ptr-length',
        'v301-pair-batch-gate', 'v302-multibatch-dma', 'v303-point-batch-labels',
        'v304-csr-binding']
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def md5(p):
    return hashlib.md5(io.open(p, 'rb').read()).hexdigest()


print('%-26s %-9s %-9s %-9s %-9s %-9s' % ('package', 'kernel', 'host', 'tiling', 'key', 'kbytes'))
cache = {}
for p in PKGS:
    row, ok = [], True
    for f in FILES:
        fp = os.path.join('ops/radius', p, f)
        if os.path.exists(fp):
            h = md5(fp)
            cache[(p, f)] = io.open(fp, encoding='utf-8', newline='').read()
            row.append(h[:8])
        else:
            row.append('--------')
            ok = False
    ksize = len(cache.get((p, FILES[0]), '').encode('utf-8'))
    print('%-26s %s %8d' % (p, ' '.join('%-9s' % r for r in row), ksize))

base = 'v273-v202-lineowner'
print('\n=== kernel diff vs v273 (unified, context=0) ===')
for p in PKGS[1:]:
    key = (p, FILES[0])
    if key not in cache:
        print('\n%s: missing kernel' % p)
        continue
    d = list(difflib.unified_diff(cache[(base, FILES[0])].split('\n'),
                                  cache[key].split('\n'),
                                  fromfile=base, tofile=p, n=0, lineterm=''))
    changed = [x for x in d if x.startswith(('+', '-')) and not x.startswith(('+++', '---'))]
    print('\n--- %s vs %s : %d changed lines ---' % (p, base, len(changed)))
    for line in changed[:60]:
        print(line[:150])
    if len(changed) > 60:
        print('   ... (%d more)' % (len(changed) - 60))
