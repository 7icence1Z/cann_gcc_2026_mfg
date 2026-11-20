# -*- coding: utf-8 -*-
"""v241-bf16 门禁：在共享闸锁（build/.gate.lock，见 build/_v230_lock.py）下串行跑 pre_submit。

用法：python build/_v241_io/run_gate.py
日志：build/_v241_gate.log（UTF-8，覆盖写；头部记时间/命令/退出码/等了多久锁）
"""
import io
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build'))
from _v230_lock import gate_lock  # noqa: E402

LOG = os.path.join(ROOT, 'build', '_v241_gate.log')
PKG = 'ops/radius/v241-bf16'
BASE = 'ops/radius/v218-wrapscan'


def main():
    cmd = [sys.executable, os.path.join(ROOT, 'tools', 'pre_submit.py'), PKG, '--base', BASE]
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'   # 否则 gbk 控制台会让 summary 变"没有输出"
    env['PYTHONUTF8'] = '1'
    t0 = time.strftime('%Y-%m-%d %H:%M:%S')
    with gate_lock() as waited:
        t1 = time.strftime('%Y-%m-%d %H:%M:%S')
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', env=env)
        t2 = time.strftime('%Y-%m-%d %H:%M:%S')
    body = []
    body.append('# v241-bf16 门禁日志（build/_v241_io/run_gate.py）')
    body.append('')
    body.append('- 入队 %s，拿到锁 %s（等锁 %.0f s），跑完 %s' % (t0, t1, waited, t2))
    body.append('- 锁：`build/.gate.lock`（build/_v230_lock.py 的 gate_lock，串行化共享 build/radius_io.* 与 build/cell_diff/*）')
    body.append('- 命令：`PYTHONIOENCODING=utf-8 python tools/pre_submit.py %s --base %s`' % (PKG, BASE))
    body.append('- 退出码：%d' % r.returncode)
    body.append('')
    body.append('```')
    body.append((r.stdout or '').rstrip('\n'))
    body.append('```')
    if (r.stderr or '').strip():
        body.append('')
        body.append('stderr：')
        body.append('')
        body.append('```')
        body.append((r.stderr or '').rstrip('\n'))
        body.append('```')
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(body) + '\n')
    print('\n'.join(body))
    print('')
    print('LOG = %s' % LOG)
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
