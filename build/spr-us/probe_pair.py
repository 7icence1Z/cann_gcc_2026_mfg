# -*- coding: utf-8 -*-
"""v1100-d2pair 的**专用探针**：证明交错域成对和那条分支真的执行了，且逐字节等价。

为什么必须单独做（AGENTS §9 第 20 条，门禁盲点）：
  `build/_suite_vec.py` 的 29 个用例**全部 bn=1**，且 `m` 都 ≥ 33 ⇒ 每核 nq = m ≥ 33。
  而 v1100 的门是 `nq == 1`（这是 c2/c8 的判题形态：m=20、blockDim=20 ⇒ 每核 1 条查询）。
  ⇒ **29/29 PASS 只证明"新分支没被走到时旧路没坏"**，对机制本身零信息。
  本探针补两件事：
   ① `m=1`（bn=1 ⇒ 每核 nq=1）与 `m=20 + bn=40` 两种方式把门打开；
   ② 与**父包 v940** 同用例对拍 STAT 计数器（shim 的 vec/get/set/dc）：
      `vec` 正向增量 = 「每查询多出 9 次倍长 Muls + Sub + Mul + PairReduceSum」，
      同时 `dc`（DataCopy 次数）不变 ⇒ 证明动的是计算形态、不是少搬了数据。

判据（每条都过才算 PASS）：
  ① A(bn=1) == B(bn=1)               标量链 vs 向量臂逐字节相同（语义）
  ② A(bn=1) == B(bn=<bn>)            bn=40 时按判题拓扑分片，结果仍逐字节相同
  ③ 新分支执行证据：v1100 与 v940 的 STAT.vec 不同（对照组必须相同）

用法： python -B build\\spr-us\\probe_pair.py [包名=v1100-d2pair] [--parent=v940-c2vec]
"""
import io
import os
import subprocess
import sys
import zlib
import importlib.util

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1100-d2pair'
PARENT = next((a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--parent=')), 'v940-c2vec')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_probe')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(pkg, vec, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/spr-us/probe_pair.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s_%s.exe' % (pkg, tag))
    return exe


# name                    n      m   d  k    r    dtype  ign  bn   备注
CASES = [
    # ---- 把门打开：m=1 ⇒ bn=1 时每核 nq=1（c2/c8 的"每核 1 条"形态）----
    ('m1-d2-f32-sparse',   4097,   1, 2,  8,  6.0, 'f32', False,  1, 'NB=512 ⇒ 8 个整块走新路 + 1 lane 尾块回退'),
    ('m1-d2-f32-r0',       4097,   1, 2,  8,  0.0, 'f32', False,  1, 'r=0：整段空槽（向量臂直接短路，Δvec 应 0）'),
    ('m1-d2-f32-dense',    4097,   1, 2,  8,  2.0, 'f32', False,  1, 'half=400 下 r=2 其实仍稀疏（每查询 ~0.08 命中）'),
    ('m1-d2-f32-n300',      300,   1, 2,  8,  6.0, 'f32', False,  1, 'nvu=300 ⇒ al=320 / LE2=640 非 64 倍'),
    ('m1-d2-f32-n256',      256,   1, 2,  8,  6.0, 'f32', False,  1, 'nvu=256 ⇒ 门界（刚好过）'),
    ('m1-d2-f32-n2049',    2049,   1, 2,  8,  6.0, 'f32', False,  1, '2 块（尾块 nvu<256 ⇒ 回退原路）'),
    ('m1-d2-f32-k64',      4097,   1, 2, 64,  6.0, 'f32', False,  1, 'k>=64 ⇒ NB=2048，nvu=2048'),
    ('m1-d2-f16-sparse',   4097,   1, 2,  8,  6.0, 'f16', False,  1, 'c8 的 fp16 形态（Cast 后同域算）'),
    ('m1-d2-f16-n300',      300,   1, 2,  8,  6.0, 'f16', False,  1, 'fp16 + 非 64 倍 nvu'),
    ('m1-d2-f32-ign',      1025,   1, 2, 16,  6.0, 'f32', True,   1, '自剔除臂（取出时跳过 g==qi）'),
    ('m1-d3-f32-sparse',   4097,   1, 3,  8,  6.0, 'f32', False,  1, '**对照**：D=3 必须走原路'),
    ('m1-d2-f32-n250',      250,   1, 2,  8,  6.0, 'f32', False,  1, '**对照**：n<256 不进向量臂'),
    # ---- 判题拓扑：m=20 + bn=40 ⇒ 每核恰好 1 条（c2/c8）----
    ('m20-d2-f32-bn40',    4097,  20, 2, 32,  6.0, 'f32', False, 40, 'c2 拓扑'),
    ('m20-d2-f16-bn40',    4097,  20, 2, 32,  6.0, 'f16', False, 40, 'c8 拓扑'),
    ('m20-d2-f32-bn40-r0', 4097,  20, 2, 32,  0.0, 'f32', False, 40, 'c2 拓扑 + r=0（空槽）'),
    # ---- 对照：m=33 + bn=1 ⇒ 每核 33 条 ⇒ 门关 ----
    ('m33-d2-f32-bn1',     4097,  33, 2,  8,  6.0, 'f32', False,  1, '**对照**：nq=33 ⇒ 回原路'),
    # 对照组（门应关闭 / 向量臂本就不进）：名字在此表里的用例要求 Δvec == 0
]
CONTRAST = ('m1-d3-f32-sparse', 'm1-d2-f32-n250', 'm33-d2-f32-bn1',
            'm1-d2-f32-r0', 'm20-d2-f32-bn40-r0')


def main():
    print('== v1100 交错域探针：%s  vs 父包 %s  (%d 组) ==\n' % (PKG, PARENT, len(CASES)))
    exA = compose(PKG, False, 'A')
    exB = compose(PKG, True, 'B')
    exP = compose(PARENT, True, 'PB')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, bn, note) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed)
        tag = name
        rA, eA = ab.run(exA, c, os.path.join(OUTD, '%s.A.bin' % tag), 1)          # 标量参考
        rB, eB = ab.run(exB, c, os.path.join(OUTD, '%s.B.bin' % tag), 1)          # 向量臂 bn=1
        rP, eP = ab.run(exP, c, os.path.join(OUTD, '%s.P.bin' % tag), bn)         # 父包同参数
        if rA is None or rB is None or rP is None:
            print('  %-22s 运行失败 A=%s B=%s P=%s' % (name,
                  (eA or '')[:60], (eB or '')[:60], (eP or '')[:60]))
            bad += 1
            continue
        v1 = ab.cmp_bytes(rA, rB)
        if bn == 1:
            v2 = '-(同 bn=1)'
            okv2 = True
        else:
            rB2, _ = ab.run(exB, c, os.path.join(OUTD, '%s.B%d.bin' % (tag, bn)), bn)
            v2 = ab.cmp_bytes(rA, rB2)
            okv2 = (v2 == 'OK')
        # Δvec：同 bn 参数下 v1100B 与 父包B 的向量指令计数（父包没有新分支）
        rBx, eBx = ab.run(exB, c, os.path.join(OUTD, '%s.B%dv2.bin' % (tag, bn)), bn)
        rPx, ePx = ab.run(exP, c, os.path.join(OUTD, '%s.P%dv2.bin' % (tag, bn)), bn)
        vB = ab.parse_stat(eBx).get('vec', -1)
        vP = ab.parse_stat(ePx).get('vec', -1)
        dvec = (vB - vP) if (vB >= 0 and vP >= 0) else None
        contra = name in CONTRAST
        if contra:
            okv3 = (dvec == 0)
        else:
            okv3 = (dvec is not None and dvec != 0)
        ok = (v1 == 'OK') and okv2 and okv3
        if not ok:
            bad += 1
        print('  %-22s %-6s bn=1:%-4s bn=%-2d:%-4s vec %d/%d Δ=%s %s' % (
            name, 'PASS' if ok else '**FAIL**', v1, bn, v2, vB, vP,
            ('%+d' % dvec) if dvec is not None else '?', note))
    print('')
    print('读法：Δvec>0 ⇒ 新分支执行（倍长 Muls + Sub + Mul + PairReduceSum）；')
    print('      对照组 %s 的 Δvec 必须 == 0（门关）。' % ('/'.join(CONTRAST)))
    print('RESULT: %s   (%d 组不合格 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
