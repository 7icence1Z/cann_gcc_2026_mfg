"""诊断 c4 bn=40 的差异形态：逐查询比较 got/gold 的命中数分布。

不改任何冻结文件；`python -B build/c4cellub/analyze_diff.py <case>`。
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

CASES = {
    'c4ub-judge':       (20480, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1),
    'c4ub-n16385':      (16385, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1),
    'c4ub-r010':        (20480, 7585, 2, 64,  40.0, 'f32', 0, False, 400, 1, 1),
    'c4ub-r200':        (20480, 7585, 2, 64, 800.0, 'f32', 0, False, 400, 1, 1),
    'c4ub-judge-m5120': (20480, 5120, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1),
    'c4ub-ign-r010':    ( 7585, 7585, 2, 64,  40.0, 'f32', 1, True,  400, 1, 1),
    'c4ub-k256':        (20480, 7585, 2, 256,  6.0, 'f32', 0, False, 400, 1, 1),
}


def main(name):
    n, m, d, k, r, dt, ign, same, hf, bx, by = CASES[name]
    case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      same=same, bx=bx, by=by, half=hf)[1]
    MM = int(case.ptr_y[-1] - case.ptr_y[0])
    exe = os.path.join(RS.OUTD, '_%s.exe' % PKG)
    RS.DRVFIX.append((ANCHOR, INJECT))          # 让驱动先试新臂（同 verify_c4 阶段 A）
    try:
        exe, cdt = RS.build_exe(PKG)
    finally:
        RS.DRVFIX.pop()
    print('  (rebuilt exe in %.1f s, injected)' % cdt)
    out = os.path.join(RS.OUTD, 'an_%s.txt' % name)
    raw, err = ab.run(exe, case, out, 40)
    if raw is None:
        print('CRASH', (err or '')[-400:])
        return
    for ln in (err or '').split('\n'):
        if ln.startswith('CUB'):
            print('  ' + ln)
    g = ab.REF.golden(case, RS.cell_name(case))
    toks = raw.split()
    E = int(toks[0])
    got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, E)
    print('%s: n=%d M=%d k=%d E=%d' % (name, n, MM, k, E))
    print('  bad_tokens=%d  bad_slots=%d / %d' % (int((got != g).sum()),
                                                  int((got != g).any(axis=0).sum()), E))
    print('  sentinel424242 tokens=%d  (-1) tokens=%d  (>=0) tokens=%d' % (
        int((got == 424242).sum()), int((got == -1).sum()), int((got >= 0).sum())))
    G = got.reshape(2, MM, k)
    GOLD = g.reshape(2, MM, k)
    ngot = (G[1] >= 0).sum(axis=1)
    ngld = (GOLD[1] >= 0).sum(axis=1)
    touched = (G[0] != 424242).any(axis=1)
    print('  被写过的查询行: %d / %d ; 其中 qid 列非 424242 的槽数=%d' % (
        int(touched.sum()), MM, int((G[0] != 424242).sum())))
    bq = np.atleast_1d(np.where(ngot != ngld)[0])
    print('  命中数不同(got!=gold)的查询: %d' % len(bq))
    dd = ngld - ngot
    print('  delta>0(漏) %d 个 / delta<0(多) %d 个' % (int((dd > 0).sum()), int((dd < 0).sum())))
    for q in bq[:8]:
        a = np.where(G[1, q] >= 0)[0]
        b = np.where(GOLD[1, q] >= 0)[0]
        print('    q%-6d got(%2d) %s..%s | gold(%2d) %s..%s' % (
            q, len(a), G[1, q, a[0]] if len(a) else '-', G[1, q, a[-1]] if len(a) else '-',
            len(b), GOLD[1, q, b[0]] if len(b) else '-', GOLD[1, q, b[-1]] if len(b) else '-'))
    # 未写行的 q 编号间隔
    un = np.where(~touched)[0]
    if len(un):
        print('  未写行首 12 个 q: %s' % un[:12].tolist())
        print('  未写行末 12 个 q: %s' % un[-12:].tolist())


if __name__ == '__main__':
    for nm in (sys.argv[1:] or ['c4ub-judge']):
        main(nm)
