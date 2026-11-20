# -*- coding: utf-8 -*-
"""[v325] 本地 A/B 用例生成 + 对比驱动。

目的：证明「查询分块倒置扫描」与 v324 的逐查询扫描**逐字节相同**。
做法：用 hostsim 的 IO 模式（真实 kernel core + 固定输入 + 输出落盘），
      同一批用例分别以 RADIUS_QBLK = 0/1/2/4/8 跑，输出逐字节比对。
覆盖：D=2/3 × fp16/fp32 × K ∈ {1,4,8,32,64,128} × 单批/多批 × ign 0/1 × r ∈ {0,0.5,1,1.5,1e30}
"""
import json
import os
import random
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTD = os.path.join(ROOT, 'build', 'v325ab')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')


def hexbytes(bs):
    return bs.hex()


def pack_pts(pts, fp16):
    fmt = '<e' if fp16 else '<f'
    out = bytearray()
    for p in pts:
        for c in p:
            out += struct.pack(fmt, float(c))
    return bytes(out)


def make_case(rng, n, m, d, k, ign, fp16, r, batch):
    lo, hi = -2.0, 2.0
    x = [[rng.uniform(lo, hi) for _ in range(d)] for _ in range(n)]
    y = [[rng.uniform(lo, hi) for _ in range(d)] for _ in range(m)]
    if batch == 'single':
        px = [0, n]
        py = [0, m]
    elif batch == 'multi':
        bx = min(4, max(2, m // 3))
        cuts = sorted(rng.sample(range(0, n + 1), min(bx + 1, n + 1)))
        if cuts[0] != 0:
            cuts[0] = 0
        if cuts[-1] != n:
            cuts[-1] = n
        cuts = sorted(set(cuts))
        px = cuts
        by = len(cuts) - 1
        mycuts = sorted(set([0] + [rng.randint(0, m) for _ in range(by - 1)] + [m]))
        while len(mycuts) < by + 1:
            mycuts.append(m)
        py = mycuts
    else:  # y 多批，x 单批（bx=1 但 by>1）
        px = [0, n]
        by = 3
        cuts = sorted(set([0] + [rng.randint(0, m) for _ in range(by - 1)] + [m]))
        while len(cuts) < by + 1:
            cuts.append(m)
        py = cuts
    return {
        'n': n, 'm': m, 'd': d, 'k': k, 'ign': ign, 'fp16': fp16, 'r': r,
        'px': px, 'py': py, 'x': x, 'y': y,
    }


def write_case(path, c):
    toks = [str(c['n']), str(c['m']), str(c['d']), str(c['k']), str(c['ign']),
            'f16' if c['fp16'] else 'f32', repr(c['r']),
            str(len(c['px']) - 1), str(len(c['py']) - 1)]
    toks += [str(v) for v in c['px']]
    toks += [str(v) for v in c['py']]
    toks.append(hexbytes(pack_pts(c['x'], c['fp16'])))
    toks.append(hexbytes(pack_pts(c['y'], c['fp16'])))
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(' '.join(toks) + '\n')


def run_io(case_path, out_path, bn, qblk):
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    if qblk is None:
        env.pop('RADIUS_QBLK', None)
    else:
        env['RADIUS_QBLK'] = str(qblk)
    cmd = [sys.executable, '-B', HOSTSIM, '--kernel', KERNEL, '--io-case', case_path,
           '--io-out', out_path, '--io-bn', str(bn)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    if p.returncode != 0:
        print('  IO FAIL rc=%d\n%s\n%s' % (p.returncode, (p.stdout or '')[-1500:], (p.stderr or '')[-1500:]))
    return p.returncode


def main():
    os.makedirs(OUTD, exist_ok=True)
    rng = random.Random(20261119)
    spec = []
    # (n, m, d, k, ign, fp16, r, batch)
    for fp16 in (False, True):
        for d in (2, 3):
            for k in (1, 4, 8, 32, 64, 128):
                for batch in ('single', 'multi', 'ymulti'):
                    spec.append((64, 37, d, k, 0, fp16, 1.0, batch))
                    spec.append((200, 13, d, k, 1, fp16, 0.5, batch))
    # 退化：r=0（整段 -1）/ r 极大（全命中）/ 单点 / 单查询
    for fp16 in (False, True):
        for d in (2, 3):
            spec.append((50, 20, d, 8, 0, fp16, 0.0, 'single'))
            spec.append((50, 20, d, 8, 1, fp16, 1e30, 'single'))
            spec.append((1, 1, d, 4, 0, fp16, 1.0, 'single'))
            spec.append((1, 12, d, 16, 1, fp16, 1.0, 'single'))
            spec.append((120, 1, d, 32, 0, fp16, 1.0, 'multi'))
    fails = 0
    total = 0
    for idx, (n, m, d, k, ign, fp16, r, batch) in enumerate(spec):
        c = make_case(rng, n, m, d, k, ign, fp16, r, batch)
        cp = os.path.join(OUTD, 'c%03d.txt' % idx)
        write_case(cp, c)
        base = os.path.join(OUTD, 'c%03d.q0.bin' % idx)
        bn = 1 if idx % 2 == 0 else min(4, m)
        rc = run_io(cp, base, bn, None)
        if rc != 0:
            fails += 1
            continue
        with open(base, 'rb') as f:
            ref = f.read()
        for qb in (1, 2, 4, 8):
            oc = os.path.join(OUTD, 'c%03d.q%d.bin' % (idx, qb))
            if run_io(cp, oc, bn, qb) != 0:
                fails += 1
                continue
            with open(oc, 'rb') as f:
                got = f.read()
            total += 1
            if got != ref:
                fails += 1
                diff = sum(1 for a, b in zip(ref, got) if a != b)
                print('DIFF c%03d D=%d fp16=%d K=%d ign=%d r=%g %s bn=%d qblk=%d 字节差=%d'
                      % (idx, d, fp16, k, ign, r, batch, bn, qb, diff))
        if idx % 20 == 0:
            print('  ... c%03d/%d' % (idx, len(spec)))
    print('用例 %d，比对 %d 组，失败 %d' % (len(spec), total, fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
