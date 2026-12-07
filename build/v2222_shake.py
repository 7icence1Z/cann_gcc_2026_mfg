# -*- coding: utf-8 -*-
# [v2222-us4-break] 机制触达证明：在 H3/H4 两处各注入一个"故意改错 1 位"的变异体，
#   跑同一套 34 用例，看**到底哪些用例会红**。红的集合 = 该代码段真被执行的格子集合。
#   （本仓没有 NPU，这是唯一能证明"新核在 µs 四格上真跑了"的手段：静态行号只能证存在，
#     动态变色才能证执行。跑完自动用 build/v2222_make.py 复原。）
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2222-us4-break')
K = os.path.join(PKG, 'op_kernel', 'radius.cpp')
OUT = os.path.join(ROOT, 'build', 'v2202_suite', '_out')

H3_BAD_FROM = 'Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);'
H3_BAD_TO = 'Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -2.0f, kk8i);'
H4_BAD_FROM = 'scXbe = a.px[scB + 1];'
H4_BAD_TO = 'scXbe = a.px[scB + 1] + 1;'


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def parse_fails():
    """从 suite 输出里解析失败用例名。"""
    fails = []
    for line in rd(os.path.join(ROOT, 'build', 'v2202_suite', '_last_shake.txt')).split('\n'):
        if ' FAIL ' in line:
            fails.append(line.strip().split()[0])
    return fails


def run(tag):
    p = subprocess.run([sys.executable, '-B', 'build/v2202_suite/run_suite.py', 'v2222-us4-break'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    txt = p.stdout + '\n' + p.stderr
    wr(os.path.join(ROOT, 'build', 'v2202_suite', '_last_shake.txt'), txt)
    ok = 'RESULT: PASS' in txt
    fails = []
    for line in txt.split('\n'):
        m = re.match(r'^(\S+)\s+b\d+\s+(PASS|FAIL)', line.strip())
        if m and m.group(2) == 'FAIL':
            fails.append(m.group(1))
    print('[%s] RESULT: %s   失败用例 %d 个: %s'
          % (tag, 'PASS' if ok else 'FAIL', len(fails), ','.join(fails) if fails else '-'))
    return fails


def main():
    orig = rd(K)
    res = {}
    for tag, frm, to in (('shake-H0(距离 Adds 立刻 -1，探 是否进 RadiusSmallDirect)',
                          'Adds(d2[t * asw], c0, -yy0[t], al);',
                          'Adds(d2[t * asw], c0, -yy0[t] - 1.0f, al);'),):
        n = orig.count(frm)
        assert n == 1, (tag, n)
        wr(K, orig.replace(frm, to, 1))
        res[tag] = run(tag)
    wr(K, orig)   # 复原
    import hashlib
    print('复原后 kernel md5 = %s' % hashlib.md5(rd(K).encode('utf-8')).hexdigest())


if __name__ == '__main__':
    main()
