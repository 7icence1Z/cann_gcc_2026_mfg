# -*- coding: utf-8 -*-
"""u1660_inst.py -- v1660-union 的**机制执行计数**（AGENTS §9 ⑳：只报"六门全绿"不合格）。

三个机制各自的"到底跑了几次"在这里分三列回答，口径全部是**同一批本地 fixture + 判题拓扑 bn=40**：

  [BLK]  每 (核, 块序, 旋转) 打印一次 ⇒ Sum = 全网格块访问次数；块/查询 = Sum / Σnq
         ⇒ **v1650** 的唯一效果就是这个数（NB 2048→3008 ⇒ 块访问 ↓），逐包对比即可定位
  [FS]   v1630 的全命中段快通道执行次数（= 一条 32 lane 段走了"按序直接写"）
  STAT   shim2dt.h 的只读计数器 `get`/`set`（UB 标量读/写次数）⇒ **v1620** 的效果就是这两个数变小

归因用的两个基线（都是运算符，不是猜测）：
  v940-c2vec       ⇒ 整栈差（三个机制的总和）
  v1650-c3nb2k     ⇒ 只有 {v1630, v1620} 的差，且 v1630 只在 `segGate` 打开的 c6 形状上开
                      （c6 的 nq=1076 > QREG_MAX=8 ⇒ v1620 在 c6 上恒关）⇒ 列与列不串味
判据：
  ① 同一 (包, 用例, bn) 的 A 列（标量链）与 B 列（向量臂）落盘逐字节相同；
  ② c6 形状上 v1660-union 的 [FS] > 0 且 v940 的 [FS] 不存在（= 该机制确实执行了）；
  ③ v1620 的闸开（ceil(m/bn) <= 8）时 `get/set` 严格小于 v1650，闸关时逐值相同。

⚠️ 这是**本地仿真**：只证语义与计数，不含任何时间量，不是性能证据。
用法：python -X utf8 -B build\\u1660_inst.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, 'research', '2dtile', '_u1660')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKGS = ['v940-c2vec', 'v1650-c3nb2k', 'v1660-union']
ANCH_QM = 'const int64_t QM  = GRID_QMAX;'
ANCH_BLK = 'for (int64_t nbase = lo; nbase < hi && remain > 0; nbase += NB) {'
ANCH_FS = 'if (mw == 0xFFFFFFFFu) {'

P_QM = '    fprintf(stderr, "CORE %lld %lld\\n", (long long)qs0, (long long)qs1);'
P_BLK = '            fprintf(stderr, "BLK %lld\\n", (long long)nbase);'
P_FS = ('        fprintf(stderr, "FS %lld %lld %d %lld\\n", (long long)qi, (long long)nbase, '
        '(int)s, (long long)cntq);')


def patch(core, want_fs):
    out, nqm, nblk, nfs = [], 0, 0, 0
    for ln in core.split('\n'):
        out.append(ln)
        if ln.strip() == ANCH_QM:
            out.append(P_QM); nqm += 1
        if ln.strip() == ANCH_BLK:
            out.append(P_BLK); nblk += 1
        if ln.strip() == ANCH_FS:
            out.append(P_FS); nfs += 1
    assert nqm == 1, 'QM 锚点 %d' % nqm
    assert nblk == 1, 'BLK 锚点 %d' % nblk
    if want_fs:
        assert nfs == 1, 'FS 锚点 %d' % nfs
    return '\n'.join(out)


def compose(pkg, vec, tag, want_fs=False):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    core = patch(core, want_fs)
    parts = ['// 自动生成，勿手改（build/u1660_inst.py）  %s  %s' % (pkg, tag),
             '#include <cstdio>', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
             core, drv]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe


# ---- ① c6 形状（v1630 的作用面；n=8192 = c6 的 n 上界、k=16）----
C6 = [
    ('c6n8192-r100-fullk',  8192, 1301,  2, 16, 100.0, 'f32', False, False, 4,   [40]),
    ('c6n8192-r100-ign',    8192, 8192,  2, 16, 100.0, 'f32', True,  True,  4,   [40]),
    ('c6n8192-r2-mid',      8192, 1301,  2, 16, 2.0,   'f32', False, False, 4,   [40]),
    ('c6n8192-r6-sparse',   8192, 1301,  2, 16, 6.0,   'f32', False, False, 400, [40]),
    ('c6n8192-r100-judgeM', 8192, 52028, 2, 16, 100.0, 'f32', False, False, 4,   [40]),
]
# ---- ② c3 形状（v1650 的作用面；fp16 / D=2 / k=64 / n=16384 / m=1536）----
C3 = [('c3like-n16384-m1536-d2k64-f16', 16384, 1536, 2, 64, 6.0, 'f16', 400, [40])]
# ---- ③ µs 四格形状（v1620 的作用面；m=75/20 ⇒ ceil(m/40) <= 2 <= QREG_MAX）----
Q = [
    ('c1like-n4097-m75-d3k32',  4097,  75, 3, 32, 6.0, 'f32', 400),
    ('c2like-n4097-m20-d2k32',  4097,  20, 2, 32, 6.0, 'f32', 400),
    ('c7like-n4097-m75-d3k32',  4097,  75, 3, 32, 6.0, 'f16', 400),
    ('c8like-n2049-m20-d2k32',  2049,  20, 2, 32, 6.0, 'f16', 400),
    ('m257-d3k8 (gate closed)', 1025, 257, 3, 8,  6.0, 'f32', 400),
]


def parse(err):
    d = {'blk': 0, 'fs': 0, 'ncore': 0, 'snq': 0, 'fsq': set(), 'cores': []}
    for ln in err.split('\n'):
        if ln.startswith('BLK '):
            d['blk'] += 1
        elif ln.startswith('FS '):
            d['fs'] += 1
            d['fsq'].add(int(ln.split()[1]))
        elif ln.startswith('CORE '):
            a = ln.split()
            d['ncore'] += 1
            d['snq'] += int(a[2]) - int(a[1])
            d['cores'].append((int(a[1]), int(a[2])))
        for pre in ('STAT ', 'ST2 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    d['okcore'] = sum(1 for a, b in d['cores'] if any(a <= q < b for q in d['fsq']))
    return d


def main():
    ex = {}
    for pkg in PKGS:
        ex[(pkg, 'A')] = compose(pkg, False, 'A', want_fs=(pkg == 'v1660-union'))
        ex[(pkg, 'B')] = compose(pkg, True, 'B', want_fs=(pkg == 'v1660-union'))
    print('== v1660-union 机制执行计数（本地仿真；只证语义与计数，不是性能证据）==')
    bad = 0
    tbl = {}
    for (nm, n, m, d, k, r, dt, ign, same, half, bns) in C6:
        seed = (zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(nm, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        for bn in bns:
            row = {}
            for pkg in PKGS:
                rA, eA = ab.run(ex[(pkg, 'A')], c, os.path.join(OUTD, '%s.%s.b%d.A.txt' % (pkg, nm, bn)), bn)
                rB, eB = ab.run(ex[(pkg, 'B')], c, os.path.join(OUTD, '%s.%s.b%d.B.txt' % (pkg, nm, bn)), bn)
                row[pkg] = (rA, rB, parse(eB))
                bad += 0 if (rA is not None and rA == rB) else 1
            tbl[(nm, bn)] = row
    print('')
    print('== ① v1630（全命中段快通道）+ 块访问：c6 形状（n=8192 / k=16 / d=2 / bn=40）==')
    print('   分段臂闸：segGate = (每核 nq)·k > 4096 —— 只有 判题 m=43008 量级的核才过闸')
    print('   %-22s %6s %5s %5s %-8s | %s' % ('case', 'm', 'cores', 'Σnq', 'segGate',
                                             ' '.join('%-28s' % p for p in PKGS)))
    for (nm, bn), row in tbl.items():
        cells = []
        for pkg in PKGS:
            s = row[pkg][2]
            cells.append('blk=%-5d FS=%-6d get=%-8d' % (s['blk'], s['fs'], s.get('get', -1)))
        s0 = row['v1660-union'][2]
        sg = (s0['snq'] // max(1, s0['ncore'])) * [t for t in C6 if t[0] == nm][0][4]
        print('   %-22s %6d %5d %5d %-8s | %s'
              % (nm, [t for t in C6 if t[0] == nm][0][2], s0['ncore'], s0['snq'],
                 '%d %s' % (sg, 'ON ' if sg > 4096 else 'off'), ' | '.join(cells)))
    for (nm, bn), row in tbl.items():
        m = [t for t in C6 if t[0] == nm][0][2]
        for pkg in PKGS:
            if not (row[pkg][0] is not None and row[pkg][0] == row[pkg][1]):
                print('   !! A!=B  %-22s %s' % (pkg, nm))
                bad += 1
        s = row['v1660-union'][2]
        if s['snq'] != m:
            print('   !! Σnq != m  %-22s %d vs %d' % (nm, s['snq'], m))
            bad += 1
        # 快通道只在分段臂打开的用例上被要求执行（judgeM = 判题 c6 的每核负载量级）
        if nm.endswith('judgeM'):
            if s['fs'] <= 0:
                print('   !! v1630 快通道 0 次未执行  %-22s' % nm)
                bad += 1
            else:
                print('   judgeM: 快通道 %d 段 / 每核 ok=%d/%d / Σnq=%d=m / get %d -> %d (Δ%+d)'
                      % (s['fs'], s['okcore'], s['ncore'], s['snq'],
                         row['v940-c2vec'][2]['get'], s['get'],
                         s['get'] - row['v940-c2vec'][2]['get']))

    print('')
    print('== ② v1650（NB 2048→3008）：c3 形状的块访问数（fp16 / D=2 / k=64 / n=16384）==')
    for (nm, n, m, d, k, r, dt, half, bns) in C3:
        seed = (zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(nm, n, m, d, k, r, dtype=dt, seed=seed, half=half)
        for bn in bns:
            row = {}
            for pkg in PKGS:
                rA, eA = ab.run(ex[(pkg, 'A')], c, os.path.join(OUTD, '%s.%s.b%d.A.txt' % (pkg, nm, bn)), bn)
                rB, eB = ab.run(ex[(pkg, 'B')], c, os.path.join(OUTD, '%s.%s.b%d.B.txt' % (pkg, nm, bn)), bn)
                row[pkg] = (rA, rB, parse(eB))
                bad += 0 if (rA is not None and rA == rB) else 1
            print('   %-30s bn=%-2d 核数=%d Σnq=%d' % (nm, bn, row['v1660-union'][2]['ncore'],
                                                       row['v1660-union'][2]['snq']))
            for pkg in PKGS:
                s = row[pkg][2]
                nq = s['snq'] if s['snq'] else 1
                print('      %-14s 块访问=%-6d 块/查询=%.2f' % (pkg, s['blk'], float(s['blk']) / nq))

    print('')
    print('== ③ v1620（查询平面寄存器化）：µs 四格形状的 UB 标量读/写次数（v1650 做基线 ⇒ 隔离本机制）==')
    print('   %-26s %4s %3s %4s | %s' % ('case', 'm', 'bn', 'nq',
                                        ' '.join('%-24s' % p for p in ('v1650 get/set', 'union get/set', 'Δ'))))
    for (nm, n, m, d, k, r, dt, half) in Q:
        seed = (zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(nm, n, m, d, k, r, dtype=dt, seed=seed, half=half)
        for bn in (1, 40):
            row = {}
            for pkg in ('v1650-c3nb2k', 'v1660-union'):
                rA, eA = ab.run(ex[(pkg, 'A')], c, os.path.join(OUTD, '%s.%s.b%d.A.txt' % (pkg, nm, bn)), bn)
                rB, eB = ab.run(ex[(pkg, 'B')], c, os.path.join(OUTD, '%s.%s.b%d.B.txt' % (pkg, nm, bn)), bn)
                row[pkg] = (rA, rB, parse(eB))
                bad += 0 if (rA is not None and rA == rB) else 1
            a = row['v1650-c3nb2k'][2]
            b = row['v1660-union'][2]
            dg, ds = b.get('get', -1) - a.get('get', -1), b.get('set', -1) - a.get('set', -1)
            nq = -(-m // bn)
            print('   %-26s %4d %3d %4d | %5d/%-5d  %5d/%-5d  %+6d/%+d  %s'
                  % (nm, m, bn, nq, a.get('get', -1), a.get('set', -1), b.get('get', -1),
                     b.get('set', -1), dg, ds,
                     ('闸开(nq<=8) ' + ('省了' if dg < 0 else '**没省**')) if nq <= 8 else '闸关(应逐值相同)'))
            if nq <= 8:
                bad += 0 if dg < 0 else 1
            else:
                bad += 0 if (dg == 0 and ds == 0) else 1

    print('')
    print('RESULT: %s   (%d 处异常)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
