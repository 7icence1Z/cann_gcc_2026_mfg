# -*- coding: utf-8 -*-
"""[v2144] 单变量隔离：把 v2144Plane / v2144Scan 各自强制关掉，证明两半**各自**逐位等价。

用法（先跑完 build\\v2144_verify.py 的 `_out_new`）：
    python -X utf8 -B build\\v2144_verify\\_iso.py [--force]

产物：build/v2144_verify/_out_iso1/（G2 关）与 _out_iso2/（G1 关）两轮，
其 `_*_B.bin` 与 `_out_new` 的同名文件逐字节对比。已跑过的轮次默认复用（`--force` 重跑）。
"""
import hashlib
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUTD = HERE
CHILD = os.path.join(HERE, '_run_v2144_child.py')
PKG = 'v2144-c3-break'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
FILT = ['c3-judge', 'c3-k128']          # 子串匹配 => judge/judge-ign/judge-med/judge-dense + k128/k128-ign
SYS = [sys.executable, '-X', 'utf8', '-B']

ISO = [
    ('iso1', 'const bool v2144Plane = f16s;', 'const bool v2144Plane = false;',
     'G2 关（X/Y 面仍 fp16，只留 G1 的 14 op 扫描）'),
    ('iso2', 'const bool v2144Scan = f16s;', 'const bool v2144Scan = false;',
     'G1 关（行前缀仍是父包 81 op，只留 G2 的 fp32 面）'),
]


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def main():
    force = '--force' in sys.argv
    ref = os.path.join(OUTD, '_out_new')
    if not os.path.isdir(ref):
        print('先跑 build\\v2144_verify.py（缺 _out_new）')
        return 2
    src = io.open(KERNEL, encoding='utf-8', newline='').read()
    bad = 0
    for tag, old, new, desc in ISO:
        outd = os.path.join(OUTD, '_out_' + tag)
        done = (os.path.isdir(outd) and
                len([f for f in os.listdir(outd) if f.endswith('_B.bin')]) >= len(FILT))
        print('\n---- [%s] %s' % (tag, desc))
        if done and not force:
            print('     （复用已有 %s）' % outd)
        else:
            n = src.count(old)
            if n != 1:
                print('  [%s] 锚点出现 %d 次（应为 1）：%s' % (tag, n, old))
                return 2
            kp = os.path.join(OUTD, 'radius_%s.cpp' % tag)
            with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
                f.write(src.replace(old, new))
            if os.path.isdir(outd):
                for fn in os.listdir(outd):
                    os.remove(os.path.join(outd, fn))
            os.makedirs(outd, exist_ok=True)
            env = dict(os.environ)
            env['V2144_PKG'] = PKG
            env['V2144_TAG'] = tag
            env['V2144_OUTD'] = outd
            env['V2144_KERNEL'] = kp
            p = subprocess.run(SYS + [CHILD] + FILT, env=env, capture_output=True,
                               text=True, encoding='utf-8', errors='replace')
            for line in (p.stdout or '').splitlines():
                if 'A==B' in line and ' ok=' in line:
                    print('    ' + line.strip())
        diffs = 0
        for fn in sorted(os.listdir(ref)):
            if not fn.endswith('_B.bin'):
                continue
            nm = fn[1:-len('_B.bin')]
            if not any(t in nm for t in FILT):
                continue
            a = os.path.join(ref, fn)
            b = os.path.join(outd, fn)
            if not os.path.isfile(b):
                print('    缺文件 %s' % fn)
                diffs += 1
            elif md5(a) != md5(b):
                print('    DIFF %-16s %s vs %s' % (nm, md5(a)[:8], md5(b)[:8]))
                diffs += 1
        print('  [%s] B 列与干净跑逐字节：%d 个不同 ⇒ %s'
              % (tag, diffs, 'PASS（这一半单独也是等价的）' if diffs == 0 else 'FAIL'))
        if diffs:
            bad += 1
    print('\n隔离结论：%s' % ('两半各自都与父包逐字节相同' if bad == 0 else '有半边不等价，需排查'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
