# -*- coding: utf-8 -*-
"""v226 收尾体检：LF-only / 控制字符 / 禁改文件的 md5 三要素 / NOTES 小节清单。"""
import hashlib
import io
import os
import re
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)

bad = []


def check_lf(path):
    with open(path, 'rb') as f:
        data = f.read()
    crlf = data.count(b'\r\n')
    lone_cr = data.count(b'\r') - crlf
    ctrl = [(i, b) for i, b in enumerate(data)
            if b < 0x20 and b not in (0x0a, 0x09)]
    ok = (crlf == 0 and lone_cr == 0 and not ctrl)
    print('%-46s %6d B  CRLF=%-3d 裸CR=%-3d 控制字符=%-3d %s'
          % (os.path.basename(path), len(data), crlf, lone_cr, len(ctrl),
             'OK' if ok else '!! BAD'))
    if not ok:
        bad.append((path, crlf, lone_cr, ctrl[:5]))


print('== 1) 生成的文本文件必须纯 LF、无控制字符 ==')
for p in ['ops/radius/v226-pxbatch/NOTES.md',
          'build/_v226_abc.py', 'build/_v226_abc.log',
          'build/_v226_gate_rerun.py', 'build/_v226_04_gate_rerun.log',
          'build/_v226_celldiff_rerun.py', 'build/_v226_03_cell_diff_rerun.log',
          'build/_v226_ref_snapshot.py']:
    check_lf(os.path.join(ROOT, p))

print('\n== 2) 禁改文件：op_kernel/radius.cpp 三要素 ==')
k = os.path.join(ROOT, 'ops/radius/v226-pxbatch/op_kernel/radius.cpp')
d = open(k, 'rb').read()
md5 = hashlib.md5(d).hexdigest()
lines = d.count(b'\n')
print('  md5   = %s   （要求 ee7d1329983569369743e44cdbfb07b3）%s'
      % (md5, 'OK' if md5 == 'ee7d1329983569369743e44cdbfb07b3' else '!! 不符'))
print('  bytes = %d       （要求 16011）%s' % (len(d), 'OK' if len(d) == 16011 else '!! 不符'))
print('  lines = %d       （要求 342）%s' % (lines, 'OK' if lines == 342 else '!! 不符'))
print('  CRLF  = %d       （要求 0）%s' % (d.count(b'\r\n'), 'OK' if d.count(b'\r\n') == 0 else '!! 不符'))
if md5 != 'ee7d1329983569369743e44cdbfb07b3' or len(d) != 16011 or lines != 342:
    bad.append(('kernel md5/size mismatch', md5, len(d), lines))

print('\n== 3) 包内文件清单（应只有 8 上传 + 1 NOTES）==')
for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, 'ops/radius/v226-pxbatch')):
    dirnames.sort()
    for fn in sorted(filenames):
        p = os.path.join(dirpath, fn)
        print('  %-40s %7d B' % (os.path.relpath(p, os.path.join(ROOT, 'ops/radius/v226-pxbatch')),
                                 os.path.getsize(p)))

print('\n== 4) NOTES.md 小节清单 + §5 状态 ==')
text = io.open(os.path.join(ROOT, 'ops/radius/v226-pxbatch/NOTES.md'),
               encoding='utf-8', newline='').read()
heads = [(i + 1, ln.rstrip()) for i, ln in enumerate(text.split('\n'))
         if re.match(r'^#{1,3} ', ln)]
for ln_no, h in heads:
    print('  L%-4d %s' % (ln_no, h))
sec5 = [ln for ln in text.split('\n') if re.match(r'^##\s*§?5', ln)]
print('\n  §5 提交读数 小节存在? %s （发炮后由 lead 填；必须 True 且含 sid/读数）'
      % bool(sec5))
if not sec5:
    bad.append(('§5 missing', sec5))
m_sid = re.search(r'6afc[0-9a-f]{20}', text)
m_prec = re.search(r'precision\s*=\s*0\.\d+', text)
print('   §5 sid = %s ；precision = %s'
      % (m_sid.group(0) if m_sid else '!! 缺', m_prec.group(0) if m_prec else '!! 缺'))
if not m_sid or not m_prec:
    bad.append(('§5 content incomplete', bool(m_sid), bool(m_prec)))
print('  NOTES 字节 = %d  行 = %d  （LF-only: %s）'
      % (len(text.encode('utf-8')), text.count('\n'),
         '\r\n' not in text))

print('\n== 5) 结论 ==')
print('  BAD = %s' % (bad if bad else '无'))
sys.exit(1 if bad else 0)
