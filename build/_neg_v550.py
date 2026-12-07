# -*- coding: utf-8 -*-
"""v550-seghalf **负控制**：故意改坏，证明前面那三/四道绿灯**有分辨率**。

规程（本项目纪律）：一个包的 PASS 只有在"改坏一处必红"之后才算证据。
本脚本做两发负控制（每发跑完整两套 seg 对拍台，跑完必按字节复原并核对 md5）：

  N1  把 `RadiusSegRange` 取出时的回原 `sl[r] / (DD*4)` 改成 `… + 1`
      ⇒ **所有** seg 向量支（fp32 + fp16）落点错 ⇒ `_suite_seg` 与 `_suite_segb` 必须都红。
      证明：向量支算出来的结果真的被消费（不是死码），且两套台子都能看见它。

  N2  只把 fp16 载入长度 `nfh` 折半
      ⇒ **只有** fp16 支失效。`_suite_seg` 里 fp32 格（如 `seg-n512-d2-k16`）必须仍然绿、
      fp16 格必须红；`_suite_segb` 的 `bhead` 入口同理（fp32 仍绿 = 本发没动 fp32）。
      证明：① fp16 的 `DataCopy(rawH…)`+`Cast` 那条新路**真的在执行**；
            ② 本包的改动范围**确实只覆盖 fp16**（这是唯一变量纪律的机器判据）。

跑完（无论成功失败）调用 `build/_mk_v550.py` 按锚点重建，并核对 md5 与字节数。

用法：python -X utf8 -B build\\_neg_v550.py
"""
import hashlib
import io
import os
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
PKG = 'v550-seghalf'
K = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
MK = os.path.join(HERE, '_mk_v550.py')
EXPECT_MD5 = '1F13C83ED2BDA18BB725166AD6E406E2'
EXPECT_BYTES = 160569

NEGS = [
    ('N1', '回原下标 +1（全 seg 向量支失效）',
     'const int64_t g = nb + (int64_t)sl.GetValue((uint32_t)r) / (int64_t)(DD * 4);',
     'const int64_t g = nb + (int64_t)sl.GetValue((uint32_t)r) / (int64_t)(DD * 4) + 1;',
     None),
    ('N2', 'fp16 载入长度折半（只有 fp16 支失效）',
     'const uint32_t nfh = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));\n'
     '            DataCopy(rawH, gxh[(uint32_t)(nb * DD)], nfh);',
     'const uint32_t nfh = (uint32_t)((((valid * DD) + 15) & ~((int64_t)15)) / 2);\n'
     '            DataCopy(rawH, gxh[(uint32_t)(nb * DD)], nfh);',
     'seg-n512-d2-k16'),
]


def md5(path):
    return hashlib.md5(io.open(path, 'rb').read()).hexdigest().upper()


def run_suite(script, *args):
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', os.path.join(HERE, script)] + list(args),
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '')


def line_of(out, name):
    for ln in out.split('\n'):
        if ln.strip().startswith(name):
            return ln.strip()
    return None


def main():
    orig = md5(K)
    nbytes = os.path.getsize(K)
    print('== 负控制：%s ==' % PKG)
    print('   现行内核 md5 = %s  (%d B)' % (orig, nbytes))
    if orig != EXPECT_MD5 or nbytes != EXPECT_BYTES:
        print('RESULT: ABORT  内核与预期不符（不是本脚本该动的那一版），什么都不改')
        return 2

    base = io.open(K, encoding='utf-8', newline='').read()
    bad = 0
    try:
        for (tag, desc, old, new, keep_green) in NEGS:
            assert base.count(old) == 1, (tag, base.count(old))
            print('')
            print('-- %s  %s' % (tag, desc))
            io.open(K, 'w', encoding='utf-8', newline='').write(base.replace(old, new))
            print('   注入后 md5 = %s' % md5(K))
            rc1, o1 = run_suite('_suite_seg.py', PKG)
            rc2, o2 = run_suite('_suite_segb.py', PKG)
            print('   _suite_seg.py   rc=%d  %s' % (rc1, (o1.strip().split('\n') or [''])[-1]))
            print('   _suite_segb.py  rc=%d  %s' % (rc2, (o2.strip().split('\n') or [''])[-1]))
            ok = True
            if rc1 == 0:
                print('   <-- 红：_suite_seg.py 没变红（这套台子对这个改动是瞎的）')
                ok = False
            if rc2 == 0:
                print('   <-- 红：_suite_segb.py 没变红（bhead 入口没有覆盖）')
                ok = False
            if keep_green:
                a = line_of(o1, keep_green)
                b = line_of(o2, keep_green)
                print('   %s: seg=%s' % (keep_green, a))
                print('   %s: bhead=%s' % (keep_green, b))
                if a is None or 'A==B: True' not in a:
                    print('   <-- 红：这个 fp32 用例应当**仍然绿**（本发不该动 fp32）')
                    ok = False
                if b is None or 'A==B: True' not in b:
                    print('   <-- 红：bhead 入口的这个 fp32 用例应当**仍然绿**')
                    ok = False
            print('   %s 判定：%s' % (tag, 'OK（按预期变红）' if ok else '不合格'))
            if not ok:
                bad += 1
    finally:
        # ---- 必做：按锚点重建（不是手工补丁），再核对 md5/字节数 ----
        print('')
        print('-- 复原：重跑 build/_mk_v550.py --')
        p = subprocess.run([sys.executable, '-X', 'utf8', '-B', MK],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        sys.stdout.write(p.stdout or '')
        if p.returncode != 0:
            sys.stderr.write(p.stderr or '')
        now = md5(K)
        nb = os.path.getsize(K)
        print('   复原后 md5 = %s  (%d B)' % (now, nb))
        if now != orig or nb != nbytes:
            print('RESULT: FAIL  复原不一致（要人工介入）')
        else:
            print('   复原一致 ✓')

    print('')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


sys.exit(main())
