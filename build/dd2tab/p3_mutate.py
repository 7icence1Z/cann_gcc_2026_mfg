# -*- coding: utf-8 -*-
"""突变自证：在 v2563-dd2tab 内部逐处打错，跑 gate#2，读红/绿，再逐字节还原。

三处新"改动面"：
  M1 内核 DD==2 恒等表种子（段①）：`(float)j` -> `(float)(j + 1)`
  M2 内核 DD==2 解交错掩码（段③）：`0x55555555` -> `0xAAAAAAAA`
  M3 host `cap` 规则（本包真正的唯一机制）：`cap > 12` -> `cap > 999`（等于关掉规则）
M1/M2 期望红（证明 gate#2 真的在跑 DD==2 的三段）；M3 期望绿 ⇒ 必须明写「本机零覆盖」。
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = os.getcwd()
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2563-dd2tab')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(PKG, 'op_host', 'radius.cpp')
BACK = os.path.join(ROOT, 'build', 'dd2tab', 'pristine')
os.makedirs(BACK, exist_ok=True)

PRIS = {KER: ('4E90E5C9A4B6AF032A6493B93B0ECCAD', 363466),
        HOST: ('21569BC4683130A01ABC67E4D91D69F1', 24610)}
for p in PRIS:
    dst = os.path.join(BACK, os.path.basename(os.path.dirname(p)) + '_' + os.path.basename(p))
    if not os.path.exists(dst):
        shutil.copyfile(p, dst)
    assert open(dst, 'rb').read() == open(p, 'rb').read(), 'pristine backup mismatch ' + p
    print('backup  ok  %s -> %s' % (p, dst))


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()


def run_gate(tag):
    cmd = [sys.executable, '-X', 'utf8', '-B', r'build\uslean2\harness_uslean32.py',
           'v2563-dd2tab', '--bns=40']
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True)
    out = (r.stdout or b'').decode('utf-8', 'replace') + (r.stderr or b'').decode('utf-8', 'replace')
    log = os.path.join(ROOT, 'build', 'dd2tab', 'mut_%s_gate2.log' % tag)
    io.open(log, 'w', encoding='utf-8', newline='\n').write(out)
    tail = [l for l in out.split('\n') if '用例' in l or 'RESULT' in l]
    d2 = [l for l in out.split('\n') if ('d2' in l or 'f16' in l or 'by3' in l) and 'PASS' in l or 'FAIL' in l]
    fails = [l for l in out.split('\n') if 'FAIL' in l]
    print('  gate2 rc=%d | %s' % (r.returncode, ' / '.join(t.strip() for t in tail)))
    if fails:
        print('  FAIL rows (%d):' % len(fails))
        for l in fails[:8]:
            print('    ' + l.strip()[:150])
    else:
        print('  FAIL rows: 0')
    print('  D2/f16/by3 rows sample:')
    for l in [x for x in out.split('\n') if ('d2k' in x or 'by3' in x or 'f16-n' in x)][:6]:
        print('    ' + l.strip()[:150])
    return r.returncode, fails


MUT = [
    ('M1_table_seed', KER, 'ixf.SetValue((uint32_t)j, (float)j);',
     'ixf.SetValue((uint32_t)j, (float)(j + 1));'),
    ('M2_deint_mask', KER, 'Duplicate(pmsk, (int32_t)0x55555555, (int32_t)nwtot);',
     'Duplicate(pmsk, (int32_t)0xAAAAAAAA, (int32_t)nwtot);'),
    ('M3_host_cap_off', HOST, '(m < 128) && (cap > 12)) { cap = 12; }',
     '(m < 128) && (cap > 999)) { cap = 12; }'),
]

for tag, path, old, new in MUT:
    print('=' * 30, tag, os.path.basename(path))
    src = io.open(path, encoding='utf-8', newline='').read()
    n = src.count(old)
    print('  pattern occurrences = %d' % n)
    if n != 1:
        print('  !! skip (need exactly 1)')
        continue
    io.open(path, 'w', encoding='utf-8', newline='\n').write(src.replace(old, new))
    print('  mutated: %s -> %s' % (old, new))
    print('  md5 now = %s (should differ)' % md5(path))
    try:
        run_gate(tag)
    finally:
        bak = os.path.join(BACK, os.path.basename(os.path.dirname(path)) + '_' + os.path.basename(path))
        shutil.copyfile(bak, path)
        h, sz = PRIS[path]
        now = md5(path)
        print('  RESTORED md5=%s size=%d  (expect %s / %d)  %s' % (
            now, os.path.getsize(path), h, sz, 'OK' if (now == h and os.path.getsize(path) == sz) else '*** MISMATCH ***'))

print('=' * 30, 'final state')
for p, (h, sz) in PRIS.items():
    print('%s  md5=%s size=%d  %s' % (p, md5(p), os.path.getsize(p), 'OK' if (md5(p) == h and os.path.getsize(p) == sz) else 'BAD'))
