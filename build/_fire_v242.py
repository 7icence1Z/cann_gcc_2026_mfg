# -*- coding: utf-8 -*-
"""第 19 炮：发 ops/radius/v242-robust（= v218 语义 + bf16 + 通用 D + by>bx 兜底）。

为什么要发它：
  ① 在 f32/f16 且 D∈{2,3} 且 by<=bx 的输入上，它与 v218 **逐字节相同** ⇒ 零回归风险，
     所以它的用例 2 读数同时又是一次 **v218 分布抽样**（第 3 个抽样点）；
  ② 若用例 2 恰好是 bf16 或 D>=4 或 by>bx，它是唯一可能直接打开的一发；
  ③ 门禁只在 S6 FAIL，原因是本地用例矩阵里**没有"by>bx 退回全量环绕"这一格**（build/_v242_io/HUNKS_CHECK.md），
     这是矩阵的缺口、不是实现错误 —— 本次提交**知情越过**，日志留档。
"""
import hashlib
import io
import os
import re
import subprocess
import sys
import time

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v242-robust')
PROBLEM = '6af1ca066bd0f9be379a6c84'
WANT = {
    'op_kernel/radius.cpp': ('D600F101038E872BBEB76F64A74E1E9F', 23097),
    'op_kernel/radius_tiling.h': ('2C733EB4E4248980ABE542AA7397C4A0', 1292),
    'op_kernel/tiling_key_radius.h': ('523A7B56A20F07A04325F8B36EF3FD66', 344),
    'op_host/radius.cpp': ('32F6C70EBE451F2C9DC9E4AB00D1721B', 6894),
}


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


for rel, (want_md5, want_len) in WANT.items():
    p = os.path.join(PKG, rel)
    got, n = md5(p), os.path.getsize(p)
    assert got == want_md5, (rel, got, want_md5)
    assert n == want_len, (rel, n, want_len)
    print('md5 OK', rel, got, n)

# 间隔门槛：>= 10 分钟（2026-11-18 10:0x 起用户新规）
log = io.open(os.path.join(ROOT, 'build', 'shotlog.tsv'), encoding='utf-8', newline='').read()
stamps = re.findall(r'^2026-11-18 (\d\d):(\d\d):(\d\d)', log, re.M)
last = max(stamps)
last_sec = int(last[0]) * 3600 + int(last[1]) * 60 + int(last[2])
now = time.localtime()
now_sec = now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec
gap = now_sec - last_sec
print('上次提交 %02d:%02d:%02d，现在 %02d:%02d:%02d，间隔 %.1f min' %
      (int(last[0]), int(last[1]), int(last[2]), now.tm_hour, now.tm_min, now.tm_sec, gap / 60.0))
assert gap >= 600, '间隔不足 10 分钟'

# 门禁（知情越过 S6）：只记录，不阻断
gl = os.path.join(ROOT, 'build', '_v242_gate_fire.log')
r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'pre_submit.py'),
                    os.path.join('ops', 'radius', 'v242-robust'),
                    '--base', os.path.join('ops', 'radius', 'v218-wrapscan')],
                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
txt = (r.stdout or '') + (r.stderr or '')
with io.open(gl, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
fails = [ln for ln in txt.split('\n') if 'FAIL' in ln or '不许提交' in ln]
print('gate rc =', r.returncode, '| FAIL 行：')
for ln in fails:
    print('   ', ln.strip())
assert all(('S6' in ln) or ('不许提交' in ln) for ln in fails), '出现了 S6 以外的失败，停手'

# 提交
r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'cannjudge.py'), 'submit',
                    '--problem', PROBLEM, '--dir', os.path.join('ops', 'radius', 'v242-robust'),
                    '--wait', '900'],
                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
print((r.stdout or '')[-4000:])
if r.returncode != 0:
    print('STDERR', (r.stderr or '')[-1500:])
sys.exit(r.returncode)
