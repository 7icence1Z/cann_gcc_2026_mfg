# -*- coding: utf-8 -*-
"""c3 形状 fixture 的**差分 + 逐核对拍器**（复用 `run_suite.build_exe` 的完整 TU，含 `MTE2_S` 等补丁）。

为什么要它（AGENTS §9-⑳ 的「机制触发次数」）：
  ① 我那条 102 例套件里**没有 c3 形状**（fp16 ∧ D=2 ∧ 单批 ∧ by<=1）
     ⇒ 新分支零覆盖，102/102 全绿只等于「旧路自比旧路」；
  ② 用**变异体**（c3 档故意少扫一半点）反证：变异体与父包不同 ⇒ 这个 fixture 真的走到新分支；
     相同 ⇒ fixture 没走到，本条读数作废。

c3 形状取值：n=16540（双插桩）、m=346（`v2337` 尺，±2×）、D=2、k=32（题面 L279 默认）、fp16、稀疏 half=400。
用法: python -B -X utf8 build/uslean2/c3diff.py <包名> [...] [--bn=40] [--m=346] [--k=32] [--n=16540]
"""
import importlib.util
import os
import sys
import time
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (os.path.join(ROOT, 'build', 'research', '2dtile'),
          os.path.join(ROOT, 'build', 'v2202_suite')):
    if p not in sys.path:
        sys.path.insert(0, p)

import ab2dt as ab            # noqa: E402
import run_suite as rs        # noqa: E402

OUTD = rs.OUTD
rs.ab.CASE = os.path.join(OUTD, '_case_c3d_%d.txt' % os.getpid())


def parse_out(raw):
    txt = raw.decode('utf-8', 'replace') if isinstance(raw, (bytes, bytearray)) else raw
    toks = txt.split()
    E = int(toks[0])
    return np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, E)


def main(argv):
    bn, n, m, k = 40, 16540, 346, 32
    r, hf = 1.00, 400
    names = []
    for a in argv[1:]:
        if a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
        elif a.startswith('--n='):
            n = int(a.split('=', 1)[1])
        elif a.startswith('--m='):
            m = int(a.split('=', 1)[1])
        elif a.startswith('--r='):
            r = float(a.split('=', 1)[1])
        elif a.startswith('--half='):
            hf = int(a.split('=', 1)[1])
        elif a.startswith('--k='):
            k = int(a.split('=', 1)[1])
        else:
            names.append(a)

    case = ab.case_of('c3', n, m, 2, k, r, ign=False, dtype='f16',
                      seed=(zlib.crc32(b'c3') & 0xFFFF) + 7,
                      same=False, bx=1, by=1, half=hf)
    c = case[1]
    gold = ab.REF.golden(c, rs.cell_name(c))
    print('c3 fixture: n=%d m=%d D=2 k=%d fp16 r=%.2f half=%d  bn=%d  gold 命中/查询≈%.1f'
          % (n, m, k, r, hf, bn, float((gold[0] >= 0).sum()) / max(m, 1)))

    rows = []
    for pkg in names:
        t0 = time.monotonic()
        exe, cdt = rs.build_exe(pkg, '_c3d')
        out = os.path.join(OUTD, 'c3d_%s_b%d.txt' % (pkg, bn))
        raw, err = ab.run(exe, c, out, bn)
        if raw is None:
            print('  %-22s CRASH %s' % (pkg, (err or '')[-180:]))
            rows.append((pkg, None, -1, -1, {}))
            continue
        got = parse_out(raw)
        st = rs.parse_all(err)
        dim = int((got != gold).sum()) if got.shape == gold.shape else -1
        live = 0
        okb = 0
        for b in range(bn):
            q0, q1 = m * b // bn, m * (b + 1) // bn
            if q1 <= q0:
                continue
            live += 1
            if got.shape == gold.shape and np.array_equal(got[:, q0 * k:q1 * k],
                                                         gold[:, q0 * k:q1 * k]):
                okb += 1
        print('  %-22s 编译%.1fs 跑%.1fs  golden整表差=%d  逐核 ok=%d/%d  薄路 call=%d ok=%d Σnq=%d/%d'
              % (pkg, cdt, time.monotonic() - t0, dim, okb, live,
                 st.get('slcall', 0), st.get('slok', 0), st.get('slq', 0), m))
        rows.append((pkg, got, dim, okb, st))

    if len(rows) > 1 and rows[0][1] is not None:
        print('\n  == 与 %s 的逐字节差分 ==' % rows[0][0])
        for pkg, got, dim, okb, st in rows[1:]:
            if got is None:
                print('  %-22s CRASH' % pkg)
            elif got.shape != rows[0][1].shape:
                print('  %-22s DIFF(shape)' % pkg)
            else:
                d = int((got != rows[0][1]).sum())
                print('  %-22s %s  (差 %d 项)' % (pkg, 'IDENTICAL' if d == 0 else 'DIFF', d))


if __name__ == '__main__':
    main(sys.argv)
