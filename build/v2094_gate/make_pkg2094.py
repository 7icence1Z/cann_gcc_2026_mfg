#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Build ops/radius/v2094-us4-qvs-l1-fix from parent v2072-t11-combo.

Unique variables vs parent (T19 post-mortem: c4 WA ⇒ L2b reverted):
  host  L1   cap = min(20, ceil(m/2)) for !wide_axis      (T19 proven: c2 -0.32 µs)
  host  L2a  tiling->spin = 0u                            (field was never written)
  kern  L2c  DD==2 mask Duplicate hoisted before PIPE_ALL
  kern  q-vs compaction segment batched (3*rem -> 3 barriers)
  kern  entry block = PARENT, byte for byte (tvIgn/tvQblk eager, tilUb inside the block)
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2093-us4-qvs-l1')      # L1/L2a/L2c/q-vs already applied
DST = os.path.join(ROOT, 'ops', 'radius', 'v2094-us4-qvs-l1-fix')
PAR = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')

FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

SUBS = [
    # ---- 1) declaration list: restore tvIgn / tvQblk, move tilUb back inside the block ----
    ("""    uint32_t tvFp16;
    // [v2093 · L2b] `tvIgn` / `tvQblk` 不再在这里声名/预读：只有快路真要进臂（读 7）或
    //   回退真要建 `tiling_data`（读 7 与 11）时才读。`tilUb` 提到块外，回退分支仍可读。
    uint32_t tvSpin;
    float tvR2;
    float tvR;

    LocalTensor<uint32_t> tilUb(TPosition::VECCALC, 0u, 16u);   // [v2093 L2b] 提到块外
    {
        GlobalTensor<uint32_t> tilGm;""",
     """    uint32_t tvFp16;
    uint32_t tvIgn;
    uint32_t tvSpin;
    uint32_t tvQblk;
    float tvR2;
    float tvR;

    {
        LocalTensor<uint32_t> tilUb(TPosition::VECCALC, 0u, 16u);
        GlobalTensor<uint32_t> tilGm;"""),

    # ---- 2) eager reads: restore slot 7 and slot 11 right after the MTE2_S wait ----
    ("""        tvFp16 = tilUb.GetValue(6u);
        union { uint32_t u; float f; } cvR2;""",
     """        tvFp16 = tilUb.GetValue(6u);
        tvIgn  = tilUb.GetValue(7u);
        union { uint32_t u; float f; } cvR2;"""),

    ("""        tvSpin = tilUb.GetValue(10u);
    }""",
     """        tvSpin = tilUb.GetValue(10u);
        tvQblk = tilUb.GetValue(11u);
    }"""),

    # ---- 3) arm: read the eager scalar instead of a late UB read ----
    ("""                    const uint32_t ignW = tilUb.GetValue(7u);   // [v2093 L2b] 只在真进臂时读
                    RadiusCoreArgs fa;""",
     """                    RadiusCoreArgs fa;"""),

    ("fa.ignSame = (ignW != 0u);", "fa.ignSame = (tvIgn != 0u);"),

    # ---- 4) fallback tiling build: eager scalars again ----
    ("    tiling_data.ignoreSame = tilUb.GetValue(7u);   // [v2093 L2b] 回退路径才读",
     "    tiling_data.ignoreSame = tvIgn;"),

    ("    tiling_data.qblk       = tilUb.GetValue(11u); // [v2093 L2b] 回退路径才读",
     "    tiling_data.qblk       = tvQblk;"),
]


def rtext(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def main():
    os.makedirs(os.path.join(DST, 'op_host'), exist_ok=True)
    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)
    for rel in FILES:
        t = rtext(os.path.join(SRC, rel))
        if rel == 'op_kernel/radius.cpp':
            for i, (a, b) in enumerate(SUBS):
                n = t.count(a)
                assert n == 1, 'sub%d matched %d times' % (i, n)
                t = t.replace(a, b)
            assert 'v2093 L2b' not in t and 'tvIgn' in t and 'tvQblk' in t
            # 入口块必须与父包逐字相同
            p = rtext(os.path.join(PAR, rel))
            i0 = p.index('    uint32_t tvN;')
            j0 = p.index('#ifdef RADIUS_HAVE_VEC', i0)
            i1 = t.index('    uint32_t tvN;')
            j1 = t.index('#ifdef RADIUS_HAVE_VEC', i1)
            assert p[i0:j0] == t[i1:j1], '入口块仍与父包不同'
            # 回退建表 12 行也必须与父包逐字相同
            p2 = p.index('    RadiusTilingData tiling_data;')
            t2 = t.index('    RadiusTilingData tiling_data;')
            assert p[p2:p2 + 900] == t[t2:t2 + 900], '回退建表与父包不同'
        with io.open(os.path.join(DST, rel), 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)

    tot = 0
    for rel in FILES:
        b = open(os.path.join(DST, rel), 'rb').read()
        tot += len(b)
        print('%-34s %8d B  md5=%s  CRLF=%d' %
              (rel, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
    print('TOTAL = %d B (limit 399360, margin %d)' % (tot, 399360 - tot))


if __name__ == '__main__':
    main()
