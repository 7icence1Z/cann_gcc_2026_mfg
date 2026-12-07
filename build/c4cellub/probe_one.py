"""单例探针：跑一条用例并打印前几行 got/gold，定位 m<bn 时的失败形态。"""
import os, sys, zlib
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS                                     # noqa: E402
import ab2dt as ab                                         # noqa: E402

PKG = 'v2599-c4cellub'
ANCHOR = '                    const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
INJECT = ("                    if (getenv(\"CUBDBG\") != 0) { fprintf(stderr, "
          "\"CUBL bid=%d m=%lld n=%lld k=%d bn=%d a=%p\\n\", (int)bid, "
          "(long long)av[(size_t)bid].m, (long long)av[(size_t)bid].n, "
          "(int)av[(size_t)bid].k, (int)av[(size_t)bid].bn, "
          "(const void *)&av[(size_t)bid]); }\n"
          "                    if (RadiusCellUB2D<DD, FP16>(av[(size_t)bid])) "
          "{ okv[(size_t)bid] = 1; return; }\n" + ANCHOR)

CASES = {
    'edge-m1': (20480, 1, 2, 64, 6.0, 'f32', 400, 1, 1),
    'edge-m7': (20480, 7, 2, 64, 6.0, 'f32', 400, 1, 1),
}


def main(name, bn=40, inject=1):
    n, m, d, k, r, dt, hf, bx, by = CASES[name]
    case = ab.case_of(name, n, m, d, k, r, dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      bx=bx, by=by, half=hf)[1]
    if inject:
        RS.DRVFIX.append((ANCHOR, INJECT))
    try:
        exe, cdt = RS.build_exe(PKG)
    finally:
        if inject:
            RS.DRVFIX.pop()
    print('编译 %.1f s  inject=%d' % (cdt, inject))
    out = os.path.join(RS.OUTD, 'probe_%s_b%d_i%d.txt' % (name, bn, inject))
    raw, err = ab.run(exe, case, out, bn)
    with open(os.path.join(RS.OUTD, 'probe_err.txt'), 'w', encoding='utf-8') as f:
        f.write(err or '')
    print('  err:', (err or '').strip()[:300])
    if raw is None:
        return
    g = ab.REF.golden(case, RS.cell_name(case))
    toks = raw.split()
    got = np.array([int(t) for t in toks[1:]], dtype=np.int64).reshape(2, -1)
    print('  bad=%d / %d' % (int((got != g).sum()), got.size))
    kk = k
    for q in range(min(4, got.shape[1] // kk)):
        print('  q%d got  %s' % (q, got[:, q * kk:(q + 1) * kk].reshape(-1).tolist()[:12]))
        print('  q%d gold %s' % (q, g[:, q * kk:(q + 1) * kk].reshape(-1).tolist()[:12]))


if __name__ == '__main__':
    nm = sys.argv[1] if len(sys.argv) > 1 else 'edge-m1'
    bn = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    inj = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    main(nm, bn, inj)
