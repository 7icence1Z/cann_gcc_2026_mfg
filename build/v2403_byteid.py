# -*- coding: utf-8 -*-
"""v2403-recheckrep 的「逐字节相同」硬证：父包 vs 本包，34 用例原始输出逐文件比。

run_suite.py 把每个用例的内核原始输出存到 `build/v2202_suite/_out/<包名>_<name>_b<bn>.txt`
（L554 `out = os.path.join(OUTD, '%s_%s.txt' % (pkg, tag))`，L556 `ab.run(exe, c, out, bn)`）。
本脚本：跑父包 --keep → 把 txt 拷到 `build/v2403_base_out/` → 跑本包 --keep → 逐文件比字节。

用法： python -X utf8 -B build/v2403_byteid.py
"""
import glob
import hashlib
import io
import os
import shutil
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
OUTD = os.path.join(ROOT, 'build', 'v2202_suite', '_out')
SAVE = os.path.join(ROOT, 'build', 'v2403_base_out')
BASE = 'v2335-us4-fma'
PKG = 'v2403-recheckrep'


def run_suite(pkg):
    r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                        os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'), pkg, '--keep'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    tail = [ln for ln in (r.stdout or '').split('\n') if '用例' in ln or 'RESULT' in ln]
    print('[%s] %s' % (pkg, ' | '.join(tail)))
    return (r.stdout or '')


def dump_files(pkg):
    return sorted(glob.glob(os.path.join(OUTD, '%s_*.txt' % pkg)))


def main():
    run_suite(BASE)
    files = dump_files(BASE)
    if not files:
        raise SystemExit('父包没产出 dump 文件，检查 _out')
    if os.path.isdir(SAVE):
        shutil.rmtree(SAVE)
    os.makedirs(SAVE)
    for p in files:
        shutil.copyfile(p, os.path.join(SAVE, os.path.basename(p)))
    print('  父包 dump 已存 %d 个 → %s' % (len(files), os.path.relpath(SAVE, ROOT)))

    run_suite(PKG)
    mine = dump_files(PKG)
    print('  本包 dump %d 个' % len(mine))

    bad = []
    n = 0
    for p in mine:
        tag = os.path.basename(p)[len(PKG) + 1:]
        q = os.path.join(SAVE, '%s_%s' % (BASE, tag))
        if not os.path.isfile(q):
            bad.append('%s 缺父包对照' % tag)
            continue
        nb = io.open(p, 'rb').read()
        bb = io.open(q, 'rb').read()
        n += 1
        if nb != bb:
            bad.append('%s  本 %d B / 父 %d B  md5 %s vs %s' % (
                tag[:34], len(nb), len(bb), hashlib.md5(nb).hexdigest()[:12],
                hashlib.md5(bb).hexdigest()[:12]))
    print('-' * 96)
    print('  逐字节比较：%d 个 dump，不同 %d 个' % (n, len(bad)))
    for b in bad[:10]:
        print('    └ %s' % b)
    print('RESULT: %s —— %s' % ('BYTE-IDENTICAL' if (n > 0 and not bad) else 'DIFF/缺文件', PKG))


if __name__ == '__main__':
    main()
