"""bn=1 语义校验（verbose）：把 run_suite 的完整输出打出来，便于看 RESULT 与单元自检。

新脚本（不改任何冻结文件）。用 `python -B build/c4cellub/run_bn1_verbose.py [case...]`。
"""
import io, os, sys, contextlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS                                     # noqa: E402

PKG = 'v2599-c4cellub'

CASES = [
    # 名字, n, m, d, k, r(格点), dtype, ign, same, half, bx, by, bns
    ('c4bn1-fits',   4096, 1024, 2, 64, 40.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('c4bn1-fits-d', 4096, 1024, 2, 64, 800.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('c4bn1-trunc', 20480,  256, 2, 64, 40.0, 'f32', 0, False, 400, 1, 1, (1,)),
    ('c4bn1-ign',    4096, 4096, 2, 64, 40.0, 'f32', 1, True, 400, 1, 1, (1,)),
    ('c4bn1-k256',   4096, 1024, 2, 256, 40.0, 'f32', 0, False, 400, 1, 1, (1,)),
]

if __name__ == '__main__':
    want = set(sys.argv[1:])
    if want:
        CASES = [c for c in CASES if c[0] in want]
    RS.CASES = CASES
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = RS.main(['rs', PKG, '--keep'])
    print(buf.getvalue())
    print('main() rc =', rc)
