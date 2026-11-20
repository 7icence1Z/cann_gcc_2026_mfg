# -*- coding: utf-8 -*-
"""[v325] 本地 A/B：一次编译、多次运行（qblk 由 argv[4] 传入）。

证明「查询分块倒置扫描」与 v324 的逐查询扫描**逐字节相同**：
同一批用例分别以 qblk = 0/1/2/4/8 跑，输出逐字节比对。
"""
import importlib.util
import os
import random
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTD = os.path.join(ROOT, 'build', 'v325ab')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')


def load_sim():
    spec = importlib.util.spec_from_file_location('radius_hostsim', HOSTSIM)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def pack_pts(pts, fp16):
    fmt = '<e' if fp16 else '<f'
    out = bytearray()
    for p in pts:
        for c in p:
            out += struct.pack(fmt, float(c))
    return bytes(out)


def make_case(rng, n, m, d, k, ign, fp16, r, batch):
    x = [[rng.uniform(-2.0, 2.0) for _ in range(d)] for _ in range(n)]
    y = [[rng.uniform(-2.0, 2.0) for _ in range(d)] for _ in range(m)]
    if batch == 'single':
        px = [0, n]
        py = [0, m]
    elif batch == 'multi':
        nb = min(4, max(2, max(1, n) // 2))
        cuts = sorted(set([0] + [rng.randint(0, n) for _ in range(nb - 1)] + [n]))
        px = cuts
        by = len(cuts) - 1
        mycuts = sorted(set([0] + [rng.randint(0, m) for _ in range(by - 1)] + [m]))
        while len(mycuts) < by + 1:
            mycuts.append(m)
        py = mycuts
    else:  # x 单批、y 多批（bx=1, by>1 ⇒ seg=true）
        px = [0, n]
        by = 3
        cuts = sorted(set([0] + [rng.randint(0, m) for _ in range(by - 1)] + [m]))
        while len(cuts) < by + 1:
            cuts.append(m)
        py = cuts
    return {'n': n, 'm': m, 'd': d, 'k': k, 'ign': ign, 'fp16': fp16, 'r': r,
            'px': px, 'py': py, 'x': x, 'y': y}


def write_case(path, c):
    toks = [str(c['n']), str(c['m']), str(c['d']), str(c['k']), str(c['ign']),
            'f16' if c['fp16'] else 'f32', repr(c['r']),
            str(len(c['px']) - 1), str(len(c['py']) - 1)]
    toks += [str(v) for v in c['px']]
    toks += [str(v) for v in c['py']]
    toks.append(pack_pts(c['x'], c['fp16']).hex())
    toks.append(pack_pts(c['y'], c['fp16']).hex())
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(' '.join(toks) + '\n')


def build(m):
    core = m.extract_core(KERNEL)
    drv = (m.DRIVER.replace('__G_SEG__', '1').replace('__G_POLICY__', '0')
           .replace('__G_CAPR__', '456')
           .replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);')
           .replace('__QBLK_ASSIGN__', 'a.qblk = g_qblk;'))
    cut = drv.index('int main(')
    iom = m.IO_MAIN.replace('int64_t bn = (argc > 3) ? atoll(argv[3]) : 1;',
                            'int64_t bn = (argc > 3) ? atoll(argv[3]) : 1;\n'
                            '    g_qblk = (argc > 4) ? atoll(argv[4]) : 0;')
    assert 'g_qblk = (argc > 4)' in iom, 'IO_MAIN 里没找到 bn 那行'
    src = m.PRELUDE + m.HELPER + m.HALF_REF + 'static long long g_qblk = 0;\n' + core + drv[:cut] + iom
    os.makedirs(OUTD, exist_ok=True)
    sp = os.path.join(OUTD, 'ab.cpp')
    exe = os.path.join(OUTD, 'ab.exe')
    with open(sp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    p = subprocess.run(['g++', '-O2', '-std=c++17', '-w', '-o', exe, sp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败:\n' + (p.stderr or '')[:4000])
        return None
    return exe


def run(exe, case_path, out_path, bn, qblk):
    p = subprocess.run([exe, case_path, out_path, str(bn), str(qblk)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('  运行失败 rc=%d qblk=%d\n%s' % (p.returncode, qblk, (p.stderr or '')[-800:]))
        return False
    return True


def main():
    m = load_sim()
    exe = build(m)
    if exe is None:
        return 1
    rng = random.Random(20261119)
    spec = []
    for fp16 in (False, True):
        for d in (2, 3):
            for k in (1, 4, 8, 32, 64, 128):
                for batch in ('single', 'multi', 'ymulti'):
                    spec.append((64, 37, d, k, 0, fp16, 1.0, batch))
                    spec.append((200, 13, d, k, 1, fp16, 0.5, batch))
    for fp16 in (False, True):
        for d in (2, 3):
            spec.append((50, 20, d, 8, 0, fp16, 0.0, 'single'))
            spec.append((50, 20, d, 8, 1, fp16, 1e30, 'single'))
            spec.append((1, 1, d, 4, 0, fp16, 1.0, 'single'))
            spec.append((1, 12, d, 16, 1, fp16, 1.0, 'single'))
            spec.append((120, 1, d, 32, 0, fp16, 1.0, 'multi'))
    fails = 0
    total = 0
    for idx, (n, m_, d, k, ign, fp16, r, batch) in enumerate(spec):
        c = make_case(rng, n, m_, d, k, ign, fp16, r, batch)
        cp = os.path.join(OUTD, 'c%03d.txt' % idx)
        write_case(cp, c)
        bn = 1 if idx % 2 == 0 else min(4, m_)
        base = os.path.join(OUTD, 'c%03d.q0.bin' % idx)
        if not run(exe, cp, base, bn, 0):
            fails += 1
            continue
        with open(base, 'rb') as f:
            ref = f.read()
        for qb in (1, 2, 4, 8):
            oc = os.path.join(OUTD, 'c%03d.q%d.bin' % (idx, qb))
            if not run(exe, cp, oc, bn, qb):
                fails += 1
                continue
            with open(oc, 'rb') as f:
                got = f.read()
            total += 1
            if got != ref:
                fails += 1
                nd = sum(1 for a, b in zip(ref, got) if a != b)
                print('DIFF c%03d D=%d fp16=%d K=%d ign=%d r=%g %s bn=%d qblk=%d 字节差=%d'
                      % (idx, d, fp16, k, ign, r, batch, bn, qb, nd))
    print('用例 %d，比对 %d 组，失败 %d' % (len(spec), total, fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
