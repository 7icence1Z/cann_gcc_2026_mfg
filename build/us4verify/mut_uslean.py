# -*- coding: utf-8 -*-
#   [v2555-us4noprep 变异自证 · 薄路径档] 用 `build/uslean2/harness_uslean32.py`
#   （**唯一**证明 `RadiusSmallDirect` 真被调用并 ok 的门：它逐例打印
#   `薄路:call=N ok=M Σnq==m`）跑变异体，跑完在 finally 里**逐字节还原**本包 kernel。
#
#   为什么要这一个：`build/v2202_suite/run_suite.py` 的 34 条常设用例里没有一条的 n 落进
#   `RadiusSmallDirect` 的硬门 `n >= 64 && n <= 2048`（n 最小 1025，且 1025 只在
#   `seg / k64` 组合里）⇒ 把本包的扇出改坏，那一门**照样全绿**（实测：`--mutant=fan2`
#   ⇒ `RESULT: PASS`、25/25）⇒ 该门对本包机制 **零覆盖**，变异自证必须落在这个薄路径门上。
#
#   用法：python -X utf8 -B build/us4verify/mut_uslean.py v2555-us4noprep fan2
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, HERE)
import run_us4verify as g  # noqa: E402


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2555-us4noprep'
    mut = argv[2] if len(argv) > 2 else 'fan2'
    saved = None
    try:
        saved = g.apply_mutant(pkg, mut)
        print('[mut_uslean] MUTANT=%s 已注入，期望 harness **FAIL**' % mut)
        r = subprocess.run(
            [sys.executable, '-X', 'utf8', '-B',
             os.path.join(ROOT, 'build', 'uslean2', 'harness_uslean32.py'), pkg, '--bns=40'],
            cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout or '') + (r.stderr or '')
        for ln in out.splitlines():
            if ('RESULT' in ln) or ln.rstrip().endswith('DIFF') or 'DIFF' in ln or 'CRASH' in ln:
                print('   | ' + ln.rstrip()[-150:])
        red = ('RESULT: FAIL' in out)
        print('[mut_uslean] harness RESULT = %s ⇒ %s' % (
            'FAIL' if red else 'PASS', 'MUTANT CAUGHT（门对本包代码有覆盖力）' if red
            else 'MUTANT SURVIVED（门对本包零覆盖，机制未被验证）'))
        return 0 if red else 1
    finally:
        if saved is not None:
            path, raw = saved
            with open(path, 'wb') as f:
                f.write(raw)
            print('[mut_uslean] 已还原 %s（%d B）' % (os.path.relpath(path, ROOT), len(raw)))


if __name__ == '__main__':
    sys.exit(main(sys.argv))
