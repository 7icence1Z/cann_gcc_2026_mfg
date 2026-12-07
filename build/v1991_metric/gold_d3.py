# -*- coding: utf-8 -*-
"""D=3 绝对 golden 对拍（`test_nonvac.py` 的 6 个用例全是 D=2 ⇒ 本包新路无绝对证据）。

复用 `tb3count.py` 已经编好的插桩 exe（插桩只往 stderr 打行，不改语义），
跑 `drv1978` 的**真实 `Process()`**（含 `GetBlockNum/GetBlockIdx`、`bn=40` 判题拓扑），
输出与 `REF.golden()` 逐元素比 —— 这是**绝对**判据，不是 A==B 自比自。

用法: python -X utf8 -B build/v1991_metric/gold_d3.py [pkg ...]
"""
import importlib.util
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
BN = 40

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

#   D=3 全部形状档：c5 画像（f16 k=32）＋ 更宽 k=64 ＋ 稠密/稀疏 + fp32 + ignore_same
CASES = [
    ('d3-c5-f16-k32-r1.5', 61440, 4000, 3, 32, 1.5, 'f16', False, False, 400),
    ('d3-c5-f16-k32-r3.0', 61440, 4000, 3, 32, 3.0, 'f16', False, False, 400),
    ('d3-c5-f16-k64-r6.0', 61440, 5100, 3, 64, 6.0, 'f16', False, False, 400),
    ('d3-f32-k32-r1.2',    20000, 20000, 3, 32, 1.2, 'f32', True,  True,  400),
    ('d3-f32-k16-r0.9',    16384, 6144, 3, 16, 0.9, 'f32', False, False, 400),
    ('d3-f32-k8-r6.0',     24576, 6144, 3, 8,  6.0, 'f32', False, False, 400),
]


def main():
    argv = [a for a in sys.argv[1:] if not a.startswith('-')]
    pkgs = argv if argv else ['v1991-c5-nc80']
    bad = 0
    for pkg in pkgs:
        exe = os.path.join(HERE, '_t_%s.exe' % pkg)
        assert os.path.isfile(exe), '先跑 tb3count.py 编译: ' + exe
        print('== %s  (bn=%d, 绝对 golden) ==' % (pkg, BN))
        for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 17
            _, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                              same=same, half=half)
            cpath = os.path.join(HERE, '_gc_%s.txt' % name)
            opath = os.path.join(HERE, '_go_%s.txt' % name)
            REF.dump_case(c, cpath)
            p = subprocess.run([exe, cpath, opath, str(BN), '0', 'A', '0'],
                               capture_output=True, text=True,
                               encoding='utf-8', errors='replace')
            if p.returncode != 0:
                print('  %-22s RC=%d %s' % (name, p.returncode, (p.stderr or '')[:160]))
                bad += 1
                continue
            got = REF.load_out(opath)
            exp = REF.golden(c, {'excl': 'attr'})
            diff = int((got != exp).sum())
            nz = int((got == -123456789).sum())
            hits = int((exp[0] >= 0).sum())
            b = sum(1 for ln in (p.stderr or '').split('\n')
                    if ln.startswith('V1991 ') and 'canB=1' in ln)
            tot = sum(1 for ln in (p.stderr or '').split('\n') if ln.startswith('V1991 '))
            ok = (diff == 0 and nz == 0 and hits > 0)
            if not ok:
                bad += 1
            print('  %-22s hits=%-7d diff=%-5d miss=%-4d canB=%d/%d  %s'
                  % (name, hits, diff, nz, b, tot, 'PASS' if ok else 'FAIL'))
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL (%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
