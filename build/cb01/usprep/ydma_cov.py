# -*- coding: utf-8 -*-
"""`v1505-sqydma` 的**执行级**插桩（新建脚本，只写 `build/cb01/usprep/`；`ops/` 一个字节不碰）。

## 为什么必须另建
AGENTS §9 ⑳：门禁全跑 `bn=1`，凡依赖"每核工作量 / 分区 / 核数"的分支，五门对它零覆盖。
本包的唯一变量是一条 `if (ydma)` 分支，而 `ydma` 的判据是 `nq*DD >= 8`，`nq` 完全由 `bn` 决定：
  - `bn=1` ⇒ 单核吃下全部 `m` ⇒ `nq` 巨大 ⇒ **恒为真**（连 c2/c8 都会误进）；
  - 判题机 c1/c7 是 `bn=20`（每核 4 条）、c3/c6 是 `bn=40`（每核 38 / 1301 条）。
⇒ `_suite_vec` / `_suite_cells` / `_suite_seg` 的 8/8、29/29、13/13 **只是"旧路自比旧路"**。
本脚本把 `bn` 设成判题机值，并把 `[Y]` 行打进 stderr，回答四个问题：

  1. **新分支真跑了几次**（`ydma=1` 的行数），每次 `nq` 多少；
  2. **门是否按设计分流**（c1/c7 `4×3`、`4×2` 进；c2/c8 `1×2` 退 —— 本脚本用 `nq=1` 的浅核用例验退）；
  3. **`Σ(qs1-qs0) == m`**（每核 `[E]` 行）；
  4. **输出与父包 `v940-c2vec` 逐 token 相同**（插桩只进临时 TU，不改变语义）。

## 口径
  - `new` = `ops/radius/v1505-sqydma`（注入 `[E]/[Y]` 两行 `std::fprintf`，仅本脚本的临时 TU）
  - `par` = `ops/radius/v940-c2vec`（不注入）
  - 两列同 case 同 seed，`cmp_bytes` 比 token。

用法: python -X utf8 -B build/cb01/usprep/ydma_cov.py [--full]
退出码 0 = 全部对拍一致且 `Σnq == m`。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_ydma_cov')
os.makedirs(OUTD, exist_ok=True)

FULL = '--full' in sys.argv
PKG_NEW = 'v1505-sqydma'
PKG_PAR = 'v940-c2vec'
K_NEW = os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                    n      m      d  k    r    dtype  bn   备注
CASES = [
    # c6 判题形状：`m=52 028`、`k=16`、`D=2`、fp32、单批、`n ∈ [4097,8192)`、`NB=512`、`QM=512`
    #   ⇒ 每核 1301 条 ⇒ **3 个 tile**（512/512/277）⇒ 每核 3 次 DMA。本包最想打的一格。
    ('c6like-full',  6113, 52028, 2, 16, 6.0, 'f32', 40),
    # c3 判题形状：`m≈1500`、`n≈16384`、`k≥64`、`D=2`、**fp16**（`RadiusGridScan<,true>` 的实体化）
    ('c3like-f16',  16384,  1500, 2, 64, 6.0, 'f16', 40),
    # c1/c7：`m=75`、`D=3`、`K<64`，判题机 `blockDim=20` ⇒ 每核 ≈4 条 ⇒ `nq*DD = 12/8` 恰好进/不进门的边界
    ('c1like-d3',   65536,    75, 3, 32, 6.0, 'f32', 20),
    ('c7like-d3f16', 65536,   75, 3, 32, 6.0, 'f16', 20),
    # 退化：`m=8`、`bn=8` ⇒ 每核 1 条 ⇒ `nq*DD = 2 < YDMA_MIN` ⇒ **必须走 else 分支**（验门）
    ('gate-nq1',    65536,     8, 2, 32, 6.0, 'f32',  8),
    # ===== µs 四格的另外两格：判题拓扑 `m=20`、`blockDim=20` ⇒ 每核 **1 条** ⇒ `nq*DD = 2` =====
    #   c2 = bx>1（多批），c8 = by>1（query 侧多段）。门在 L1006 是 `nq*DD >= 8` ⇒ 这两格**设计上 0 触发**，
    #   本用例的存在意义就是**证明"0 触发"而不是"没测"**（AGENTS §9 ⑳ 的老坑）。
    ('c2like-bx2',  65536,    20, 2, 32, 6.0, 'f32', 20, 2, 1),
    ('c8like-by2',  65536,    20, 2, 32, 6.0, 'f32', 20, 1, 2),
]
if not FULL:
    # 快档：c6 换成同形状但 `m` 小 26 倍（判题时 `m` 只决定"每核几条"，不影响分支语义）
    CASES[0] = ('c6like-fast', 6113, 2000, 2, 16, 6.0, 'f32', 40)

PRINT_E = ('    { std::fprintf(stderr, "[E] qs0=%ld qs1=%ld\\n", (long)qs0, (long)qs1); }\n')
PRINT_Y = ('            { std::fprintf(stderr, "[Y] qs0=%ld qbase=%ld nq=%ld DD=%ld ydma=%d elem=%ld\\n",'
           ' (long)qs0, (long)qbase, (long)nq, (long)DD, (int)(ydma ? 1 : 0), (long)yElem); }\n')

ANCH_E = '    LocalTensor<float>    ydf(TPosition::VECCALC, oYDF, (uint32_t)(QM * DD));\n'
ANCH_Y = ('        const bool ydma = yOK && (yElem >= (int64_t)YDMA_MIN);\n')


def inject(core):
    assert core.count(ANCH_E) == 1, 'anchor E count %d' % core.count(ANCH_E)
    assert core.count(ANCH_Y) == 1, 'anchor Y count %d' % core.count(ANCH_Y)
    core = core.replace(ANCH_E, ANCH_E + PRINT_E)
    core = core.replace(ANCH_Y, ANCH_Y + PRINT_Y)
    return core


def compose(pkg, kern, inject_it, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kern)
    if inject_it:
        core = inject(core)
    parts = [
        '// 自动生成，勿手改（build/cb01/usprep/ydma_cov.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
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
    return exe


def parse_y(err):
    e_lines, y_lines = [], []
    for ln in err.split('\n'):
        if ln.startswith('[E] '):
            e_lines.append({k: int(v) for k, v in
                            (it.split('=') for it in ln[4:].split())})
        elif ln.startswith('[Y] '):
            y_lines.append({k: int(v) for k, v in
                            (it.split('=') for it in ln[4:].split())})
    return e_lines, y_lines


def main():
    print('== v1505-sqydma y-DMA 执行级插桩 · %s 档 ==' % ('FULL' if FULL else 'FAST'))
    exN = compose(PKG_NEW, K_NEW, True, 'new')
    exP = compose(PKG_PAR, K_PAR, False, 'par')
    print('  编译 OK（插桩只进临时 TU）')
    bad = 0
    for cs in CASES:
        name, n, m, d, k, r, dt, bn = cs[:8]
        bx = cs[8] if len(cs) > 8 else 1
        by = cs[9] if len(cs) > 9 else 1
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed, half=400,
                            bx=bx, by=by)
        oN = os.path.join(OUTD, '%s.%s.%d.N.txt' % (PKG_NEW, name, bn))
        oP = os.path.join(OUTD, '%s.%s.%d.P.txt' % (PKG_PAR, name, bn))
        rN, eN = ab.run(exN, c, oN, bn)
        rP, eP = ab.run(exP, c, oP, bn)
        if rN is None or rP is None:
            print('  %-14s 运行失败 new=%r par=%r' % (name, (eN or '')[:60], (eP or '')[:60]))
            bad += 1
            continue
        verd = ab.cmp_bytes(rN, rP)
        e_lines, y_lines = parse_y(eN or '')
        cores = {}
        for it in e_lines:
            cores[(it['qs0'], it['qs1'])] = 1
        sum_nq = sum(b - a for (a, b) in cores)
        hits = [it for it in y_lines if it['ydma'] == 1]
        miss = [it for it in y_lines if it['ydma'] == 0]
        nq_hits = ','.join(str(it['nq']) for it in hits)
        ok = (verd == 'OK') and (sum_nq == m)
        if not ok:
            bad += 1
        print('  %-14s bn=%-2d %-6s 核数=%-2d Σnq=%-6d (m=%d)  进门=%-3d 次  未进=%-3d 次  nq=[%s]'
              % (name, bn, verd, len(cores), sum_nq, m, len(hits), len(miss),
                 (nq_hits if len(nq_hits) <= 46 else nq_hits[:43] + '...')))
        if miss:
            print('                 未进门的行（应只出现在 gate-nq1）: nq=%s'
                  % ','.join(sorted({str(it['nq']) for it in miss})))
    print('')
    print('RESULT: %s   (%d 个用例异常 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
