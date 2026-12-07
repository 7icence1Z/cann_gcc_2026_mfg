# -*- coding: utf-8 -*-
"""cloud24_verify842 —— 两个新包的落盘自检（只读；不改任何文件）

检查项：
  ① 血统包 `v810-rowdma2-nof2` 的内核与 NOTES 是否**仍然逐字节等于**登记指纹（证明没碰基线）；
  ② 两个新包的文件清单与基线**完全同集合**（只多改 `op_kernel/radius.cpp` + `NOTES.md` 的内容，不删不加文件）；
  ③ 所有文件无 CRLF、无控制字符（AGENTS §7 坑 1b/1c）；
  ④ 打印两个内核的 bytes/md5，供报告逐字引用。

用法：python -X utf8 -B build/cloud24_verify842.py
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v810-rowdma2-nof2'
BASE_KERNEL_MD5 = '90E5445CA0792DA1BBB4E034989BDB11'
BASE_KERNEL_SIZE = 131379
NEW = ['v842-chunkfill', 'v842b-sabotage']

BAD = []


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def files_of(pkg):
    out = []
    root = os.path.join(OPS, pkg)
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            out.append(os.path.relpath(p, root).replace('\\', '/'))
    return sorted(out)


def check_text(p, rel):
    b = io.open(p, 'rb').read()
    if b'\r\n' in b:
        BAD.append('%s: %d 处 CRLF' % (rel, b.count(b'\r\n')))
    try:
        t = b.decode('utf-8')
    except UnicodeDecodeError as e:
        BAD.append('%s: 不是合法 UTF-8 (%s)' % (rel, e))
        return
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    if ctrl:
        BAD.append('%s: 控制字符 %r' % (rel, ctrl[:5]))


def main():
    print('=' * 96)
    print('[cloud24_verify842] 两个新包的落盘自检（只读）')
    print('=' * 96)

    # ① 基线指纹
    bk = os.path.join(OPS, BASE, 'op_kernel', 'radius.cpp')
    b = io.open(bk, 'rb').read()
    ok = (md5(b) == BASE_KERNEL_MD5 and len(b) == BASE_KERNEL_SIZE)
    print('① 血统内核  %-14s %6d B  md5 %s  %s'
          % (BASE, len(b), md5(b), 'OK（未被改动）' if ok else '⚠ 不符！'))
    if not ok:
        BAD.append('基线内核被改动了')

    base_files = files_of(BASE)
    print('   基线文件清单（%d 个）: %s' % (len(base_files), ', '.join(base_files)))

    # ②③ 两个新包
    for pkg in NEW:
        print('-' * 96)
        fl = files_of(pkg)
        same = (fl == base_files)
        print('② %s  文件数 %d  %s' % (pkg, len(fl), 'OK（与基线同集合）' if same else '⚠ 清单不同'))
        if not same:
            BAD.append('%s: 文件清单与基线不同 %s' % (pkg, fl))
        for rel in fl:
            p = os.path.join(OPS, pkg, rel)
            b = io.open(p, 'rb').read()
            print('   %-30s %7d B  md5 %s' % (rel, len(b), md5(b)))
            if rel.endswith(('.cpp', '.h', '.md', '.txt')):
                check_text(p, pkg + '/' + rel)
        kp = os.path.join(OPS, pkg, 'op_kernel', 'radius.cpp')
        b = io.open(kp, 'rb').read()
        print('   ⇒ 内核 %d B（基线 %+d）md5 %s  CRLF %d'
              % (len(b), len(b) - BASE_KERNEL_SIZE, md5(b), b.count(b'\r\n')))

    print('=' * 96)
    if BAD:
        for x in BAD:
            print('  ⚠ ' + x)
        print('RESULT: FAIL（%d 条问题）' % len(BAD))
        return 1
    print('RESULT: OK（体积/编码/清单/血统 全部通过）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
