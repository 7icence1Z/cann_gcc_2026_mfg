# -*- coding: utf-8 -*-
"""build/c4abs/check.py —— v2526/v2527 包体自检（换行/控制字符/BOM/体积/md5/与基线的 diff）。

用法: python -X utf8 -B build/c4abs/check.py
"""
import hashlib
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2523-c4dbl')
PKGS = ['v2526-c4abs-fill', 'v2527-c4abs-scan']
BASE_HOST_MD5 = '3A9117F4CBEC71B55C9DC38203ABCD38'
BASE_K_MD5 = '4FA010AEFF5DC90DEC3D899BEBF56E37'


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def body_check(tag, p):
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    bad = t.count('\ufffd')
    bom = b.startswith(b'\xef\xbb\xbf')
    print('  %-22s %7d B  md5=%s' % (tag, len(b), md5(b)))
    print('  %-22s crlf=%d bareCR=%d ctrl=%d ufffd=%d bom=%s' %
          ('', crlf, cr - crlf, len(ctrl), bad, bom))
    ok = (crlf == 0 and cr == 0 and len(ctrl) == 0 and bad == 0 and not bom)
    if not ok:
        print('  %-22s *** 体检失败 ***' % '')
    return ok


def main():
    allok = True
    base_k = open(os.path.join(BASE, 'op_kernel', 'radius.cpp'), 'rb').read()
    base_host = open(os.path.join(BASE, 'op_host', 'radius.cpp'), 'rb').read()
    assert md5(base_k) == BASE_K_MD5, '基线 kernel md5 漂移'
    assert md5(base_host) == BASE_HOST_MD5, '基线 host md5 漂移'
    for pkg in PKGS:
        d = os.path.join(ROOT, 'ops', 'radius', pkg)
        print('=' * 78)
        print(pkg)
        kp = os.path.join(d, 'op_kernel', 'radius.cpp')
        hp = os.path.join(d, 'op_host', 'radius.cpp')
        kh = open(kp, 'rb').read()
        hh = open(hp, 'rb').read()
        print('  kernel: %d B / %d 行 / md5=%s' % (len(kh), kh.count(b'\n'), md5(kh)))
        print('  host  : %d B / md5=%s  %s' %
              (len(hh), md5(hh), 'OK(逐字节同 v2523)' if hh == base_host else '*** 不同 ***'))
        allok &= body_check('kernel', kp)
        allok &= body_check('host', hp)
        tot = 0
        for fn in ('radius.cpp', 'radius_tiling.h', 'tiling_key_radius.h'):
            tot += os.path.getsize(os.path.join(d, 'op_kernel', fn))
        tot += len(hh)
        print('  源合计: %d B  %s (<390000)' % (tot, 'OK' if tot < 390000 else '*** 超限 ***'))
        allok &= (tot < 390000)
        # 与基线的逐行 diff
        a = base_k.decode('utf-8').split('\n')
        b = kh.decode('utf-8').split('\n')
        import difflib
        dl = list(difflib.unified_diff(a, b, 'v2523', pkg, n=2, lineterm=''))
        print('  diff vs v2523: %d 条 unified 行' % len(dl))
        for ln in dl:
            print('    ' + ln)
    print('=' * 78)
    print('RESULT:', 'OK' if allok else 'FAIL')
    return 0 if allok else 1


if __name__ == '__main__':
    sys.exit(main())
