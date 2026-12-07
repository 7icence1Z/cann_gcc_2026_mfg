#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Build ops/radius/v2095-combo-qbt-us4 = v2072-t11-combo + (v2091 CSR QBT) + (v2094 L1/L2c/q-vs, WITHOUT L2a).

Exactly two proven/verified optimizations are merged onto the clean parent:
  [T2 · v2091-f1-qbt-csr]  op_kernel RadiusGlobalCSR stage-5 CSR QBT
                           (TbB 4->16 + partial tail batch + batched GatherMask with one V->S)
  [T4 · v2094-us4-qvs-l1-fix] MINUS L2a:
        host  L1   cap = min(20, ceil(m/2)) for !wide_axis      (NOT L2a `tiling->spin = 0u`)
        kern  L2c  DD==2 mask Duplicate hoisted before PIPE_ALL
        kern  q-vs compaction segment batched (3*rem -> 3 barriers)

Explicitly NOT included:
  * L2a (`tiling->spin = 0u`)  => host lines 137..142 stay byte-identical to v2072
  * L2b (kernel entry late reads) => kernel entry block byte-identical to v2072
  * radius_tiling.h / tiling_key_radius.h byte-identical to v2072

The build is a three-way merge done by *content anchors*, not line numbers, and it proves
both directions:
    new.replace(newA, oldA) ... == v2094 kernel      (=> nothing but the CSR hunk was added)
    diff(new, v2091) lives only in RadiusSmallDirect / the V2093_QVPROBE block
"""
import difflib
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAR = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')
T2 = os.path.join(ROOT, 'ops', 'radius', 'v2091-f1-qbt-csr')
T4 = os.path.join(ROOT, 'ops', 'radius', 'v2094-us4-qvs-l1-fix')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2095-combo-qbt-us4')

FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

PB_ANCHOR = '                    PipeBarrier<PIPE_ALL>();          // S 写 `rw` / V 写 `row32` -> 读\n'
W_ANCHOR = '                    const int32_t w = nb * as;\n'


def rtext(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def one(t, s, what):
    n = t.count(s)
    assert n == 1, '%s: matched %d times (want 1)' % (what, n)


def build_host():
    h72 = rtext(os.path.join(PAR, 'op_host/radius.cpp'))
    h94 = rtext(os.path.join(T4, 'op_host/radius.cpp'))
    # ---- revert ONLY the L2a block; everything else (L1) is taken from v2094 byte for byte ----
    L2A = '        // ---- [v2093 · L2a]'
    NEXT = '\n\n        // ---- [v325] 查询分块宽度'
    i0 = h94.index(L2A)
    j0 = h94.index(NEXT, i0)
    l2a = h94[i0:j0]
    SPIN = '        uint32_t spin = 0u;'
    i1 = h72.index(SPIN)
    j1 = h72.index(NEXT, i1)
    spin = h72[i1:j1]
    assert 'tiling->spin' in l2a and 'tiling->spin' not in spin
    assert 'uint32_t mw' in spin
    one(h94, l2a, 'v2094 L2a block')
    out = h94.replace(l2a, spin)
    # ---- proof 1: vs parent the ONLY difference is the L1 insertion (comment block + if block) ----
    oo, nn = h72.split('\n'), out.split('\n')
    ops = [op for op in difflib.SequenceMatcher(None, oo, nn, autojunk=False).get_opcodes()
           if op[0] != 'equal']
    assert all(op[0] == 'insert' for op in ops), 'host diff vs parent must be insertion-only'
    added = [line for op in ops for line in nn[op[3]:op[4]]]
    i = h94.index('        // ===== [v2093 · L1]')
    j = h94.index('        int32_t cap = wide_axis ? block_dim : 20;')
    k = h94.index('        if (!wide_axis) {')
    m = h94.index('        if (cap < block_dim)', k)
    want = (h94[i:j] + h94[k:m]).rstrip('\n').split('\n')
    assert added == want, 'host added lines != the L1 block\n got: %r\nwant: %r' % (added, want)
    L1_N = len(want)
    # ---- proof 2: parent lines 137..142 appear verbatim ----
    keep = '\n'.join(h72.split('\n')[136:142])
    assert keep in out, 'parent lines 137..142 not byte-identical'
    print('  host: insertion-only vs parent, exactly the L1 block (%d lines); '
          'parent L137..142 byte-identical; L2a absent' % L1_N)
    return out


def build_kernel():
    k72 = rtext(os.path.join(PAR, 'op_kernel/radius.cpp'))
    k91 = rtext(os.path.join(T2, 'op_kernel/radius.cpp'))
    k94 = rtext(os.path.join(T4, 'op_kernel/radius.cpp'))

    # ---- hunk A: TbB cap 4 -> 16 ----
    oldA = '                if (TbB > 4) { TbB = 4; }\n'
    newA = k91[k91.index('                if (TbB > 16) { TbB = 16; }'):
               k91.index('\n', k91.index('                if (TbB > 16) { TbB = 16; }')) + 1]
    assert newA.count('\n') == 1 and '4 → 16' in newA
    one(k72, oldA, 'hunk A old'); one(k91, newA, 'hunk A new'); one(k94, oldA, 'hunk A in base')

    # ---- hunk B: partial tail batch + probe ----
    B0 = '                    int32_t nb = ((qm - q) >= TbB) ? TbB : 1;\n'
    B1 = '                    int32_t nb = qm - q;'
    b_old_s = k72.index(B0)
    b_old_e = k72.index(W_ANCHOR, b_old_s)
    b_new_s = k91.index(B1)
    b_new_e = k91.index(W_ANCHOR, b_new_s)
    oldB, newB = k72[b_old_s:b_old_e], k91[b_new_s:b_new_e]
    assert 'if (nb > 4) { nb = 4; }' in oldB and 'if (nb > 4)' not in newB
    assert 'RadiusProbeHook(13, nb)' in newB and '#endif' in newB
    one(k72, oldB, 'hunk B old'); one(k91, newB, 'hunk B new'); one(k94, oldB, 'hunk B in base')

    # ---- hunk C: batched GatherMask + one V->S, no tail scalar -1 refill ----
    C0 = '                    int32_t nk2[4]; int32_t nkA[4];\n'
    C1 = '                    if (spOK) {\n                        // ===== [v2091 · QBT] 批内'
    c_old_s = k72.index(C0)
    c_old_e = k72.index(PB_ANCHOR, c_old_s)
    c_new_s = k91.index(C1)
    c_new_e = k91.index(PB_ANCHOR, c_new_s)
    oldC, newC = k72[c_old_s:c_old_e], k91[c_new_s:c_new_e]
    assert 'TOP-1b' in oldC and 'TOP-1b' not in newC
    assert 'Duplicate(u.dd, -1.0f, (uint32_t)w);' in newC
    assert 'uint64_t nhv[16];' in newC
    assert newC.rstrip().endswith('// S 写 `rw` / V 写 `row32` -> 读') is False
    one(k72, oldC, 'hunk C old'); one(k91, newC, 'hunk C new'); one(k94, oldC, 'hunk C in base')

    # ---- apply onto the v2094 base ----
    out = k94
    for o, n in ((oldA, newA), (oldB, newB), (oldC, newC)):
        one(out, o, 'merge target')
        out = out.replace(o, n)

    # ---- proof 1 (reverse): strip the CSR hunk => byte-identical to the v2094 base ----
    back = out
    for o, n in ((oldA, newA), (oldB, newB), (oldC, newC)):
        one(back, n, 'reverse target')
        back = back.replace(n, o)
    assert back == k94, 'reverse merge != v2094 base (extra change leaked)'

    # ---- proof 2: diff vs v2091 lives only in RadiusSmallDirect / the QVPROBE block ----
    cl = out.split('\n')
    start = out.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,')
    ks = out[:start].count('\n')
    rest = out[start:]
    ke = ks + [i for i, l in enumerate(rest.split('\n')) if l.startswith('template <')][0]
    pa = out[:out.index('#ifdef V2093_QVPROBE')].count('\n')
    i0 = out.index('#ifdef V2093_QVPROBE')
    pb = out[:i0 + out[i0:].index('#endif')].count('\n') + 2
    bad = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
            None, k91.split('\n'), cl, autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        for j in range(j1, j2):
            if not (ks <= j <= ke or pa <= j <= pb):
                bad += 1
                print('  ❌ unexpected change vs v2091 at L%d: %s' % (j + 1, cl[j][:90]))
    assert bad == 0, 'changes vs v2091 leak outside RadiusSmallDirect/QVPROBE'
    print('  kernel: CSR hunk = 3 splices; reverse-merge == v2094 byte for byte; '
          'diff vs v2091 confined to RadiusSmallDirect(L%d-%d)/probe(L%d-%d)' % (ks + 1, ke + 1, pa + 1, pb + 1))

    # ---- proof 3: entry block + fallback tiling build byte-identical to parent ----
    for a, b in ((k72, out),):
        i0 = a.index('    uint32_t tvN;'); j0 = a.index('#ifdef RADIUS_HAVE_VEC', i0)
        i1 = b.index('    uint32_t tvN;'); j1 = b.index('#ifdef RADIUS_HAVE_VEC', i1)
        assert a[i0:j0] == b[i1:j1], 'kernel entry block differs from parent'
        p2 = a.index('    RadiusTilingData tiling_data;'); t2 = b.index('    RadiusTilingData tiling_data;')
        assert a[p2:p2 + 900] == b[t2:t2 + 900], 'fallback tiling build differs from parent'
    assert 'tiling->spin' not in out
    print('  kernel: entry block + fallback tiling build byte-identical to parent; no L2a/L2b')
    return out


def main():
    os.makedirs(os.path.join(DST, 'op_host'), exist_ok=True)
    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)
    print('== build %s ==' % os.path.relpath(DST, ROOT))
    out = {'op_host/radius.cpp': build_host(), 'op_kernel/radius.cpp': build_kernel()}
    # two tiling headers: byte-identical to parent
    for rel in FILES[2:]:
        out[rel] = rtext(os.path.join(PAR, rel))
    for rel in FILES:
        with io.open(os.path.join(DST, rel), 'w', encoding='utf-8', newline='\n') as f:
            f.write(out[rel])
    tot = 0
    for rel in FILES:
        b = open(os.path.join(DST, rel), 'rb').read()
        tot += len(b)
        print('%-34s %8d B  md5=%s  CRLF=%d' % (rel, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
    print('TOTAL = %d B (limit 399360, margin %d)' % (tot, 399360 - tot))
    assert tot < 399360


if __name__ == '__main__':
    main()
