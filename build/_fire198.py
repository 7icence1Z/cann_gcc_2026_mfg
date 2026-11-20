# -*- coding: utf-8 -*-
"""第 4 炮 v198-localj：md5 守卫 -> 等到 >= 01:31:33 -> 提交。

间隔硬门：上一炮 2026-11-18 01:01:33 已返回，用户要求相邻两次提交间隔 >= 30min。
"""
import datetime
import hashlib
import subprocess
import sys
import time

PKG = 'ops/radius/v198-localj'
KER = PKG + '/op_kernel/radius.cpp'
WANT = 'd5401b21'          # 8 位前缀（前面 3 炮都是用这个粒度记的）
WANT_BYTES = 14280
EARLIEST = datetime.datetime(2026, 11, 18, 1, 31, 33)


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


h = md5(KER)
n = len(open(KER, 'rb').read())
print('kernel md5 = %s  (%d B)' % (h.upper(), n))
assert n == WANT_BYTES, '字节数不符: %d != %d' % (n, WANT_BYTES)
assert h.startswith(WANT), 'md5 守卫失败: %s 不以 %s 开头' % (h, WANT)
assert b'\r\n' not in open(KER, 'rb').read(), 'CRLF 污染'
print('守卫 PASS')

now = datetime.datetime.now()
if now < EARLIEST:
    wait = (EARLIEST - now).total_seconds()
    print('现在 %s，等到 %s（%.0f s）' % (now.strftime('%H:%M:%S'), EARLIEST.strftime('%H:%M:%S'), wait))
    sys.stdout.flush()
    time.sleep(wait)

print('发射时间 %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
sys.stdout.flush()
r = subprocess.run([sys.executable, 'tools/cannjudge.py', 'submit',
                    '--problem', 'radius', '--dir', PKG, '--wait', '900'],
                   capture_output=True)
out = (r.stdout + b'\n' + r.stderr).decode('utf-8', 'replace')
print(out[-6000:])
print('returncode =', r.returncode)
