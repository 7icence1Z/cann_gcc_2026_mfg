# -*- coding: utf-8 -*-
"""发炮间隔硬闸（用户 2026-11-25 令：20 min）。

用法：
  python -X utf8 -B build\\_fire_gate.py <包名>          # 检查，未到点就打印还要等多久并退出 1
  python -X utf8 -B build\\_fire_gate.py <包名> --submit # 到点则直接 submit

判据取 `build/shotlog.tsv` 里**最后一行有时间戳的记录**（真源），不取任何缓存。
"""
import os
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
GAP_MIN = 20.0

pkg = sys.argv[1] if len(sys.argv) > 1 else ''
do_submit = '--submit' in sys.argv

rows = [l for l in (ROOT / 'build' / 'shotlog.tsv').read_text(encoding='utf-8').split('\n') if l.strip()]
stamps = []
for l in rows:
    f = l.split('\t')
    if len(f) >= 2:
        try:
            stamps.append((__import__('datetime').datetime.strptime(f[0].strip(), '%Y-%m-%d %H:%M'), f[1]))
        except ValueError:
            pass
if not stamps:
    print('[GATE] 台账里没有可解析的时间戳'); sys.exit(1)
last, lastpkg = stamps[-1]
import datetime
now = datetime.datetime.now()
gap = (now - last).total_seconds() / 60.0
print('[GATE] 台账最后一发 = %s (%s)，距今 %.1f min，闸门 %.0f min' % (last, lastpkg, gap, GAP_MIN))
if gap < GAP_MIN:
    print('[GATE] 未到点，还需等 %.1f min ⇒ 拒发' % (GAP_MIN - gap))
    sys.exit(1)
if not pkg:
    print('[GATE] 已到点'); sys.exit(0)
pdir = ROOT / 'ops' / 'radius' / pkg
if not (pdir / 'op_kernel' / 'radius.cpp').exists():
    print('[GATE] 包不存在: %s' % pdir); sys.exit(1)
if not (pdir / 'NOTES.md').exists():
    print('[GATE] 缺 NOTES.md ⇒ 拒发'); sys.exit(1)
b = (pdir / 'op_kernel' / 'radius.cpp').read_bytes()
if b'\r\n' in b:
    print('[GATE] CRLF >0 ⇒ 拒发'); sys.exit(1)
print('[GATE] 包齐全、无 CRLF（%d B）' % len(b))
if do_submit:
    r = subprocess.run([sys.executable, '-B', str(ROOT / 'tools' / 'cannjudge.py'), 'submit',
                        '--problem', 'radius', '--dir', str(pdir)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    print((r.stdout or '')[-1200:])
    if r.returncode != 0:
        print((r.stderr or '')[-800:]); sys.exit(r.returncode)
else:
    print('[GATE] 可发（未带 --submit，未实际发炮）')
