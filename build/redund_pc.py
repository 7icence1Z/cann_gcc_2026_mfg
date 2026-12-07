# -*- coding: utf-8 -*-
"""v1580-c4share 判题拓扑（bn=40）对拍 + 插桩计数 —— 五道门的结构性盲区（AGENTS §9 第 ⑳ 条）。

## 为什么必须另建

五道门（`_suite_vec` 29 / `_suite_cells` 8 / `_suite_seg` 13 / golden / prefire）全跑 `bn=1`
⇒ 一个核包办全部 `nc` 个格 ⇒ 每核格数 = `nc/1` = 80 ⇒ 新分支的闸 `nmc == 2` **永不成立**。
`29/29 PASS` 在那条闸下只等于"旧路自比旧路"，对新机制**零信息**。

判题机 `blockDim = 40`（`wide_axis` 钳过，host L112-152）⇒ `nc=80/bn=40` ⇒ 每核恰好 2 格。
本脚本把 `bn` 显式设成 40，并用 `-DREDUND_PC` 打开包内插桩，读**真正执行了几次** `RadiusCellLoad`。

## 期望值怎么来的（不硬编码任何判题数字）

`RadiusCellLoad` 每核调用数 = **点侧** `packets × ceil(n/2048)` + **查询侧** `每核格数 × ceil(m/2048)`。
packets 与命中分布有关 ⇒ 不从公式硬算，而是**用 base 的实读数反推**：

    base 每核装载数  = dcCalls(base)/bn
    查询侧每格 slab  = rslab = ceil(min(65536,m)/2048)
    入闸 ⇒ 每核装载数 = base/bn − rslab     （2 格共用 1 遍 ⇒ 省下 rslab 次）
    不入闸 ⇒ 每核装载数 = base/bn

判据（缺一条就算 FAIL）：
  ① cand 输出与 base **逐字节相同**（这是本机制唯一的正确性要求）；
  ② 入闸用例：每核 `lc 增量 == base/bn − rslab`、`share 增量 == rslab`、`Σrows == m`、
     驱动 `dcCalls` 恰好少 `bn·rslab`、`gath` 恰好少 `2·bn·rslab`（`RadiusCellLoad` 每次 2 个 `Gather`）；
  ③ 未入闸用例（c5 档 / DD=3）：每核 `lc 增量 == base/bn`、`share == 0`、`dcCalls` **一点不降**；
  ④ 插桩行数 == bn（每个核都真的走到了那条分支），且 `lc/share/rows` 三列**逐核增量全相等**。

用法: python -X utf8 -B build/redund_pc.py [bn] [cand包名]        变异体：先设 REDUND_MUTANT=1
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

BASE = 'v940-c2vec'
argv = [a for a in sys.argv[1:] if not a.startswith('-')]
BN = int(argv[0]) if argv else 40
CAND = argv[1] if len(argv) > 1 else 'v1580-c4share'
MUTANT = bool(os.environ.get('REDUND_MUTANT'))

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'redund_pc_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                     n       m     d  k    r     dtype  half  gate?
#   gate=True  ⇒ 期望走新分支（DD=2 ∧ !fp16 ∧ n<=32768 ∧ 每核 2 格）
CASES = [
    #  c4 档：n<=32768 ⇒ nc=80；bn=40 ⇒ 每核 2 格。r=6.0 是对拍常用密度。
    ('c4like-bn40',        20000,  6000,  2, 64,  6.0,  'f32', 400, True),
    #  稀疏档（判题数据命中率 10~20% 那一侧）：只改 r，机制相同。
    ('c4like-sparse',      20000,  6000,  2, 64,  0.126,'f32', 400, True),
    #  c5 档：n=61440>32768 ⇒ nc=40 ⇒ 每核 1 格 ⇒ **不许**入闸（原路，逐字节不变）。
    ('c5like-f16',         61440,  5100,  3, 64,  6.0,  'f16', 400, False),
    #  DD=3 ⇒ 编译期闸关（新分支在目标码里不存在），输出必须逐字节不变。
    ('d3-f32-nogate',      20000,  6000,  3, 64,  6.0,  'f32', 400, False),
    #  稠密档（顶满 K，走 v809 整行 DMA）：验行表内容与顺序。
    ('c4like-dense',       20000,  6000,  2, 64,  60.0, 'f32', 400, True),
    #  m 大档：查询侧 13 slab（= 判题 c4 的 `ceil(25757/2048)`），与判题同量级。
    ('c4like-m25757',      20000, 25757,  2, 64,  6.0,  'f32', 400, True),
]


def compose(pkg, tag, defs=()):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/redund_pc.py）  %s  %s  bn=%d' % (pkg, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
    ] + ['#define %s 1' % d for d in defs] + [core, drv]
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


def counts(err):
    """驱动自带计数器（STAT / ST2 / ST3），第三方口径。"""
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' not in it:
                        continue
                    k, v = it.split('=', 1)
                    try:
                        d[k] = int(v)
                    except ValueError:
                        pass
    return d


def redund(err):
    """包内 `-DREDUND_PC` 插桩：每核一行累计值。"""
    out = []
    for ln in err.split('\n'):
        if ln.startswith('REDUND '):
            d = {}
            for it in ln[len('REDUND '):].split():
                k, v = it.split('=', 1)
                d[k] = int(v)
            out.append(d)
    return out


def deltas(rows, key):
    prev, ds = 0, []
    for r in rows:
        ds.append(r[key] - prev)
        prev = r[key]
    return ds


def main():
    print('== v1580 共用装载 · 判题拓扑 bn=%d · base=%s / cand=%s%s   (%d 用例) =='
          % (BN, BASE, CAND, '  [变异体模式]' if MUTANT else '', len(CASES)))
    exB = compose(BASE, 'base')
    exC = compose(CAND, 'cand', defs=('REDUND_PC',))
    bad = 0
    for (name, n, m, d, k, r, dt, half, gate) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                            same=False, half=half)
        oB = os.path.join(OUTD, '%s.%s.%d.base.txt' % (CAND, name, BN))
        oC = os.path.join(OUTD, '%s.%s.%d.cand.txt' % (CAND, name, BN))
        rB, eB = ab.run(exB, c, oB, BN)
        rC, eC = ab.run(exC, c, oC, BN)
        if rB is None or rC is None:
            print('  %-16s 运行失败 base=%s cand=%s' % (name, (eB or '')[:60], (eC or '')[:60]))
            bad += 1
            continue
        same = (rB == rC)
        sB, sC = counts(eB), counts(eC)
        rd = redund(eC)
        lc = deltas(rd, 'lc')
        sh = deltas(rd, 'share')
        rw = deltas(rd, 'rows')
        rslab = (min(65536, m) + 2047) // 2048
        #   格数与每核格数：`nc=(n>32768)?40:80`（L1701），格票 `cell*m/nc` 落进宽度 `m/bn` 的窗口
        #   ⇒ 每核格数 = ceil(nc/bn)。注意 `lc` 只数**查询侧**装载（L1852），点侧在 `RadiusCellGroup`
        #   L1679 里、没有插桩 ⇒ `lc` 的期望值只含查询侧。
        nc = 40 if n > 32768 else 80
        cells_pc = -(-nc // BN)
        if gate and not MUTANT:
            want_lc, want_sh = rslab, rslab
        elif gate and MUTANT:
            want_lc, want_sh = cells_pc * rslab, 0
        else:
            want_lc, want_sh = cells_pc * rslab, 0
        dcb, dcc = sB.get('dcCalls', -1), sC.get('dcCalls', -1)
        ok, why = same, ([] if same else ['输出不一致'])
        if not rd:
            ok = False
            why.append('插桩 0 行（闸没进 / 没编译进去）')
        else:
            if any(x != want_lc for x in lc):
                ok = False
                why.append('lc/核=%s 期望 %d (=%s)'
                           % (sorted(set(lc)), want_lc,
                              ('rslab' if (gate and not MUTANT) else '%d格*rslab' % cells_pc)))
            if any(x != want_sh for x in sh):
                ok = False
                why.append('share/核=%s 期望 %d' % (sorted(set(sh)), want_sh))
            if sum(rw) != m:
                ok = False
                why.append('Σrows=%d != m=%d' % (sum(rw), m))
            if len(rd) != BN:
                ok = False
                why.append('插桩行 %d != bn %d' % (len(rd), BN))
            want_dc = dcb if (not gate or MUTANT) else dcb - BN * rslab
            if dcc != want_dc:
                ok = False
                why.append('dcCalls %d 期望 %d（差 %d）' % (dcc, want_dc, dcb - dcc))
            want_ga = sB.get('gath', -1) if (not gate or MUTANT) else sB.get('gath', -1) - 2 * BN * rslab
            if sC.get('gath', -1) != want_ga:
                ok = False
                why.append('gath %d 期望 %d' % (sC.get('gath', -1), want_ga))
        if not ok:
            bad += 1
        print('  %-15s A==B:%-5s 核=%2d lc/核=%-5s share/核=%-4s Σrows=%d/%d %s dcCalls %d→%d (±%d) gath %d→%d%s'
              % (name, same, len(lc),
                 (str(sorted(set(lc))) if lc else '-'),
                 (str(sorted(set(sh))) if sh else '-'),
                 sum(rw), m,
                 ('rslab=%d nc=%d 格/核=%d' % (rslab, nc, cells_pc)),
                 dcb, dcc, dcb - dcc,
                 sB.get('gath', -1), sC.get('gath', -1),
                 '' if ok else '\n     <<< ' + '; '.join(why)))

    # ===== 盲区量化：五道门用的 bn=1 上，新闸**一次都不成立** =====
    print('')
    print('  ---- 盲区行（五道门的 bn=1 拓扑；新闸必须一次都不成立）----')
    _nm, c = ab.case_of('c4like-bn1', 20000, 6000, 2, 64, 6.0, ign=False,
                        dtype='f32', seed=12345, same=False, half=400)
    oB = os.path.join(OUTD, '%s.bn1.base.txt' % CAND)
    oC = os.path.join(OUTD, '%s.bn1.cand.txt' % CAND)
    rB, eB = ab.run(exB, c, oB, 1)
    rC, eC = ab.run(exC, c, oC, 1)
    rd = redund(eC)
    lc = deltas(rd, 'lc')
    sh = deltas(rd, 'share')
    same = (rB == rC)
    want = 80 * ((6000 + 2047) // 2048)   # bn=1 ⇒ 1 核包 80 格 ⇒ 每格 3 slab
    ok = same and lc == [want] and sh == [0]
    if not ok:
        bad += 1
    print('  %-15s A==B:%-5s 核=%d lc/核=%s share/核=%s  (bn=1 ⇒ 每核 %d 格 ⇒ 期望 lc=%d share=0)'
          % ('c4like-bn1', same, len(rd), lc, sh, 80, want))
    print('')
    print('RESULT: %s   (%d 个用例判负 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
