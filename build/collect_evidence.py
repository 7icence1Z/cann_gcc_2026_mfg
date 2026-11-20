#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 v25 的全部证据一次性跑出来，UTF-8 落到 build/evidence.txt。

用法：python build/collect_evidence.py
"""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable
LOG = os.path.join(HERE, 'evidence.txt')

V25 = 'ops/radius/v25'
V12 = 'ops/radius/v12'
V22 = 'ops/radius/v22'
K25 = V25 + '/op_kernel/radius.cpp'
UPLOAD_8 = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]
SEG25 = {'RADIUS_SEG': '1', 'RADIUS_POLICY': 'v25'}
SEG22 = {'RADIUS_SEG': '1', 'RADIUS_POLICY': 'v22'}
SEGFULL = {'RADIUS_SEG': '0', 'RADIUS_POLICY': 'full'}

# (标题, 命令, 额外环境变量, 保留哪些行)
CMDS = [
    ('A1 hostsim 旧驱动(seg=0, 批内窗 ref) vs v25  —— 历史读数',
     [PY, 'tools/radius_hostsim.py', '--all', '--kernel', K25], {}, 'hi'),
    ('A2 hostsim 新驱动(seg=1, policy=v25) vs v25  —— 修完 seg 后的真读数',
     [PY, 'tools/radius_hostsim.py', '--all', '--kernel', K25], SEG25, 'hi'),
    ('A3 hostsim 新驱动(seg=1, policy=v22) vs v25  —— 对照: 造不出 x==y ⇒ 同 A2',
     [PY, 'tools/radius_hostsim.py', '--all', '--kernel', K25], SEG22, 'hi'),
    ('A4 hostsim 新驱动(seg=1, policy=v22) vs v22  —— 当前基线自证',
     [PY, 'tools/radius_hostsim.py', '--all', '--kernel', V22 + '/op_kernel/radius.cpp'], SEG22, 'hi'),
    ('A5 hostsim (seg=0, policy=full) vs v12  —— 用例 1 Pass 的全量窗语义',
     [PY, 'tools/radius_hostsim_w0.py', '--all', '--kernel', K25], {}, 'hi'),
    ('B1 pre_submit 默认（旧驱动 seg=0 + 批内窗 ref）',
     [PY, 'tools/pre_submit.py', V25, '--base', V12, '--semantics', 'contract'], {}, 'gate'),
    ('B2 pre_submit + RADIUS_SEG=1 RADIUS_POLICY=v25（权威工具、正确驱动）',
     [PY, 'tools/pre_submit.py', V25, '--base', V12, '--semantics', 'contract'], SEG25, 'gate'),
    ('B3 build/hostsim_edge.py（边界用例，双参考）',
     [PY, 'build/hostsim_edge.py'], {}, 'edge'),
]


def size_md5(rel):
    with open(os.path.join(ROOT, rel), 'rb') as f:
        b = f.read()
    return len(b), hashlib.md5(b).hexdigest()


def keep_lines(out, mode):
    if mode == 'gate':
        return [ln for ln in out.splitlines()
                if ln.strip().startswith(('OK   [', 'FAIL [', 'RESULT:'))]
    if mode == 'edge':
        ls = [ln for ln in out.splitlines() if ln.startswith(('[ OK ]', '[FAIL]', 'EDGE', 'CANARY', 'UNWRITTEN'))]
        return ls
    keep = []
    for ln in out.splitlines():
        s = ln.strip()
        if ('用例' in s and '不一致' in s) or s.startswith(('FAIL[', 'hostsim 模式', 'CANARY', 'stderr')):
            keep.append(ln)
    if len(keep) > 20:
        keep = keep[:10] + ['  ...(%d 行略)...' % (len(keep) - 14)] + keep[-4:]
    return keep


def main():
    try:
        sys.stdout.reconfigure(errors='replace')
    except Exception:
        pass
    buf = ['== v25 证据包（生成: python build/collect_evidence.py）==\n', '-- 上传 8 文件体积/md5 --']
    total = 0
    for rel in UPLOAD_8:
        n, h = size_md5(os.path.join(V25, rel))
        total += n
        buf.append('  %-34s %7d B  %s' % (rel, n, h))
    buf.append('  合计 %d B（红线 390 KB = 399360 B）\n' % total)

    for title, cmd, extra, mode in CMDS:
        env = dict(os.environ)
        env.pop('RADIUS_REF', None)
        env['PYTHONIOENCODING'] = 'utf-8'   # 中文 Windows：否则 hostsim 的 print 会转成 GBK
        env.pop('RADIUS_SEG', None)
        env.pop('RADIUS_POLICY', None)
        env.update(extra)
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', env=env)
        out = (p.stdout or '') + (p.stderr or '')
        buf.append('-- %s --' % title)
        buf.append('$ %s%s' % (' '.join('%s=%s' % (k, v) for k, v in sorted(extra.items())) + ' ' if extra else '',
                               ' '.join(cmd[1:])))
        buf.append('exit=%d' % p.returncode)
        kl = keep_lines(out, mode)
        buf.extend(kl if kl else ['(无输出)'])
        buf.append('')

    text = '\n'.join(buf) + '\n'
    with open(LOG, 'w', encoding='utf-8') as f:
        f.write(text)
    print(text)
    print('已写入 %s' % LOG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
