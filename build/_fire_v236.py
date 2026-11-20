# -*- coding: utf-8 -*-
"""第 20 炮：发 `ops/radius/v236-dgeneric`（= v218 语义 + D∉{2,3} 通用标量路径，无 bf16）。

为什么发它：第 19 炮（v242b = v218 + bf16 + 通用 D）在判题机上 **Compile Error**。
v236 的 host 与 v218 **逐字节相同**（已 diff 证明），kernel 只多出"通用 D"这一段 ⇒
  - v236 编译通过 ⇒ 通用 D 那段没问题、bf16 那两处（host 里的 `ge::DT_BFLOAT16` + kernel 的 `DT==2`）是元凶；
  - v236 又挂 ⇒ 元凶在通用 D 段（下一发回退到纯 v218 复查，或逐段二分）。
顺带：v236 在 f32/f16 且 D∈{2,3} 上与 v218 逐字节相同 ⇒ 它的用例 2 读数同时是 **v218 分布的第 3 个抽样**。
"""
import hashlib
import io
import os
import re
import subprocess
import sys
import time

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'ops/radius/v236-dgeneric'
PROBLEM = '6af1ca066bd0f9be379a6c84'


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


# 0) 判题 API 是否活着（502 时别浪费一发）
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import cannjudge as cj  # noqa: E402
probe = None
for attempt in range(6):
    try:
        probe = cj.request('GET', '/api/submissions/6afcf8696bd0f9be37a6d989')
        break
    except Exception as e:  # noqa: BLE001
        print('API 探活失败（%s），%d s 后重试' % (type(e).__name__, 15))
        time.sleep(15)
assert probe is not None, '判题 API 连续失败，停手'
print('API OK, 探活 status =', probe.get('status'))

# 1) 指纹
for rel in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
    p = os.path.join(ROOT, PKG, rel)
    print('   ', rel, md5(p), os.path.getsize(p))

# 2) 门禁
sys.path.insert(0, os.path.join(ROOT, 'build'))
from _v230_lock import gate_lock  # noqa: E402

env = dict(os.environ, PYTHONIOENCODING='utf-8')
with gate_lock():
    p = subprocess.run([sys.executable, 'tools/pre_submit.py', PKG, '--base', 'ops/radius/v218-wrapscan'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=env)
out = (p.stdout or '') + (p.stderr or '')
io.open(os.path.join(ROOT, 'build', '_v236_gate_fire.log'), 'w', encoding='utf-8', newline='\n').write(out)
for line in out.splitlines():
    if line.startswith('  OK') or line.startswith('  FAIL') or line.startswith('RESULT'):
        print(line)
assert 'RESULT: PASS' in out, '门禁没过，停手'

# 3) 间隔 >= 10 min（从台账最后一行算）
log = rd(os.path.join(ROOT, 'build', 'shotlog.tsv'))
stamps = re.findall(r'^2026-11-18 (\d\d):(\d\d):(\d\d)', log, re.M)
last = max(stamps)
last_sec = int(last[0]) * 3600 + int(last[1]) * 60 + int(last[2])
now = time.localtime()
now_sec = now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec
# 台账里还没有第 19 炮（API 502 未同步），所以用已知的硬时戳 10:12:32 兜底
hard = 10 * 3600 + 12 * 60 + 32
last_sec = max(last_sec, hard)
print('上次 %02d:%02d:%02d（含未同步的 10:12:32）→ 现在 %02d:%02d:%02d，间隔 %.1f min' %
      (last_sec // 3600, last_sec % 3600 // 60, last_sec % 60, now.tm_hour, now.tm_min,
       now.tm_sec, (now_sec - last_sec) / 60.0))
wait = 630 - (now_sec - last_sec)
if wait > 0:
    print('等 %d s 再发（留 30 s 余量）' % wait)
    time.sleep(wait)

# 4) 发
r = subprocess.run([sys.executable, 'tools/cannjudge.py', 'submit', '--problem', PROBLEM,
                    '--dir', PKG, '--wait', '900'],
                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
print((r.stdout or '')[-4000:])
if r.returncode != 0:
    print('STDERR', (r.stderr or '')[-1500:])
sys.exit(r.returncode)
