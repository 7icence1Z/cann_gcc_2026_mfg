# -*- coding: utf-8 -*-
"""v1940-grand-combo **三条专项回归**的一键入口（互不覆盖、各自独立可跑）。

为什么是三条而不是一条：
  常设五门（_suite_vec 29 / _suite_cells 8 / _suite_seg 13 / v1032_pc 8 / _prefire_check）**全部只跑 bn=1**，
  而本包并进来的三块**各自只在一种非默认拓扑上才有意义**：
    ① v1930 `RadiusSmallDirect` 零 V→S  —— 要"每核多条查询"才看得出（bn=1 时单核拿全部 m）；
    ② v1931 倍长造表 + fp16 向量段   —— fp16 多批段要 `seg ∧ bx>1`，倍长造表要 `ntab ≥ 16`；
    ③ v1933 入口直通               —— 改的是 `radius()` 入口本体，**根本不在 CORE 段里**，五门连编译都碰不到。
  ⇒ 五门全绿对这三块**零覆盖**（AGENTS §9-⑳）。所以三条专项门禁是"机制真的执行了"的唯一证据，
    不是重复劳动。本脚本把它们串起来并按退出码汇总。

  test_v1940_smallus.py   = v1930 专项（P1..P7，含 bn=40 的每核 ok 计数与 Σnq==m）
  test_v1940_c3hidden.py  = v1931 专项（T1 倍长造表 + T2 fp16 多批向量段，7 条静态 + 24 组对拍）
  test_v1940_entry.py     = v1933 专项（入口段真编译 + 真执行 + golden 全等 + spin=1 负对照）
  check_combo.py          = 整包静态/算术自检（C1..C5：上传面 / 未改动面 / 血缘 / 算术 / 冲突面）

用法：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1940_combo\\test_v1940.py
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1940-grand-combo'
LOGD = os.path.join(HERE, 'logs')
os.makedirs(LOGD, exist_ok=True)

JOBS = [
    ('check_combo', [os.path.join(HERE, 'check_combo.py'), PKG]),
    ('smallus', [os.path.join(HERE, 'test_v1940_smallus.py'), PKG, '1', '40']),
    ('c3hidden', [os.path.join(HERE, 'test_v1940_c3hidden.py'), PKG]),
    ('entry', [os.path.join(HERE, 'test_v1940_entry.py')]),
]

print('== v1940 三条专项回归 + 整包自检：%s ==' % PKG)
res = []
for (name, cmd) in JOBS:
    log = os.path.join(LOGD, 'log_%s.txt' % name)
    print('\n---- %s ----' % name)
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B'] + cmd,
                       capture_output=True, text=True, encoding='utf-8', errors='replace',
                       env=dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8'))
    out = (p.stdout or '') + (p.stderr or '')
    with io.open(log, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    tail = [ln for ln in out.split('\n') if ln.startswith('RESULT:')]
    verdict = tail[-1] if tail else 'NO RESULT LINE'
    print('   %s   ⇒ %s   (log: %s)' % (name, verdict, os.path.relpath(log, HERE)))
    res.append((name, p.returncode, verdict))

bad = [r for r in res if r[1] != 0]
print('')
for (name, rc, v) in res:
    print('  %-14s rc=%d  %s' % (name, rc, v))
print('RESULT: %s   (%d/%d 条专项回归通过)'
      % ('PASS' if not bad else 'FAIL', len(res) - len(bad), len(res)))
sys.exit(0 if not bad else 1)
