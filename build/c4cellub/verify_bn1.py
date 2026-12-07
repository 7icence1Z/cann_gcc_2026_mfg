"""bn=1 单线程语义校验（**只用一条线程**，绕开本地桩 g_vec_ub 多线程共享的数据竞争）。

背景：`g_vec_ub` 是 `static unsigned char g_vec_ub[192*1024]`，**一个进程一份**。
`run_suite.py` 的 `bn=40` 档开 40 个 std::thread 同时跑同一个 kernel ⇒ 40 个线程的
UB 平面互相覆盖 ⇒ 任何 UB 常驻臂在 bn=40 下的读数都是竞态噪声，不能当语义证据。
本脚本把 bn 降到 1（单线程），只保留 `Process` 真实链路上的新臂，做真正的对拍。

调用前需要临时放宽包内 `a.bn < 8` 的闸（`build/c4cellub/p_bn1.py on|off`）。
"""
import io, os, re, sys, contextlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS                                     # noqa: E402

PKG = 'v2599-c4cellub'

# name, n, m, d, k, r(格点), dtype, ign, same, half, bx, by, bns
CASES = [
    # 整个点集装得进 halo（4096 lane）⇒ 不走续扫，纯 UB 路径
    ('c4bn1-fits',   4096, 1024, 2, 64, 40.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('c4bn1-fits-d', 4096, 1024, 2, 64, 800.0, 'f32', 0, False, 400, 1, 1, (1,)),
    # halo 打满 + 续扫（标量兜底）路径
    ('c4bn1-trunc', 20480, 256, 2, 64, 40.0, 'f32', 0, False, 400, 1, 1, (1,)),
    # ignSame 两态
    ('c4bn1-ign',    4096, 4096, 2, 64, 40.0, 'f32', 1, True, 400, 1, 1, (1,)),
    ('c4bn1-k256',   4096, 1024, 2, 256, 40.0, 'f32', 0, False, 400, 1, 1, (1,)),
]


def run(tag):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        RS.main(['rs', PKG])
    txt = buf.getvalue()
    rows = {}
    for ln in txt.split('\n'):
        m = re.match(r'^(\S+)\s+b(\d+)\s+(PASS|FAIL|CRASH)', ln)
        if m and 'csr=' in ln:
            rows[(m.group(1), int(m.group(2)))] = m.group(3)
    ok = 'RESULT: PASS' in txt
    print('  [%s] RESULT: %s' % (tag, 'PASS' if ok else 'FAIL'))
    bad = 0
    for spec in CASES:
        for bn in spec[12]:
            r = rows.get((spec[0], bn))
            if r != 'PASS':
                bad += 1
            print('    %-16s b%-2d %s' % (spec[0], bn, r or 'MISS'))
    return ok, bad


RS.CASES = CASES
print('=' * 90)
ok, bad = run('bn1')
print('=' * 90)
print('RESULT: %s  (失败用例 %d)' % ('PASS' if ok and bad == 0 else 'FAIL', bad))
