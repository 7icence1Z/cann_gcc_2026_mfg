# -*- coding: utf-8 -*-
"""一键复现：跑 probe.py（三 fixture 实测）+ ledger.py（台账），把原始输出存成 OUT.txt。

    python -X utf8 -B build/hitsort/run_all.py

取证纪律：OUT.txt 里同时写 时间 / 命令 / 脚本 md5 / 父包 md5 ⇒ 任何读数都能追回来源。
"""
import hashlib
import io
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2571-yub'
BN = sys.argv[2] if len(sys.argv) > 2 else '40'


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''):
            h.update(blk)
    return h.hexdigest()


def run(args):
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B'] + args,
                       cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return (p.stdout or '') + (p.stderr or ''), p.returncode


def main():
    out = []
    out.append('# hitsort 取证输出  ' + time.strftime('%Y-%m-%d %H:%M:%S'))
    out.append('# cwd=%s  pkg=%s  bn=%s  python=%s' % (ROOT, PKG, BN, sys.version.split()[0]))
    for name in ('probe.py', 'ledger.py', 'audit_lead.py'):
        out.append('# md5(%s) = %s' % (name, md5(os.path.join(HERE, name))))
    align = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
    out.append('# md5(%s/op_kernel/radius.cpp) = %s' % (PKG, md5(align)))
    out.append('')
    rcs = {}
    for name, args in (
        ('probe.py', ['build/hitsort/probe.py', PKG, BN]),
        ('ledger.py', ['build/hitsort/ledger.py']),
        ('audit_lead.py', ['build/hitsort/audit_lead.py']),
    ):
        out.append('=' * 118)
        out.append('### $ python -X utf8 -B build/hitsort/%s %s   (cwd=%s)' % (
            name, ' '.join(args[2:]), ROOT))
        out.append('=' * 118)
        txt, rc = run(args)
        rcs[name] = rc
        out.append(txt.rstrip('\n'))
        out.append('')
    body = '\n'.join(out) + '\n'
    dst = os.path.join(HERE, 'OUT.txt')
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(body)
    print('写入 %s  (%d B, %d 行)' % (dst, len(body.encode('utf-8')), body.count('\n')))
    print('rc: %s' % rcs)
    return 0 if all(v == 0 for v in rcs.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
