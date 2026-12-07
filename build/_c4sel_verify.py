import hashlib
import io
import os
import re

ROOT = r'D:\cann_gcc_2026_mfg'
PKGS = ['v2390-delA', 'v2391-delB', 'v2392-delC', 'v2393-delD', 'v2394-delE']
OK = True
print('%-14s %-34s %8s  %-34s %s' % ('pkg', 'kernel md5', 'bytes', 'NOTES md5', '自检'))
for pkg in PKGS:
    kp = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    np_ = os.path.join(ROOT, 'ops', 'radius', pkg, 'NOTES.md')
    raw = io.open(kp, 'rb').read()
    kmd5 = hashlib.md5(raw).hexdigest()
    nraw = io.open(np_, 'rb').read()
    ntxt = nraw.decode('utf-8')
    # NOTES §1 表里必须出现真实的 kernel md5 与大小
    good = (kmd5 in ntxt) and (str(len(raw)) in ntxt)
    good = good and b'\r\n' not in nraw and not nraw.startswith(b'\xef\xbb\xbf')
    good = good and b'\xef\xbf\xbd' not in nraw
    ctrl = [c for c in ntxt if ord(c) < 0x20 and c not in '\n\t']
    good = good and not ctrl
    # 四个必需小节
    for sec in ['## 0.', '## 1.', '## 2.', '## 3.', '## 4.', '## 5.', '## 6.', '## 7.',
                '## 8.', '## 9.', '## 10.']:
        good = good and (sec in ntxt)
    good = good and ('未发' in ntxt)
    good = good and ('[UNVERIFIED]' in ntxt)
    if not good:
        OK = False
    print('%-14s %-34s %8d  %-34s %s'
          % (pkg, kmd5, len(raw), hashlib.md5(nraw).hexdigest(), 'OK' if good else 'FAIL'))
    print('   文件数=%d  文件=%s' % (len(os.listdir(os.path.join(ROOT, 'ops', 'radius', pkg))),
                                   ','.join(sorted(os.listdir(os.path.join(ROOT, 'ops', 'radius', pkg))))))
print('')
print('RESULT:', 'OK' if OK else 'FAIL')
