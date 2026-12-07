"""v2599-c4cellub 专项校验：c4 判题形态（单批 / fp32 / D=2 / k=64 / n∈[16385,20480] / bn=40）。

**为什么必须另写这一支**：`run_suite.py` 的 `bn=40` 档不走 `KernelRadius::Process`，它把
40 个 `bid` 直接喂给 `RadiusGlobalCSR`（run_suite L141-161 的驱动补丁）⇒ 内核里新加的
`RadiusCellUB2D` 分支在本机 34 条用例里**一次都不执行**。这里在运行时往 `RS.DRVFIX` 追加一条
（不改任何冻结文件）让驱动先试新臂：

  阶段 A：追加补丁 ⇒ 期望 **全 PASS 且 csr=0**（csr_ok/csr_no 都不涨 ⇒ 新臂接管，CSR 没跑）
  阶段 B：不追加   ⇒ 期望 **全 PASS 且 csr=40**（同一批用例本来由 CSR 算）

A/B 两侧都逐字节等于 golden ⇒ 新臂语义与 CSR 等价；`csr` 从 40 掉到 0 ⇒ 新臂确实被执行。
"""
import io, os, re, sys, contextlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS                                     # noqa: E402

PKG = 'v2599-c4cellub'

# name, n, m, d, k, r(格点), dtype, ign, same, half, bx, by, bns
# half=400 ⇒ r=6.0 即判题 c4 的 0.015；40.0 = 0.1；50.4 = 0.126；800.0 = 2.0
CASES = [
    ('c4ub-judge',       20480, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-judge-m5120', 20480, 5120, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r010',        20480, 7585, 2, 64,  40.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r0126',       20480, 7585, 2, 64,  50.4, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r200',        20480, 7585, 2, 64, 800.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-ign-r010',     7585, 7585, 2, 64,  40.0, 'f32', 1, True,  400, 1, 1, (40,)),
    ('c4ub-n16385',      16385, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-k256',        20480, 7585, 2, 256,  6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-bn8',         20480, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (8,)),
    ('c4ub-bn64',        20480, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (64,)),
    # 门槛外：必须 return false 并逐字节回落（d=3 / k=12）
    ('c4ub-gate-d3',     20480, 7585, 3, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-gate-k12',    20480, 7585, 2, 12,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
]

ANCHOR = '                    const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
INJECT = (
    '                    if (RadiusCellUB2D<DD, FP16>(av[(size_t)bid])) '
    '{ okv[(size_t)bid] = 1; return; }\n' + ANCHOR)


def run(tag, inject):
    if inject:
        RS.DRVFIX.append((ANCHOR, INJECT))
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            RS.main(['rs', PKG])
    finally:
        if inject:
            RS.DRVFIX.pop()
    txt = buf.getvalue()
    rows = {}
    for ln in txt.split('\n'):
        m = re.match(r'^(\S+)\s+b(\d+)\s+(PASS|FAIL|CRASH)', ln)
        if m and 'csr=' in ln:
            rows[(m.group(1), int(m.group(2)))] = (m.group(3),
                                                   int(re.search(r'csr=(\d+)', ln).group(1)))
    ok = 'RESULT: PASS' in txt
    print('  [%s] RESULT: %s' % (tag, 'PASS' if ok else 'FAIL'))
    for spec in CASES:
        for bn in spec[12]:
            r = rows.get((spec[0], bn))
            print('    %-20s b%-2d %-6s csr=%s' % (spec[0], bn,
                                                   r[0] if r else 'MISS', r[1] if r else '-'))
    return ok, rows


RS.CASES = CASES
print('=' * 100)
print('阶段 A：驱动先试 RadiusCellUB2D —— 期望 PASS 且 c4 形态 csr=0')
print('=' * 100)
okA, rowsA = run('A', True)
print('=' * 100)
print('阶段 B：不给驱动补丁（原样 = RadiusGlobalCSR）—— 期望 PASS 且 c4 形态 csr=40')
print('=' * 100)
okB, rowsB = run('B', False)

print('=' * 100)
nzero = 0
for spec in CASES:
    for bn in spec[12]:
        k = (spec[0], bn)
        a, b = rowsA.get(k), rowsB.get(k)
        if a and b and a[0] == 'PASS' and b[0] == 'PASS' and a[1] == 0 and b[1] > 0:
            nzero += 1
        print('  %-20s b%-2d  A:%-6s csr=%-3s | B:%-6s csr=%-3s' %
              (spec[0], bn, a[0] if a else 'MISS', a[1] if a else '-',
               b[0] if b else 'MISS', b[1] if b else '-'))
print('csr 40→0 且两侧都 PASS 的用例数（新臂接管证据）= %d' % nzero)
print('RESULT: %s' % ('PASS' if okA and okB and nzero >= 7 else 'FAIL'))
