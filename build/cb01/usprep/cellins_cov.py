# -*- coding: utf-8 -*-
"""`v1507-cellins` 的**执行级**插桩（新建脚本，只写 `build/cb01/usprep/`；`ops/` 一字节不碰）。

## 为什么必须另建
`AGENTS §9 ⑳`：五门全跑 `bn=1`，而 cells 臂的**每一格只由 `ticket = cell*a.m/nc` 落中的那一个核**
处理（父包 L1751–1753），核数一变，每核拿到的格数就变；`bn=1` 时 40 核的拓扑塌成 1 核。
⇒ 五门 8/8 只证明"旧路自比旧路"，**不证明 A1/A2 落在执行路径上、也不给出触发次数**。

本脚本把 `bn` 设成**判题拓扑 40**，在 `RadiusCellRows` 的取行段尾部打一行 `[R]`，回答四件事：

  1. `RadiusCellRows` **真被调了几次**（每核几 slab、几格），`Σ(q1-q0) == m`；
  2. **`nsrc` 的分布**（A1 把它压成的源列表长度；`2*DD` 只在格内格才取满）；
  3. **A2 的配对读真跑了几次**（`pair` 行数 / `cnt` 命中数 / `odd` 奇数尾）；
  4. 输出与父包 `v940-c2vec` **逐字节相同**（插桩只进临时 TU）。

用法: python -X utf8 -B build/cb01/usprep/cellins_cov.py
退出码 0 = 全部逐字节相同、`Σnq == m`、且每核都真的跑过 `RadiusCellRows`。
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
OUTD = os.path.join(HERE, '_cellins_cov')
os.makedirs(OUTD, exist_ok=True)

PKG_NEW = 'v1507-cellins'
PKG_PAR = 'v940-c2vec'
K_NEW = os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(ROOT, 'ops', 'radius', PKG_PAR, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                 n      m     d  k    r   dtype  备注（判题拓扑 bn=40）
CASES = [
    # c4 判题形状档：`n ∈ [16384,24576)` ⇒ `nc=80` ⇒ 每核 **2 格**；`m=6000` ⇒ 每格 3 slab ⇒ 每核 6
    ('c4like-f32',     20000,  6000, 2, 64, 6.0, 'f32'),
    # c5 判题形状档：`n ∈ [57344,65536)` ⇒ `nc=40` ⇒ 每核 **1 格**；fp16 + D=3 / D=2 两态
    ('c5like-f16-d3',  61440,  5100, 3, 64, 6.0, 'f16'),
    ('c5like-f16-d2',  61440,  5100, 2, 32, 6.0, 'f16'),
    # D=3 fp32（`2*DD = 6` 源满配）＋ 极小 `m`（1 slab/格的边界）
    ('c4like-d3-f32',  20000,  6000, 3, 32, 6.0, 'f32'),
    # 退化档：cells 臂自己的门（`m>=512`/`armWorth`）把它挡掉 ⇒ **预期 0 slab**。
    #   它的存在意义是证明"0 触发"而不是"没测"（AGENTS §9 ⑳ 的老坑）。末位 True = 允许 0 行。
    ('tiny-m513',      20000,   513, 2, 64, 6.0, 'f32', True),
]
BN = 40

ANCH = ('        if (j < jc) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }\n')
PRINT_R = ('        { std::fprintf(stderr, "[R] q0=%ld q1=%ld st=%ld len=%ld nsrc=%ld cnt=%ld'
           ' pair=%ld odd=%ld\\n", (long)a.q0, (long)a.q1, (long)st, (long)len, (long)nsrc,'
           ' (long)jc, (long)(j/2), (long)((j<jc)?1:0)); }\n')


def inject(core):
    assert core.count(ANCH) == 1, 'anchor R count %d' % core.count(ANCH)
    return core.replace(ANCH, ANCH + PRINT_R)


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
        '// 自动生成，勿手改（build/cb01/usprep/cellins_cov.py）  %s  %s' % (pkg, tag),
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


def parse_r(err):
    out = []
    for ln in err.split('\n'):
        if ln.startswith('[R] '):
            out.append({k: int(v) for k, v in (it.split('=') for it in ln[4:].split())})
    return out


def main():
    print('== v1507-cellins 取行段执行级插桩 · bn=%d（判题拓扑） ==' % BN)
    exN = compose(PKG_NEW, K_NEW, True, 'new')
    exP = compose(PKG_PAR, K_PAR, False, 'par')
    print('  编译 OK（插桩只进临时 TU）')
    bad = 0
    for case in CASES:
        name, n, m, d, k, r, dt = case[:7]
        zero_ok = (len(case) > 7) and bool(case[7])
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed, half=400)
        oN = os.path.join(OUTD, '%s.%s.N.txt' % (PKG_NEW, name))
        oP = os.path.join(OUTD, '%s.%s.P.txt' % (PKG_PAR, name))
        rN, eN = ab.run(exN, c, oN, BN)
        rP, eP = ab.run(exP, c, oP, BN)
        if rN is None or rP is None:
            print('  %-14s 运行失败 new=%r par=%r' % (name, (eN or '')[:60], (eP or '')[:60]))
            bad += 1
            continue
        verd = ab.cmp_bytes(rN, rP)
        rows = parse_r(eN or '')
        cores = {}
        for it in rows:
            cores.setdefault((it['q0'], it['q1']), 0)
            cores[(it['q0'], it['q1'])] += 1
        sum_q = sum(b - a for (a, b) in cores)
        ncells = {}
        for it in rows:
            if it['st'] == 0:
                key = (it['q0'], it['q1'])
                ncells[key] = ncells.get(key, 0) + 1
        ncell_tot = sum(ncells.values())
        sum_len = sum(it['len'] for it in rows)
        sum_cnt = sum(it['cnt'] for it in rows)
        sum_pair = sum(it['pair'] for it in rows)
        sum_odd = sum(it['odd'] for it in rows)
        hist = {}
        for it in rows:
            hist[it['nsrc']] = hist.get(it['nsrc'], 0) + 1
        per_core = sorted(set(cores.values()))
        if zero_ok:
            # 退化档：cells 臂自己的门挡掉 ⇒ 预期 0 slab（"0 触发"必须是测出来的）
            ok = (verd == 'OK') and (len(rows) == 0)
        else:
            ok = (verd == 'OK') and (sum_q == m) and (ncell_tot > 0) \
                and all(v > 0 for v in cores.values()) and (sum_len == ncell_tot * m)
        if not ok:
            bad += 1
        print('  %-14s %-6s 核数=%-2d Σ(q1-q0)=%-6d (m=%d)'
              % (name, verd, len(cores), sum_q, m))
        print('                 RadiusCellRows: 总 slab=%-4d 每核=[%s]  格数=%-3d（每核=[%s]）'
              % (len(rows), ','.join(str(v) for v in per_core),
                 ncell_tot, ','.join(str(v) for v in sorted(set(ncells.values())))))
        print('                 nsrc 分布=%s   Σlen=%d (=格数×m:%s)'
              % (','.join('%d:%d' % (k2, v) for k2, v in sorted(hist.items())),
                 sum_len, 'OK' if sum_len == ncell_tot * m else 'MISMATCH'))
        print('                 取行: 命中合计=%-6d  配对读=%-5d 次  奇数尾=%-3d 次'
              ' （配对省 %d 次 UB 读）' % (sum_cnt, sum_pair, sum_odd, sum_pair))
    print('')
    print('RESULT: %s   (%d 个用例异常 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
