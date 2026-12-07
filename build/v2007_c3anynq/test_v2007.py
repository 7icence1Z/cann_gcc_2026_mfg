# -*- coding: utf-8 -*-
"""v2007-c3-anynq · bn=40 判题拓扑探针（**本包新建，不是常设门禁**）

为什么必须另建这一支：`build/_suite_vec.py` 全跑 `bn=1`，而本包的**核心变量**是
「外层按 `qchunk = min(32, 2048/kk)` 把查询分段」——分段只在 `nq > qchunk` 时才发生。
`bn=1` 时 `nq = m`，虽然也能触发分段（29 用例里已跑），但**判题拓扑是 `bn=40`**，
且本包要证的是"**任意** `nq` 都能进臂"，所以必须按 `bn=40` 逐核报进臂计数
（AGENTS §9 第 ⑳ 条：门禁全跑 `bn=1` ⇒ 新分支零覆盖）。

判据（全部必须满足）：
  1. `A == B` 逐字节相同（A 列 = 本包标量链，B 列 = 本包 `RADIUS_HAVE_VEC`）⇒ `mismatches = 0`。
  2. `ok/blk = 40/40`：**每一个**有查询的核都进了新臂（`launch == 1`），不是"平均进去了"。
  3. `Σnq == m`（驱动按 host 同一公式 `q0 = m*bid/bn` 切分）。
  4. `launch == nblk`、`batches > 0`、`hits > 0`、`chunks == Σ_核 ceil(nq/qchunk)`（分段真的发生了）。
  5. 反例（`k%8!=0` / `D=3` / `n<1024` / `ignSame` / `kk>512`）必须 `launch == 0`：fail-closed、一字节不写。

用法：`python -X utf8 -B build/v2007_c3anynq/test_v2007.py`
"""
import io
import os
import subprocess
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab  # noqa: E402

PKG = 'v2007-c3-anynq'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HERE = os.path.join(ROOT, 'build', 'v2007_c3anynq')
DRV = os.path.join(HERE, 'drv_v2007.cpp')
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

QCHUNK_CLAMP = 32


def qchunk_of(k):
    q = 2048 // k
    return q if q < QCHUNK_CLAMP else QCHUNK_CLAMP


def compose(vec, probe, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v2007_c3anynq/test_v2007.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不定义 RADIUS_HAVE_VEC）',
        '#define V2007_C3AN_PROBE 1' if probe else '',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


def mk(name, n, m, d, k, r, dtype='f16', seed=7, bn=40, ign=False):
    """坐标用 [0,1)^d 均匀浮点（不用 cloud 的 0.5 格点：格点会把 r=0.01/0.126 压成同一命中集）。
    c3 口径：单批、`n=16384`、`D=2`、fp16、`k<=32`、`r=0.068`（单点命中率 pi*r^2 ≈ 1.45%）。"""
    rng = np.random.default_rng(seed)
    gx = rng.random((n, d), dtype=np.float32)
    gy = rng.random((m, d), dtype=np.float32)
    if dtype == 'f16':
        gx = gx.astype(np.float16).astype(np.float32)
        gy = gy.astype(np.float16).astype(np.float32)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype=dtype)
    return (name, c, bn)


# (名字, n, m, d, k, r, dtype, bn, 期望进臂)
CASES = [
    # ---- ① c3 判题机真实画像假设（FACTS §66：k ∈ {8,16,24,32}，m ∈ [512,1023]）----
    ('c3-k8-nq25-f16',     16384, 1000, 2,    8, 0.068, 'f16', 40, True),
    ('c3-k32-nq25-f16',    16384, 1000, 2,   32, 0.068, 'f16', 40, True),
    ('c3-k32-nq25-f32',    16384, 1000, 2,   32, 0.068, 'f32', 40, True),
    # ---- ② 任意 nq（旧闸 `nq<=32` / `nslot<=2048` 的边界与两侧）----
    ('nq30-k64-n16k-f16',  16384, 1200, 2,   64, 0.068, 'f16', 40, True),   # 30*64=1920 ⇒ 1 段（旧路对照）
    ('nq33-k64-n16k-f16',  16384, 1320, 2,   64, 0.068, 'f16', 40, True),
    ('nq33-k64-n16k-f32',  16384, 1320, 2,   64, 0.068, 'f32', 40, True),
    ('nq50-k64-n16k-f16',  16384, 2000, 2,   64, 0.068, 'f16', 40, True),
    ('nq80-k64-n2k-f16',    2048, 3200, 2,   64, 0.068, 'f16', 40, True),
    ('nq128-k64-n16k-f16', 16384, 5120, 2,   64, 0.068, 'f16', 40, True),
    # ---- ③ kk=128（qchunk=16）与 kk=256（qchunk=8）----
    ('nq33-k128-n16k-f16', 16384, 1320, 2,  128, 0.068, 'f16', 40, True),
    ('nq50-k128-n2k-f16',   2048, 2000, 2,  128, 0.068, 'f16', 40, True),
    ('nq33-k256-n2k-f16',   2048, 1320, 2,  256, 0.068, 'f16', 40, True),
    # ---- ④ 更宽的 n（`n` 闸放到 1024..65536）----
    ('nq33-k64-n32k-f16',  32768, 1320, 2,   64, 0.068, 'f16', 40, True),
    # ---- ⑤ 尾部块（`n % NB != 0`）与"K 永不填满"（稀疏 r），分段与毒尾的组合 ----
    ('tail-k32-nq33',      16390, 1320, 2,   32, 0.068, 'f16', 40, True),
    ('sparse-k32-nq80',    16384, 3200, 2,   32, 0.010, 'f16', 40, True),
    # ---- ⑥ 反例：闸门必须 fail-closed（launch == 0，A==B 仍须成立）----
    ('decl-k60',            4096, 1320, 2,   60, 0.068, 'f16', 40, False),
    ('decl-d3',             4096, 1320, 3,   64, 0.068, 'f16', 40, False),
    ('decl-n512',            512, 1320, 2,   64, 0.068, 'f16', 40, False),
    ('decl-ignsame',        4096, 1320, 2,   64, 0.068, 'f16', 40, False),
    ('decl-kk1024',         4096, 1320, 2, 1024, 0.068, 'f16', 40, False),
]


def run(exe, case, out, bn):
    ab.REF.dump_case(case, CASE)
    p = subprocess.run([exe, CASE, out, '1', str(bn), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '').strip()
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, err


def parse(err):
    tot = {}
    blocks = []
    for ln in err.split('\n'):
        if ln.startswith('T7 '):
            d = {}
            for it in ln[3:].split():
                k, v = it.split('=')
                d[k] = int(v)
            blocks.append(d)
        elif ln.startswith('T7TOTAL '):
            for it in ln[8:].split():
                k, v = it.split('=')
                tot[k] = int(v)
        elif ln.startswith('T7NQ '):
            for it in ln[5:].split():
                k, v = it.split('=')
                tot[k] = int(v)
    return tot, blocks


def main():
    t0 = time.time()
    exe_a = compose(False, False, PKG + '_A')
    exe_b = compose(True, True, PKG + '_B')
    print('=' * 132)
    print('[v2007-c3-anynq] bn=40 判题拓扑探针：任意 nq 分段内层 A/B 逐字节对拍 + 逐核进臂/分段计数')
    print('=' * 132)
    print('%-20s %6s %8s %7s %7s %8s %8s %7s %6s %6s %5s' %
          ('case', 'm', 'nq', 'ok/blk', 'launch', 'batches', 'hits', 'chunks',
           'expCk', 'Snq==m', 'A==B'))
    fails = []
    ncase = 0
    nmis = 0
    for (name, n, m, d, k, r, dtype, bn, want) in CASES:
        _, case, b = mk(name, n, m, d, k, r, dtype, bn, ign=(name == 'decl-ignsame'))
        oa = os.path.join(OUTD, '_o_%s_a.txt' % name)
        ob = os.path.join(OUTD, '_o_%s_b.txt' % name)
        ra, ea = run(exe_a, case, oa, b)
        rb, eb = run(exe_b, case, ob, b)
        tot, blocks = parse(eb)
        ncase += 1
        if ra is None or rb is None:
            print('%-20s  CRASH A=%s B=%s' % (name, ea[-160:], eb[-160:]))
            fails.append(name + ' CRASH')
            continue
        nblk = len(blocks)
        okblk = sum(1 for x in blocks if x.get('launch', 0) == 1) if want else \
            sum(1 for x in blocks if x.get('launch', 0) == 0)
        launch = tot.get('launch', 0)
        batches = tot.get('batches', 0)
        hits = tot.get('hits', 0)
        chunks = tot.get('chunks', 0)
        nqsum = tot.get('nqsum', -1)
        nq_lo = min((x['nq'] for x in blocks), default=0)
        nq_hi = max((x['nq'] for x in blocks), default=0)
        ab_ok = ab.cmp_bytes(ra, rb)
        cond_ab = (ab_ok == 'OK')
        if not cond_ab:
            nmis += 1
        cond_nq = (nqsum == m)
        cond_blk = (okblk == nblk)
        # 期望段数 = Σ_核 ceil(nq / qchunk)
        qc = qchunk_of(k)
        exp_ck = sum((x['nq'] + qc - 1) // qc for x in blocks) if (want and qc > 0) else 0
        if want:
            cond_more = (launch == nblk and batches > 0 and hits > 0 and chunks == exp_ck)
        else:
            cond_more = (launch == 0 and chunks == 0)
        flag = 'OK' if (cond_ab and cond_nq and cond_blk and cond_more) else 'FAIL'
        print('%-20s %6d %4d-%-3d %5d/%-3d %7d %8d %8d %7d %6d %6s %5s  %s' %
              (name, m, nq_lo, nq_hi, okblk, nblk, launch, batches, hits, chunks,
               exp_ck, 'yes' if cond_nq else 'NO', ab_ok, flag))
        if flag != 'OK':
            fails.append('%s: ab=%s nqsum=%s/%s blk=%d/%d launch=%d batches=%d hits=%d chunks=%d/%d' %
                         (name, ab_ok, nqsum, m, okblk, nblk, launch, batches, hits, chunks, exp_ck))
        if name == 'nq33-k64-n16k-f16':
            print('    逐核样本：' + '; '.join(
                'b%d:q=%d,launch=%d,bat=%d,hits=%d,ck=%d' %
                (x['block'], x['nq'], x['launch'], x['batches'], x['hits'], x['chunks'])
                for x in blocks[:3]))
    print('-' * 132)
    if fails:
        for s in fails:
            print('  FAIL ' + s)
        print('RESULT: FAIL   (%d/%d 用例不过, mismatches=%d, %.1fs)' %
              (len(fails), ncase, nmis, time.time() - t0))
        return 1
    pos = sum(1 for c in CASES if c[8])
    print('RESULT: PASS   (%d/%d 用例：A==B、Σnq==m、逐核 40/40 进臂、分段数 = Σceil(nq/qchunk)、'
          '反例 fail-closed 全中；mismatches=%d；%.1fs)' % (ncase, ncase, nmis, time.time() - t0))
    return 0


if __name__ == '__main__':
    sys.exit(main())
