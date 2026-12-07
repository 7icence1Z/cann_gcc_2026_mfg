# -*- coding: utf-8 -*-
"""v2004-c3-tile4 · bn=40 判题拓扑探针（**本包新建，不是常设门禁**）

为什么必须另建这一支：`build/_suite_vec.py` 全跑 `bn=1`，而本包新臂的闸门里有
`1 <= nq <= 32`（nq = 每核查询数）。suite 的 29 个用例 m 全部 >= 33
⇒ `bn=1` 时 nq = m >= 33 ⇒ **新臂一次都不会进**，`A==B` 全绿对新臂等于零证据
（AGENTS §9 第 ⑳ 条）。判题拓扑是 `blockDim = min(AIV, m)`、c3 的 m ≈ 1210~1280、
每核 nq ≈ 30~32 ⇒ 本脚本按 `bn=40` 重跑，并**逐核**报告新臂是否真的进了。

判据（全部必须满足）：
  1. `A == B` 逐字节相同（A 列 = 本包标量链，B 列 = 本包 `RADIUS_HAVE_VEC`）。
  2. 每核 `launch == 1`（`ok = 进臂核数 / 有查询的核数`）—— 概率性分支要求**全部**核都进。
  3. `Σnq == m`（驱动按 host 同一公式 `q0 = m*bid/bn` 切分）。
  4. `batches > 0` 且 `hits > 0`（新内层真的执行了，不是靠空转拿到的绿灯）。
  5. 反例门（nq=33 / k=60 / n=4000 / D=3）必须 `launch == 0`：闸门 fail-closed、一个字节不写。

用法：`python -X utf8 -B build/v2004_c3tile4/test_c3_tile4.py`
"""
import io
import os
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab  # noqa: E402

PKG = 'v2004-c3-tile4'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HERE = os.path.join(ROOT, 'build', 'v2004_c3tile4')
DRV = os.path.join(HERE, 'drv_t4.cpp')
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(vec, probe, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v2004_c3tile4/test_c3_tile4.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不定义 RADIUS_HAVE_VEC）',
        '#define V2004_C3T4_PROBE 1' if probe else '',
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


def mk(name, n, m, d, k, r, dtype='f16', seed=7, bn=40):
    """坐标用 [0,1)^d 均匀浮点（不用 cloud 的 0.5 格点：格点会把 r=0.01/0.126 压成同一命中集）。
    c3 的口径：单批、n=16384、D=2、fp16、k=64、r=0.068 ⇒ 单点命中率 pi*r^2 ≈ 1.45%
    ⇒ 每查询约 4380 点饱和（≈2.14 个 2048 点块），与判题 c3 实测一致。"""
    rng = np.random.default_rng(seed)
    gx = rng.random((n, d), dtype=np.float32)
    gy = rng.random((m, d), dtype=np.float32)
    if dtype == 'f16':
        # dump_case 拒绝"不能精确表示成 fp16"的坐标 ⇒ 先把点值量化到 fp16 格点再转回 fp32。
        gx = gx.astype(np.float16).astype(np.float32)
        gy = gy.astype(np.float16).astype(np.float32)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype=dtype)
    return (name, c, bn)


# (名字, n, m, d, k, r, dtype, bn, 期望是否进臂)
CASES = [
    ('c3like-f16',     16384, 1210, 2, 64, 0.068, 'f16', 40, True),
    ('c3like-f32',     16384, 1210, 2, 64, 0.068, 'f32', 40, True),
    ('c3like-sparse',  16384, 1210, 2, 64, 0.01,  'f16', 40, True),
    ('nq1',            16384,   40, 2, 64, 0.068, 'f16', 40, True),
    ('nq3',            16384,  120, 2, 64, 0.068, 'f16', 40, True),
    ('nq5',            16384,  200, 2, 64, 0.068, 'f16', 40, True),
    ('nq31',           16384, 1240, 2, 64, 0.068, 'f16', 40, True),
    ('nq32-wslot2k',   16384, 1280, 2, 64, 0.068, 'f16', 40, True),
    ('tail-n16390',    16390, 1210, 2, 64, 0.068, 'f16', 40, True),
    ('tail-n4096',      4096, 1210, 2, 64, 0.068, 'f16', 40, True),
    # ---- 反例：闸门必须 fail-closed（launch == 0，A==B 仍须成立）----
    ('decl-nq33',      16384, 1320, 2, 64, 0.068, 'f16', 40, False),
    ('decl-k60',       16384, 1210, 2, 60, 0.068, 'f16', 40, False),
    ('decl-n4000',      4000, 1210, 2, 64, 0.068, 'f16', 40, False),
    ('decl-d3',        16384, 1210, 3, 64, 0.068, 'f16', 40, False),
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
        if ln.startswith('T4 '):
            d = {}
            for it in ln[3:].split():
                k, v = it.split('=')
                d[k] = int(v)
            blocks.append(d)
        elif ln.startswith('T4TOTAL '):
            for it in ln[8:].split():
                k, v = it.split('=')
                tot[k] = int(v)
        elif ln.startswith('T4NQ '):
            for it in ln[5:].split():
                k, v = it.split('=')
                tot[k] = int(v)
    return tot, blocks


def main():
    exe_a = compose(False, False, PKG + '_A')
    exe_b = compose(True, True, PKG + '_B')
    print('=' * 118)
    print('[v2004-c3-tile4] bn=40 判题拓扑探针：T=4 query-tile 内层 A/B 逐字节对拍 + 逐核进臂计数')
    print('=' * 118)
    hdr = ('%-16s %6s %5s %7s %8s %10s %9s %6s %5s' %
           ('case', 'm', 'nq', 'ok/blk', 'launch', 'batches', 'hits', 'Snq==m', 'A==B'))
    print(hdr)
    fails = []
    for (name, n, m, d, k, r, dtype, bn, want) in CASES:
        _, case, b = mk(name, n, m, d, k, r, dtype, bn)
        oa = os.path.join(OUTD, '_o_%s_a.txt' % name)
        ob = os.path.join(OUTD, '_o_%s_b.txt' % name)
        ra, ea = run(exe_a, case, oa, b)
        rb, eb = run(exe_b, case, ob, b)
        tot, blocks = parse(eb)
        if ra is None or rb is None:
            print('%-16s  CRASH A=%s B=%s' % (name, ea[-160:], eb[-160:]))
            fails.append(name + ' CRASH')
            continue
        # 逐核：期望进臂的用例要求每个有查询的核都 launch==1
        nblk = len(blocks)
        okblk = sum(1 for x in blocks if x.get('launch', 0) == 1) if want else \
            sum(1 for x in blocks if x.get('launch', 0) == 0)
        launch = tot.get('launch', 0)
        batches = tot.get('batches', 0)
        hits = tot.get('hits', 0)
        nqsum = tot.get('nqsum', -1)
        nq_lo = min((x['nq'] for x in blocks), default=0)
        nq_hi = max((x['nq'] for x in blocks), default=0)
        ab_ok = ab.cmp_bytes(ra, rb)
        cond_ab = (ab_ok == 'OK')
        cond_nq = (nqsum == m)
        cond_blk = (okblk == nblk)
        if want:
            cond_more = (launch == nblk and batches > 0 and hits > 0)
        else:
            cond_more = (launch == 0)
        flag = 'OK' if (cond_ab and cond_nq and cond_blk and cond_more) else 'FAIL'
        print('%-16s %6d %4d-%-2d %5d/%-3d %7d %8d %9d %6s %5s  %s' %
              (name, m, nq_lo, nq_hi, okblk, nblk, launch, batches, hits,
               'yes' if cond_nq else 'NO', ab_ok, flag))
        if flag != 'OK':
            fails.append('%s: ab=%s nqsum=%s/%s blk=%d/%d launch=%d batches=%d hits=%d' %
                         (name, ab_ok, nqsum, m, okblk, nblk, launch, batches, hits))
        if name == 'c3like-f16':
            print('    c3like 逐核样本：' + '; '.join(
                'b%d:q=%d,launch=%d,bat=%d,hits=%d' %
                (x['block'], x['nq'], x['launch'], x['batches'], x['hits']) for x in blocks[:3]))
    print('-' * 118)
    if fails:
        for s in fails:
            print('  FAIL ' + s)
        print('RESULT: FAIL   (%d/%d 用例不过)' % (len(fails), len(CASES)))
        return 1
    print('RESULT: PASS   (%d/%d 用例：A==B、Σnq==m、逐核进臂、反例 fail-closed 全中)' %
          (len(CASES), len(CASES)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
