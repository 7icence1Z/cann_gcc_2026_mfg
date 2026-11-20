# -*- coding: utf-8 -*-
"""hypmatrix：辅助轴扫（核数 bn / 输出基址偏移 off_bytes）。

为什么这两条轴要单独扫：
  * bn —— `KernelRadius::Process()` 按**绝对 64 B 缓存行**分配输出槽位；
    单核与多核的槽位**归属**不同（谁写哪几槽），但每槽的**值**必须与单核完全相同。
  * off  —— 输出基址 64 B 对齐时走快路径，不对齐走慢路径（`RadiusPut` 的 a0/b0/a1/b1 保护）。
    两条路径必须给出同一份输出。
  这两条轴不是 H1–H4，但一旦它们在向量路径上分岔，就会把"逐字节相同"的结论撕开一个口子。

用法： python -B build/research/hypmatrix/sweep.py
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, 'gen')
BIN = os.path.join(HERE, 'bin')
LOG = os.path.join(HERE, 'logs')

BNS = [1, 3, 7, 40]
OFFS = [0, 8, 56]
TARGETS = [('vec', 'h0000'), ('vec', 'h1111'), ('prefix', 'h0000')]


def load(path):
    rows = []
    for line in io.open(path, 'r', encoding='utf-8'):
        t = line.split()
        if t:
            rows.append((t[0], [int(v) for v in t[2:]]))
    return rows


def ct(t):
    return (0, 0, 0, 0) if t == 'h0000' else (1, 0, 0, 1)


def run(binname, out, combo, bn, off):
    cmd = [os.path.join(BIN, binname), os.path.join(GEN, 'cases_all.txt'),
           os.path.join(GEN, out), str(combo[0]), str(combo[1]), str(combo[2]),
           str(combo[3]), str(bn), str(off)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('FAIL %s\n%s' % (' '.join(cmd), (p.stderr or '')[-2000:]))
    return load(os.path.join(GEN, out))


def main():
    ref = run('novec.exe', 'sw_ref.txt', (0, 0, 0, 0), 1, 0)
    lines = ['bin\tcombo\tbn\toff\tdiff_vs_novec_bn1off0\tdiff_vs_novec_same_bnoff\tstats']
    n = len(ref)
    for binname, tag in TARGETS:
        c = ct(tag)
        for bn in BNS:
            for off in OFFS:
                got = run(binname + '.exe', 'sw.txt', c, bn, off)
                base = run('novec.exe', 'sw_base.txt', (0, 0, 0, 0), bn, off)
                assert len(got) == n and len(base) == n
                d_ref = sum(1 for i in range(n) if got[i][1] != ref[i][1])
                d_same = sum(1 for i in range(n) if got[i][1] != base[i][1])
                lines.append('%s\t%s\t%d\t%d\t%d\t%d\t' % (binname, tag, bn, off, d_ref, d_same))
                print(lines[-1].rstrip())
    with io.open(os.path.join(LOG, 'sweep.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    print('[sweep] -> logs/sweep.tsv')


if __name__ == '__main__':
    main()
