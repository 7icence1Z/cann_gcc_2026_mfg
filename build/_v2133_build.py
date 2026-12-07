# -*- coding: utf-8 -*-
"""[v2133] build: ops/radius/v2133-c6-ubgrid/op_kernel/radius.cpp
        = v2125-us4-c8unlock-div32 kernel (byte-identical copy) + the single variable:
          transplant the v2036-c6-ubxband 1-D x-bucket UB-CSR narrow-band arm.

Unique variable (file + line):
  op_kernel/radius.cpp
    (a) insert, byte-for-byte, v2036-c6-ubxband L3145..L3686 (542 lines) before `RadiusUbDirect`:
        `RadiusC6UbXBand<DD,FP16>` + helpers `RadiusXbRoundTo` / `RadiusXbIdx` / `RadiusXbBid`.
        Not one byte changed, so the 13/13 per-slot proof in
        build/v2036_c6_ubxband/test_ubxband40.py transfers directly.
    (b) add 3 dispatch lines inside `RadiusRunRange`'s c6 dispatch block, before the
        `RadiusUbDirect` call, wrapped in `if constexpr (!USE_CSR)` so USE_CSR==1
        instances do NOT instantiate the arm (byte-identical codegen to the parent).
  op_host/radius.cpp / op_kernel/radius_tiling.h / op_kernel/tiling_key_radius.h
    untouched: the arm is gated entirely kernel-side by fail-closed checks.

Why it ports cleanly: the v2036 arm is self-contained (no `RadiusCsrUB`, no ProbeHook,
no sorting family); it only needs `RadiusCoreArgs`, `a.bid/bn`, `RadiusLoadPoint`
and standard AscendC primitives (checked).

Usage: python -X utf8 -B build/_v2133_build.py
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PARENT = 'v2125-us4-c8unlock-div32'
DONOR = 'v2036-c6-ubxband'
PKG = 'v2133-c6-ubgrid'

# v2036 arm line range, 1-based inclusive. L3145 = first line of the arm comment
# block, L3686 = the closing brace of `RadiusC6UbXBand`.
ARM_L0, ARM_L1 = 3145, 3686

DISPATCH = [
    '        // ===== [v2133 only-variable] c6 1-D x-bucket UB-CSR narrow-band arm',
    '        //   (byte-for-byte transplant of v2036-c6-ubxband). c6 signature:',
    '        //   DD==2 && !FP16 && !seg && bx==1 && by==1 && n in [512,8192]',
    '        //   && k in [1,32] && k%8!=0. The fail-closed gate (incl. a.ignSame and the',
    '        //   32 B entry-alignment checks) lives INSIDE RadiusC6UbXBand.',
    '        //   Guarded by `!USE_CSR` so CSR instances keep byte-identical codegen.',
    '        if constexpr (!USE_CSR) {',
    '            if (RadiusC6UbXBand<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
    '        }',
]


def main():
    pp = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
    dp = os.path.join(ROOT, 'ops', 'radius', DONOR, 'op_kernel', 'radius.cpp')
    op = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

    par = io.open(pp, encoding='utf-8', newline='').read()
    don = io.open(dp, encoding='utf-8', newline='').read()
    if '\r\n' in par or '\r\n' in don:
        raise SystemExit('parent/donor contains CRLF, investigate first')

    plines = par.split('\n')
    dlines = don.split('\n')
    arm = dlines[ARM_L0 - 1:ARM_L1]
    if not arm[0].lstrip().startswith('//'):
        raise SystemExit('arm first line is not a comment: %r' % arm[0][:80])
    if 'RadiusC6UbXBand' not in '\n'.join(arm):
        raise SystemExit('arm does not contain RadiusC6UbXBand')
    if arm[-1].strip() != '}':
        raise SystemExit('arm last line is not } : %r' % arm[-1][:80])

    # ---------- (a) insert the arm ----------
    idx = [i for i, l in enumerate(plines) if 'bool RadiusUbDirect(const RadiusCoreArgs' in l]
    if len(idx) != 1:
        raise SystemExit('RadiusUbDirect definition anchor not unique: %r' % idx)
    sig = idx[0]
    # walk back over the `template <...>` line and the banner comment block that
    # belong to RadiusUbDirect, so the arm lands above them (not between them).
    b = sig
    while b - 1 >= 0 and (plines[b - 1].strip() == ''
                          or plines[b - 1].lstrip().startswith('template <')
                          or plines[b - 1].lstrip().startswith('//')):
        b -= 1
    print('[v2133] arm insertion point = 1-based L%d (RadiusUbDirect signature L%d)'
          % (b + 1, sig + 1))

    banner = [
        '// ===== [v2133 only-variable] c6 1-D x-bucket UB-CSR narrow-band arm:',
        '//   byte-for-byte transplant of v2036-c6-ubxband L%d..L%d.' % (ARM_L0, ARM_L1),
        '//   That arm passed 13/13 per-slot vs scalar golden on this machine at bn=40',
        '//   (build/v2036_c6_ubxband/test_ubxband40.py). Nothing inside it was edited.',
        '',
    ]
    new = plines[:b] + banner + arm + [''] + plines[b:]

    # ---------- (b) insert the dispatch ----------
    hit = 'if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
    ii = [i for i, l in enumerate(new) if l.strip() == hit]
    if len(ii) != 1:
        raise SystemExit('dispatch anchor not unique: %r' % ii)
    k = ii[0]
    new = new[:k] + DISPATCH + new[k:]
    print('[v2133] dispatch inserted before 1-based L%d' % (k + 1))

    out = '\n'.join(new)
    os.makedirs(os.path.dirname(op), exist_ok=True)
    with io.open(op, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)

    # ---------- self-check ----------
    nb_ = len(out.encode('utf-8'))
    crlf = out.count('\r\n')
    tot = nb_
    for o in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
              'op_kernel/tiling_key_radius.h']:
        tot += os.path.getsize(os.path.join(ROOT, 'ops', 'radius', PKG, o))
    print('[v2133] kernel = %d B (parent %d B, delta %+d B)'
          % (nb_, len(par.encode('utf-8')), nb_ - len(par.encode('utf-8'))))
    print('[v2133] 4 files total = %d / 390000 B (headroom %d)' % (tot, 390000 - tot))
    print('[v2133] CRLF = %d (must be 0)' % crlf)
    print('[v2133] lines = %d (parent %d)' % (out.count('\n') + 1, par.count('\n') + 1))
    n_arm = out.count('RadiusC6UbXBand')
    occ = [i + 1 for i, l in enumerate(out.split('\n')) if 'RadiusC6UbXBand' in l]
    print('[v2133] RadiusC6UbXBand at lines %r' % (occ,))
    print('        (expect 4: banner + arm header + definition + dispatch)')
    for bad in ['\x0b', '\x08', '\x00']:
        if bad in out:
            raise SystemExit('illegal control char %r' % bad)
    if crlf != 0:
        raise SystemExit('CRLF != 0')
    if tot > 390000:
        raise SystemExit('4 files exceed 390 KB')
    if n_arm != 4:
        raise SystemExit('RadiusC6UbXBand count abnormal: %d' % n_arm)
    print('RESULT(build v2133): OK')


if __name__ == '__main__':
    main()
