"""c4 bn=40 专项 verbose：把「新臂接管」阶段 A 的每条用例与差异详情全打出来。

新脚本（不改任何冻结文件）；`python -B build/c4cellub/run_c4_verbose.py [case ...]`。
"""
import io, os, sys, contextlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS                                     # noqa: E402

PKG = 'v2599-c4cellub'

CASES = [
    ('c4ub-judge',       20480, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-judge-m5120', 20480, 5120, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r010',        20480, 7585, 2, 64,  40.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-r200',        20480, 7585, 2, 64, 800.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-ign-r010',     7585, 7585, 2, 64,  40.0, 'f32', 1, True,  400, 1, 1, (40,)),
    ('c4ub-n16385',      16385, 7585, 2, 64,   6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4ub-k256',        20480, 7585, 2, 256,  6.0, 'f32', 0, False, 400, 1, 1, (40,)),
]

ANCHOR = '                    const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
INJECT = (
    '                    if (RadiusCellUB2D<DD, FP16>(av[(size_t)bid])) '
    '{ okv[(size_t)bid] = 1; return; }\n' + ANCHOR)

if __name__ == '__main__':
    want = set(sys.argv[1:])
    if want:
        CASES = [c for c in CASES if c[0] in want]
    RS.CASES = CASES
    RS.DRVFIX.append((ANCHOR, INJECT))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = RS.main(['rs', PKG, '--keep'])
    print(buf.getvalue())
    print('main() rc =', rc)
