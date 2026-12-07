# -*- coding: utf-8 -*-
"""v1400-qyplane 的执行覆盖证据（§5 的四张表）—— 不是规格门禁，是"机制到底跑没跑"。

为什么必须有：AGENTS §9 第 20 条（`v1231-idrow` 七门全绿但 37 条用例里只真跑 2 条、
`v1290-qtile8` 触发 0 次）。本包的新路是**无条件**在 chunk 头执行的，所以"跑没跑"必须用
计数证明，而不是靠门禁绿。

做法（沿用 `build/cb01/rowvec/_attempt/extra_dense.py` 的探针法）：
  A 列 = 不定义 RADIUS_HAVE_VEC（逐查询标量链，出厂 oracle）
  B 列 = 定义 RADIUS_HAVE_VEC（向量臂，= 本包）
  P 列 = B 列 + 两处 fprintf 探针（只在本地 TU 里注入，内核源文件不动）
     ① chunk 头 `[QY] c=<a.q0> qb=<qbase> nq=<nq> dd=<DD> f16=<0|1>`
     ② RadiusGridScan 的 return true 前 `[QY] ok c=<a.q0>`
判据：A==B 逐字节相同 且 每格 [QY] 行数 > 0 且 每核 Sum(nq) 等于该核应得的查询数
      且 Sum_核 Sum(nq) == m 且 dd 与格的 D 一致。

形状（判题机拓扑 blockDim=20；m/n/k 按 §5 的格表）：
  c1 = m75 n448 k32 D3 f32 单批 | c2 = m20 n448 k32 D2 f32 bx=2 | c7 = m75 n448 k32 D3 f16 单批
  c8 = m20 n448 k32 D2 f16 by=2
  另加 c2/c8 的单批变体做对照（同一机制在另一条进臂路上也真跑）。
密度：r 属于 {0, 0.1, 0.126, 2.0} x ign 属于 {0, 1}，再加每格一条稠密档（half=4, r=2.0）。

用法： python -B build/cb01/qyplane/_cov.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
OUTD = os.path.join(ROOT, 'build', 'cb01', 'qyplane', '_cov')
os.makedirs(OUTD, exist_ok=True)
PKG = 'v1400-qyplane'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

SHIM = io.open(ab.SHIM, encoding='utf-8').read()
DRV0 = '\n'.join(l for l in io.open(ab.DRV, encoding='utf-8').read().split('\n')
                 if 'shim_fp16.h' not in l)

A_CHUNK = '            // [v1400] QYPLANE_PROBE_ANCHOR'
P_CHUNK = ('            { std::fprintf(stderr, "[QY] c=%lld qb=%lld nq=%lld dd=%d f16=%d\\n",'
           ' (long long)a.q0, (long long)qbase, (long long)nq, (int)DD, (int)(FP16 ? 1 : 0)); }')

A_OK = """            WaitFlag<HardEvent::MTE3_S>(0);
        }
    }
    return true;
"""
P_OK = """            WaitFlag<HardEvent::MTE3_S>(0);
        }
    }
    { std::fprintf(stderr, "[QY] ok c=%lld\\n", (long long)a.q0); }
    return true;
"""


def build(vec, tag, probe):
    core = ab.SIM.extract_core(KERNEL)
    if probe:
        assert core.count(A_CHUNK) == 1, 'chunk probe anchor count %d' % core.count(A_CHUNK)
        assert core.count(A_OK) == 1, 'ok probe anchor count %d' % core.count(A_OK)
        core = core.replace(A_CHUNK, P_CHUNK + '\n' + A_CHUNK)
        core = core.replace(A_OK, P_OK)
    parts = ['// build/cb01/qyplane/_cov.py  %s %s' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, SHIM, 'using namespace AscendC;']
    if vec:
        parts.append('#define RADIUS_HAVE_VEC 1')
    parts += [core, DRV0]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed: ' + tag)
    return exe


# (name, m, n, k, D, dtype, bx, by, bn)
CELLS = [
    ('c1', 75, 448, 32, 3, 'f32', 1, 1, 20),
    ('c2', 20, 448, 32, 2, 'f32', 2, 1, 20),
    ('c7', 75, 448, 32, 3, 'f16', 1, 1, 20),
    ('c8', 20, 448, 32, 2, 'f16', 1, 2, 20),
    ('c2s', 20, 448, 32, 2, 'f32', 1, 1, 20),
    ('c8s', 20, 448, 32, 2, 'f16', 1, 1, 20),
]

exA = build(False, 'A', False)
exB = build(True, 'B', False)
exP = build(True, 'P', True)
print('  compile OK: A(scalar chain) / B(vector arm) / P(probe)')

rows = []
bad = 0
print('')
print('== per case: A==B bytes / new-path chunks / DataCopyPad calls / ok per core / Sum(nq)==m ==')
print('  %-9s %-5s %-4s %-5s %-5s %-5s %-4s %s' %
      ('cell', 'r', 'ign', 'A==B', 'chunk', 'DMA', 'ok', 'nq-seq'))

for (cname, m, n, k, D, dt, bx, by, bn) in CELLS:
    for dens in (('r0', 0.0, 400), ('r0.1', 0.1, 400), ('r0.126', 0.126, 400),
                 ('r2.0', 2.0, 400), ('dense', 2.0, 4)):
        for ign in (False, True):
            r = dens[1]
            half = dens[2]
            tag = '%s-%s-ign%d' % (cname, dens[0], 1 if ign else 0)
            seed = (zlib.crc32(tag.encode('utf-8')) & 0xFFFF) + 11
            _nm, case = ab.case_of(tag, n, m, D, k, r, ign=ign, dtype=dt, seed=seed,
                                   half=half, bx=bx, by=by)
            oA = os.path.join(OUTD, 'o.%s.A.txt' % tag)
            oB = os.path.join(OUTD, 'o.%s.B.txt' % tag)
            rA, _eA = ab.run(exA, case, oA, bn, 0, 0, 0)
            rB, _eB = ab.run(exB, case, oB, bn, 0, 0, 0)
            _rP, eP = ab.run(exP, case, os.path.join(OUTD, 'o.%s.P.txt' % tag), bn, 0, 0, 0)
            res = ab.cmp_bytes(rA, rB)
            eP = eP or ''
            chunk_n = eP.count('[QY] c=')
            ok_n = eP.count('[QY] ok')
            dma = 0
            per_core = {}
            dd_seen = set()
            for ln in eP.split('\n'):
                if not ln.startswith('[QY] c='):
                    continue
                kv = {}
                for it in ln[len('[QY] '):].split():
                    if '=' in it:
                        kk, vv = it.split('=')
                        kv[kk] = int(vv)
                dma += kv['dd']
                dd_seen.add(kv['dd'])
                per_core[kv['c']] = per_core.get(kv['c'], 0) + kv['nq']
            # 探针里的 c 是 `a.q0`（= 该核的查询起点 m*bid/bn），不是核号
            want = {}
            for bid in range(bn):
                q0 = m * bid // bn
                q1 = m * (bid + 1) // bn
                if q0 < q1:
                    want[q0] = q1 - q0
            sum_nq = sum(per_core.values())
            seq = ','.join(str(per_core[c]) for c in sorted(per_core)) if per_core else '-'
            good = ((res == 'OK') and (chunk_n > 0) and (dd_seen == {D})
                    and (dma == chunk_n * D) and (sum_nq == m) and (per_core == want)
                    and (ok_n >= len(want)) and (len(per_core) == len(want)))
            if not good:
                bad += 1
            print('  %-9s %-5s %-4d %-5s %-5d %-5d %-4d %s%s' % (
                cname, dens[0], 1 if ign else 0, res, chunk_n, dma, ok_n, seq,
                '' if good else '   <<< FAIL'))
            rows.append((cname, dens[0], ign, m, n, k, D, dt, bx, by, bn,
                         chunk_n, dma, ok_n, per_core, sum_nq, res))

print('')
print('== one line per cell (r=0.126, ign=0): chunk / DMA / ok / Sum(nq) / full nq-seq ==')
for (cname, dname, ign, m, n, k, D, dt, bx, by, bn, cn, dma, okn, pc, sn, res) in rows:
    if dname == 'r0.126' and not ign:
        print('  %-4s m=%-3d n=%-4d k=%-3d D=%d %-3s bx=%d by=%d bn=%d : chunk=%d DMA=%d '
              'ok=%d Sum(nq)=%d seq=[%s]' % (
                  cname, m, n, k, D, dt, bx, by, bn, cn, dma, okn, sn,
                  ','.join(str(pc[c]) for c in sorted(pc))))

print('')
print('RESULT: %s   (%d bad / %d cases)' %
      ('PASS' if bad == 0 else 'FAIL', bad, len(rows)))

# ===== 第二段：nq 边界档（nq = 每 chunk 的查询数；§9 的 32 B 安全性靠这一段的实数）=====
SWEEP = [
    ('nq1-min', 1, 448, 32, 3, 'f16', 1),      # nq = 1（最小）
    ('nq1-d2', 1, 448, 32, 2, 'f32', 1),
    ('nq5-6', 101, 448, 32, 3, 'f32', 20),     # 每核 5~6
    ('nq7-8', 141, 448, 32, 3, 'f16', 20),     # 每核 7~8
    ('nq9', 9, 448, 32, 2, 'f32', 1),          # 9 = 8+1（ceil8 跳一档）
    ('nq512-8', 520, 448, 32, 3, 'f32', 1),    # 512 + 8（QM 满载，最坏 32 B 落盘）
    ('nq512-1', 1025, 448, 32, 2, 'f16', 1),   # 512 + 512 + 1
    ('nq3-4', 7, 448, 32, 3, 'f16', 2),
]
print('')
print('== nq sweep (bn / chunk / nq per chunk) ==')
bad2 = 0
for (sname, m, n, k, D, dt, bn) in SWEEP:
    for r in (0.126, 2.0):
        tag = '%s-r%s' % (sname, r)
        seed = (zlib.crc32(tag.encode('utf-8')) & 0xFFFF) + 11
        _nm, case = ab.case_of(tag, n, m, D, k, r, dtype=dt, seed=seed, half=400)
        rA, _eA = ab.run(exA, case, os.path.join(OUTD, 'o.%s.A.txt' % tag), bn, 0, 0, 0)
        rB, _eB = ab.run(exB, case, os.path.join(OUTD, 'o.%s.B.txt' % tag), bn, 0, 0, 0)
        _rP, eP = ab.run(exP, case, os.path.join(OUTD, 'o.%s.P.txt' % tag), bn, 0, 0, 0)
        res = ab.cmp_bytes(rA, rB)
        eP = eP or ''
        nqs = []
        dma = 0
        tot = 0
        for ln in eP.split('\n'):
            if ln.startswith('[QY] c='):
                kv = {}
                for it in ln[len('[QY] '):].split():
                    if '=' in it:
                        kk, vv = it.split('=')
                        kv[kk] = int(vv)
                nqs.append(kv['nq'])
                dma += kv['dd']
                tot += kv['nq']
        okn = eP.count('[QY] ok')
        good = ((res == 'OK') and nqs and (dma == len(nqs) * D) and (tot == m)
                and (okn >= bn if m >= bn else okn >= m))
        if not good:
            bad2 += 1
        print('  %-9s m=%-5d bn=%-3d D=%d %-3s : %-5s chunk=%-3d DMA=%-4d ok=%-3d '
              'Sum(nq)=%-5d nq=[%s]%s' % (
                  sname, m, bn, D, dt, res, len(nqs), dma, okn, tot,
                  ','.join(str(x) for x in nqs[:6]) +
                  ('...' if len(nqs) > 6 else ''),
                  '' if good else '   <<< FAIL'))

print('')
print('RESULT2: %s   (%d bad / %d cases)' %
      ('PASS' if bad2 == 0 else 'FAIL', bad2, len(SWEEP) * 2))
sys.exit(0 if (bad == 0 and bad2 == 0) else 1)
