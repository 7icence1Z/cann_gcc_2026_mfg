# -*- coding: utf-8 -*-
"""v252 重跑门禁（正确格名 wrap-attr-global-scan）+ 把 §5 换成新输出 + 发第 28 炮。"""
import datetime
import io
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
PKG = ROOT / 'ops/radius/v252-probe0gexcl'
FLOOR = 630

r = subprocess.run([sys.executable, str(ROOT / 'tools/pre_submit.py'), 'ops/radius/v252-probe0gexcl',
                    '--base', 'ops/radius/v248-probe0', '--cell', 'wrap-attr-global-scan'],
                   cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
log = (r.stdout or '') + (r.stderr or '')
(ROOT / 'build/gate_v252.log').write_bytes(log.encode('utf-8'))
keep = [ln for ln in log.splitlines() if ln.startswith('  FAIL') or ln.startswith('  OK') or 'RESULT' in ln]
print('gate rc =', r.returncode)
print('\n'.join(keep))

p = PKG / 'NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read().replace('\r\n', '\n')
i = t.find('## §5 门禁')
assert i > 0
t = t[:i] + '## §5 门禁\n\n```\n' + '\n'.join(keep) + '\n```\n\n' + t[i:].split('## §6', 1)[-1].replace('真机读数', '真机读数', 1)
t = t.replace('## §6 真机读数', '## §6 真机读数') if '## §6' in t else t + '\n## §6 真机读数\n\n> 待填。\n'
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = Path(p).read_bytes()
assert b.count(b'\r\n') == 0
print('NOTES %d B' % len(b))

if r.returncode != 0:
    print('门禁没过，不发。')
    sys.exit(0)

rows = [l for l in io.open(ROOT / 'build/shotlog.tsv', encoding='utf-8', newline='').read()
        .replace('\r\n', '\n').split('\n') if l.strip() and not l.startswith('#')]
last = rows[-1].split('\t')[0]
t_last = datetime.datetime.strptime(last, '%Y-%m-%d %H:%M:%S').replace(
    tzinfo=datetime.timezone(datetime.timedelta(hours=8)))
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
gap = (now - t_last).total_seconds()
print('上一炮 %s，距现在 %.0f s（下限 %d s）' % (last, gap, FLOOR))
if gap < FLOOR + 15:
    wait = FLOOR + 15 - gap
    print('等 %.0f s ...' % wait)
    time.sleep(wait)

cmd = [sys.executable, str(ROOT / 'tools/cannjudge.py'), 'submit', '--problem',
       '6af1ca066bd0f9be379a6c84', '--dir', str(PKG), '--wait', '900']
print('发射时刻', time.strftime('%Y-%m-%d %H:%M:%S'))
rr = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', errors='replace')
print(rr.stdout[-4000:])
print('[rc=%d]' % rr.returncode)
if rr.returncode != 0:
    print('[stderr]', (rr.stderr or '')[-2000:])
