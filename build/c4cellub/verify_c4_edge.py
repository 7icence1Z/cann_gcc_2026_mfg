"""v2599-c4cellub 边界矩阵：把「块尾 / 容量截断 / m 与 k 的闸门边界 / 多批 / dtype」
这些**判题 8 格覆盖不到**的形态一次性压到 bn=1 与 bn=40 上，逐字节对拍 golden。

为什么另写一支（不是加进 run_suite.CASES）：`RS.CASES` 的 13 元组不支持 `tailhit`，
而 `tailhit` 恰好钉死本包修过的那一处 —— 尾块里唯一的有效点必须被某条查询命中。
本脚本自己在运行时往 `RS.DRVFIX` 追加一条驱动补丁（不改任何冻结文件），
让 40 个 `bid` 直接进 `RadiusCellUB2D`（run_suite 的 bn=40 档本来只喂 `RadiusGlobalCSR`）。

用法：`python -B build/c4cellub/verify_c4_edge.py`
"""
import os, sys, zlib
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS                                     # noqa: E402
import ab2dt as ab                                         # noqa: E402

PKG = 'v2599-c4cellub'

ANCHOR = '                    const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
INJECT = ("                    if (RadiusCellUB2D<DD, FP16>(av[(size_t)bid])) "
          "{ okv[(size_t)bid] = 1; return; }\n" + ANCHOR)

# name, n, m, d, k, r, dtype, ign, same, half, bx, by, tailhit, bns
CASES = [
    # ---- 块尾 / n 的 2048 边界（2048 = RADIUS_CUB_NB）----
    ('edge-n16384',    16384, 4096, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (1, 40)),
    ('edge-n20479',    20479, 4096, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
    ('edge-n20481',    20481, 4096, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (1, 40)),
    ('edge-n24577',    24577, 4096, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
    ('edge-tail-1pt',  16385, 4096, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, True,  (40,)),
    ('edge-tail-n1',   16385,  257, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, True,  (1, 40)),
    # ---- halo 容量截断：单瓦片 4096 装不下 ⇒ 标量兜底必须接住 ----
    ('edge-cap-n262k', 262144,  256, 2, 64,  6.0, 'f32', 0, False, 400, 1, 1, False, (1, 40)),
    ('edge-cap-n24k',   24576, 7585, 2, 64,  6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
    # ---- m 的闸门边界（1 / 7 / 8 / 9 / 2048 / 2049 / 32768 / 32769）----
    ('edge-m1',        20480,    1, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (1, 40)),
    ('edge-m7',        20480,    7, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (1, 40)),
    ('edge-m8',        20480,    8, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
    ('edge-m9',        20480,    9, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (1, 40)),
    ('edge-m2048',     20480, 2048, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
    ('edge-m2049',     20480, 2049, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (1, 40)),
    ('edge-m32768',     4096, 32768, 2, 64,  6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
    ('edge-m32769',     4096, 32769, 2, 64,  6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
    # ---- k 的闸门边界（32 / 40：k%8==0 但非 2 的幂）----
    ('edge-k32',       20480, 4096, 2, 32,   6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
    ('edge-k40',       20480, 4096, 2, 40,   6.0, 'f32', 0, False, 400, 1, 1, False, (1, 40)),
    # ---- r 的退化：0.5（只命中同点）/ 100（整片全中）----
    ('edge-r05',       20480, 4096, 2, 64,   0.5, 'f32', 0, False, 400, 1, 1, False, (40,)),
    ('edge-dense',     20480, 4096, 2, 64, 100.0, 'f32', 0, False,   4, 1, 1, False, (1, 40)),
    ('edge-ign-dense',  4096, 4096, 2, 64, 800.0, 'f32', 1, True,    4, 1, 1, False, (40,)),
    # ---- 必须回落（return false）的形态：多批 / fp16 / D=3 ----
    ('edge-seg-bx2',   20480, 4096, 2, 64,   6.0, 'f32', 0, False, 400, 2, 1, False, (40,)),
    ('edge-by2',       20480, 4096, 2, 64,   6.0, 'f32', 0, False, 400, 1, 2, False, (40,)),
    ('edge-f16',       20480, 4096, 2, 64,   6.0, 'f16', 0, False, 400, 1, 1, False, (40,)),
    ('edge-d3',        20480, 4096, 3, 64,   6.0, 'f32', 0, False, 400, 1, 1, False, (40,)),
]


def main():
    print('=' * 100)
    print('v2599-c4cellub 边界矩阵（注入驱动补丁 ⇒ 新臂优先；逐字节对拍 golden）')
    print('=' * 100)
    RS.DRVFIX.append((ANCHOR, INJECT))
    try:
        exe, cdt = RS.build_exe(PKG)
    finally:
        RS.DRVFIX.pop()
    print('编译: OK  %.2f s' % cdt)
    os.makedirs(RS.OUTD, exist_ok=True)
    npass = nfail = 0
    fails = []
    for (name, n, m, d, k, r, dt, ign, same, hf, bx, by, th, bns) in CASES:
        case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          same=same, bx=bx, by=by, half=hf, tailhit=th)[1]
        g = ab.REF.golden(case, RS.cell_name(case))
        for bn in bns:
            out = os.path.join(RS.OUTD, 'edge_%s_b%d.txt' % (name, bn))
            raw, err = ab.run(exe, case, out, bn)
            if raw is None:
                print('  %-18s b%-2d CRASH  %s' % (name, bn, (err or '')[-160:].replace('\n', ' | ')))
                nfail += 1
                fails.append((name, bn, 'CRASH'))
                continue
            toks = raw.split()
            got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, -1)
            bad = int((got != g).sum())
            ok = (bad == 0) and got.shape == g.shape
            print('  %-18s b%-2d %-4s bad=%d  E=%d' % (name, bn, 'PASS' if ok else 'FAIL', bad, got.shape[1]))
            if ok:
                npass += 1
            else:
                nfail += 1
                fails.append((name, bn, 'bad=%d' % bad))
    print('-' * 100)
    print('用例 %d/%d PASS' % (npass, npass + nfail))
    if fails:
        print('失败: %s' % fails)
    print('RESULT: %s' % ('PASS' if nfail == 0 else 'FAIL'))


if __name__ == '__main__':
    main()
