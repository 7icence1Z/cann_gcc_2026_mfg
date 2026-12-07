# -*- coding: utf-8 -*-
# =====================================================================
# [v2083-us4-slim] 专项对拍门禁（本包唯一新增门禁；本机 CPU 语义模拟）
#
# 为什么要新脚本：`_suite_vec.py` / `_suite_cells.py` / `_suite_seg.py` / `v1032_pc.py`
#   四个套件都只调 `RadiusRunRange<DD, FP16>` 的**默认实例**，而驱动
#   `build/research/2dtile/drv.cpp` 是冻结区、**不调** `RadiusSmallDirect`，也不传 `entryFull=true`。
#   本包唯一的功能改动（轴 3：`seg ∧ bx > 1` 多批进直扫臂）恰好全落在那两处 ⇒ 不新写驱动就零覆盖。
#
# 三列（同一个二进制，靠 argv 的 mode 选入口，见 `drv2083.cpp`）：
#   A = mode 0 oracle   `RadiusRunRange<DD,FP16>`                ← 父包默认实例（全臂，生产路径）
#   B = mode 1 sd       `RadiusSmallDirect<...,entryFull=true>`  ← 复刻入口快路；decline 则逐位回落 A
#   G = golden          `tools/radius_ref.py` 的 `window='full'` 格（朴素全扫 `[0,N)`、升序、全局 j）
#                       —— 依据 `build/golden_hypo_156.md` §3.1 L115 的判题机实测：
#                       全量窗 Pass / 后缀窗 Pass / **闭窗 199 错（两次逐位相同）**；AGENTS §0.8 第 2 条。
#
# 判据（四条，缺一不算过）：
#   ① B ≡ G 逐 token 全等（输出是 int64 ⇒ 逐 token = 逐字节）—— 所有 kind 都要过；
#   ② 正向 / 稠密用例的 B 列 `hit > 0`（**闸真的开了**，否则"相同"是零证据 —— AGENTS §8.5）；
#   ③ 正向用例 `fb == 0`（每个核都兑现；AGENTS §7 第 20 条「全部核 ok=1」）；
#   ④ A ≡ G（生产臂自己的口径）—— 只在 `sparse` 类用例上要求；`dense` 类**不要求**，
#      因为生产臂按 `[px[b], n)` 环形扫（旋转序），当某查询命中数 ≥ K 时它的 first-K 与
#      朴素全扫不同 —— 那正是"直扫臂比生产臂更贴判题 golden"的**正向证据**，必须打印出来而不是隐藏。
#
# ⚠️ 本脚本**只证语义**。`RadiusSmallDirect` 比老路便宜多少，本地一个字都证明不了。
# ⚠️ 入口 `radius()` 本体（TilingKey 三分支）在 `[CORE-END]` 之后、且 shim 没有 `GetBlockNum`
#   ⇒ 本地编不进来 ⇒ `Process()` 那 3 行入口闸放宽**只有真机覆盖**（NOTES §5 已登记）。
#
# 用法：python -X utf8 -B build/v2083_gate/gate_v2083_us4.py
# 退出码 0 = 四条判据全过。
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

GXX = r'C:\mingw64\bin\g++.exe'
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2083-us4-slim', 'op_kernel', 'radius.cpp')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SORTSTUB = os.path.join(HERE, '_sortstub.h')
DRV = os.path.join(HERE, 'drv2083.cpp')
EXE = os.path.join(HERE, '_drv2083.exe')
TU = os.path.join(HERE, '_tu2083.cpp')
CASE = os.path.join(HERE, '_case2083.txt')
OUTD = os.path.join(HERE, '_out2083')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def compose():
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(SORTSTUB, 'r', encoding='utf-8') as f:
        sortstub = f.read()          # shim2dt.h 无排序模型 ⇒ 补 v1932 的 Sort32/MrgSort 桩
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(PKG)
    parts = [
        '// 自动生成，勿手改（build/v2083_gate/gate_v2083_us4.py）',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim, sortstub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define V2083_MPROBE 1',
        core, drv,
    ]
    with io.open(TU, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', EXE, TU],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % EXE)


def run(mode, case, bn):
    name, cobj = case
    REF.dump_case(cobj, CASE)
    tag = '%s_m%d_bn%d' % (name, mode, bn)
    out = os.path.join(OUTD, tag + '.txt')
    p = subprocess.run([EXE, CASE, out, str(mode), str(bn), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    st = {}
    for ln in (p.stderr or '').strip().split('\n'):
        if ln.startswith('STAT ') or ln.startswith('PROBE '):
            for it in ln.split()[1:]:
                k, v = it.split('=')
                st[k] = int(v)
        elif ln.startswith('CANARY'):
            raise SystemExit('CANARY 越界: %s' % ln)
    if p.returncode != 0:
        raise SystemExit('运行失败 mode=%d case=%s: %s' % (mode, name, (p.stderr or '').strip()))
    with io.open(out, 'rb') as f:
        return f.read(), st


def cloud(rng, cnt, d, half=400, step=0.5):
    # 与 ab2dt 同一套格点云：r=6.0 时单点命中率 ~7e-4 ⇒ 命中数远小于 K（判题 c2/c8 的真实形态）
    return (rng.integers(-half, half + 1, size=(cnt, d)) * step).astype(np.float32)


def mk(name, n, m, d, k, r, bx, by, ign=False, dtype='f32', seed=1, px=None, py=None):
    rng = np.random.default_rng(seed)
    gx = cloud(rng, n, d)
    gy = cloud(rng, m, d)
    if px is None:
        px = [int(round(n * i / bx)) for i in range(bx + 1)] if bx > 1 else [0, n]
    if py is None:
        py = [int(round(m * i / by)) for i in range(by + 1)] if by > 1 else [0, m]
    c = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return (name, c)


def toks(raw):
    return raw.split()


def cmp_tok(a, b):
    ta, tb = toks(a), toks(b)
    if len(ta) != len(tb):
        return 'LEN %d/%d' % (len(ta), len(tb))
    bad = sum(1 for x, y in zip(ta, tb) if x != y)
    return 'OK' if bad == 0 else 'DIFF %d tok' % bad


def gold_text(case):
    """朴素全扫 `[0,N)` 的 golden，渲染成与驱动逐 token 可比的字节串。

    `beyond='full'`（不是 `'empty'`）：`by > bx` 时"没有 x 伙伴的 y 批"上，
    题面/判题口径是**照样全量扫**（`radius_ref` 的 `wrap-attr-global-scan-beyondfull` 格，
    L151-L153 的原话："answered with the SINGLE-BATCH full scan … instead of being left (-1,-1)"）。
    我们这条臂根本不看 `py` ⇒ 必须用 `'full'` 才对得上；用 `'empty'` 会把这些查询整行判成空槽
    （本包 `rg-bx1-by2-f16-k25` 就是被这个坑错了 23 行 —— 已定位，记录在 NOTES §6）。
    """
    case_name, cobj = case
    cell = dict(window='full', excl=('attr' if cobj.ignore_same else 'none'),
                jframe='global', order='scan', band='le', trunc='first', slots='global',
                batch='py', start='px', fill=REF.FILL, beyond='full')
    g = REF.golden(cobj, cell)
    e = g.shape[1]
    r0 = ' '.join(str(int(v)) for v in g[0])
    r1 = ' '.join(str(int(v)) for v in g[1])
    return ('%d\n%s\n%s\n' % (e, r0, r1)).encode('utf-8')


# ---------------------------------------------------------------------------
# 用例表
#   kind = 'sparse' ⇒ 命中远小于 K（判题形态）：要求 B≡G、A≡G、hit>0、fb==0
#   kind = 'dense'  ⇒ 命中 ≥ K（first-K 序敏感）：要求 B≡G、hit>0、fb==0；A 只打印
#   kind = 'neg'    ⇒ 闸外（`n>2048` / `nq>16` / `maxNq*kpad0>1024`）：要求 hit==0 且 B≡A≡G
# ---------------------------------------------------------------------------
def build_cases():
    C = [
        # ---- c2 画像：fp32 D=2、bx>1、k%8 两支 ----
        mk('sp-bx2-d2-k32', 1024, 64, 2, 32, 6.0, 2, 1),                 # k%8==0 ⇒ kk8==kk 支
        mk('sp-bx2-d2-k25', 1024, 64, 2, 25, 6.0, 2, 1),                 # k%8!=0 ⇒ qa=8 支
        mk('sp-bx2-d2-k31', 1024, 96, 2, 31, 6.0, 2, 1),
        mk('sp-bx4-d2-k16', 2048, 96, 2, 16, 6.0, 4, 1),                 # bx=4
        mk('sp-bx2-d2-k56', 1024, 64, 2, 56, 6.0, 2, 1),                 # k 大档
        # ---- D=3 / fp16 模板实例 ----
        mk('sp-bx2-d3-k40', 1024, 64, 3, 40, 6.0, 2, 1),
        mk('sp-bx3-d3-k24', 1024, 64, 3, 24, 6.0, 3, 1),
        mk('sp-bx4-d2-f16-k24', 2048, 64, 2, 24, 6.0, 4, 1, dtype='f16'),
        # ---- bx>1 ∧ by>1（双多批：改动前必然 decline）----
        mk('sp-bx2-by2-k25', 1024, 64, 2, 25, 6.0, 2, 2),
        mk('sp-bx3-by3-d3-k24', 1024, 96, 3, 24, 6.0, 3, 3),
        # ---- 退化 ptr_x：空批 / 非 8 对齐批界（全量臂与批无关，必须无视它们）----
        mk('sp-empty-xbat', 1024, 64, 2, 32, 6.0, 2, 2, px=[0, 0, 1024]),
        mk('sp-rb5-odd', 1024, 64, 2, 25, 6.0, 2, 1, px=[0, 5, 1024]),
        mk('sp-py-empty', 1024, 64, 2, 25, 6.0, 2, 2, py=[0, 0, 64]),
        # ---- ignSame 开（全局 j == 全局 i 剔除）----
        mk('sp-bx2-k32-ign', 1024, 64, 2, 32, 6.0, 2, 1, ign=True),
        mk('sp-bx2-k25-ign', 1024, 64, 2, 25, 6.0, 2, 1, ign=True),
        # ---- 稠密：每查询命中 ≥ K ⇒ first-K 对扫描序敏感（A 的环形序会与 G 不同）----
        mk('dn-bx2-d2-k32', 1024, 64, 2, 32, 400.0, 2, 1),
        mk('dn-bx2-d2-k25', 1024, 64, 2, 25, 400.0, 2, 1),
        mk('dn-bx4-d3-k40', 1024, 96, 3, 40, 400.0, 4, 1),
        mk('dn-bx2-k32-ign', 1024, 64, 2, 32, 400.0, 2, 1, ign=True),
        # ---- 回归：单批老路（c1 / c7 / c8 画像）—— 改动前就在跑，不许被弄坏 ----
        mk('rg-bx1-by1-d3-k32', 448, 75, 3, 32, 6.0, 1, 1),              # c1 画像
        mk('rg-bx1-by1-d3-k25', 1024, 64, 3, 25, 6.0, 1, 1),             # c7 画像
        mk('rg-bx1-by2-f16-k25', 1024, 64, 2, 25, 6.0, 1, 2, dtype='f16'),  # c8 画像
        # ---- 闸外（负向）：必须 fail-closed ----
        mk('ng-n4096', 4096, 64, 2, 32, 6.0, 2, 1),                      # n > 2048
        mk('ng-nqBig-k32', 1024, 1200, 2, 32, 6.0, 2, 1),                # bn=20/40 都 nq>16 ⇒ decline
        mk('ng-nqBig-k25', 1024, 1200, 2, 25, 6.0, 2, 1),                # 两个 bn 下 maxNq*kpad0 > 1024
    ]
    kind = {}
    for name, _ in C:
        kind[name] = ('sparse' if name.startswith('sp-') else
                      'dense' if name.startswith('dn-') else
                      'reg' if name.startswith('rg-') else 'neg')
    return C, kind


def main():
    def done(rc):
        with io.open(os.path.join(HERE, '_log_gate.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(LOG) + '\n')
        return rc

    os.makedirs(OUTD, exist_ok=True)
    log('=' * 112)
    log('[v2083-us4-slim] 专项对拍：`seg ∧ bx > 1` 多批进直扫臂 + `k%8!=0` 并发落盘 + 常数掩码提前')
    log('  A = RadiusRunRange<DD,FP16>（父包默认实例 = 生产臂）')
    log('  B = RadiusSmallDirect<...,entryFull=true>（复刻入口快路，decline ⇒ 逐位回落 A）')
    log('  G = radius_ref `window=full`（朴素全扫 [0,N)、升序、全局 j = 判题 golden 口径）')
    log('=' * 112)
    compose()
    log('  编译 OK: %s' % os.path.basename(EXE))
    log('')
    log('%-22s %-7s %-8s %-7s %-6s %-5s %-5s %-9s %-5s %s' %
        ('case', 'kind', 'B==G', 'A==G', 'hit', 'fb', 'multi', 'q/m', 'bn', 'note'))
    log('-' * 112)
    cases, kind = build_cases()
    nbad = 0
    nhit = 0
    nmulti = 0
    for bn in (20, 40):
        log('---- bn = %d%s ----' % (bn, '（判题 µs 拓扑）' if bn == 20 else '（判题 ms 拓扑）'))
        for name, c in cases:
            kd = kind[name]
            g = gold_text((name, c))
            rawA, stA = run(0, (name, c), bn)
            rawB, stB = run(1, (name, c), bn)
            rBG = cmp_tok(rawB, g)
            rAG = cmp_tok(rawA, g)
            rAB = cmp_tok(rawA, rawB)
            hit = stB.get('hit', 0)
            fb = stB.get('fb', 0)
            multi = stB.get('multi', 0)
            sk = stB.get('skip', 0)
            q = stB.get('q', 0)
            m_ = int(getattr(c, 'M', 0)) if hasattr(c, 'M') else 0
            if not m_:
                m_ = len(getattr(c, 'y', []))
            # AGENTS §9 ⑳ 的两条硬账：每核 ok/skip 计数必须凑满 bn；**多批**用例里进了臂的核必须把
            # 全部 m 条查询都算过（`sum(nq) == m`）。单批（bx == 1）不亮这条插桩 ⇒ `q == 0` 是定义域外，
            # 不参与断言（`rg-*` 三例就是这种情况）。
            bx = len(getattr(c, 'ptr_x', [0, 1])) - 1
            by = len(getattr(c, 'ptr_y', [0, 1])) - 1
            acct = (hit + fb + sk == bn) and ((q == m_) if (fb == 0 and bx > 1) else True)
            #   `A ≡ G` 只在 `by == 1` 上要求：`by > 1` 时生产臂按 `[px[b], n)` + `[0, px[b])` 的
            #   **旋转序**扫（AGENTS §0.4 的 `RadiusRunSegVecF32` / `GridScan`），行内命中顺序与升序
            #   全扫不同 ⇒ `A ≠ G` 是**父包既有性质**，与本包无关（这一条由 `_ab_parent.py` 另证：
            #   父包/本包的 A 列逐 token 相同）。`by == 1` 时 `rb = px[0] = 0` ⇒ 环序退化为升序 ⇒ 必须相等。
            needA = (by == 1)
            astr = rAG if needA else (rAG + '（by>1，不判）')
            if kd == 'neg':
                ok = (hit == 0) and (rBG == 'OK') and ((rAG == 'OK') or not needA)
                note = '闸外 ✓' if ok else ('❌ 闸外却进了臂' if hit else '❌ 与 G 不符')
            elif kd == 'dense':
                ok = (rBG == 'OK') and (hit > 0) and (fb == 0) and ((rAG == 'OK') or not needA)
                note = '直扫 ≡ 判题 golden'
                if rAG != 'OK':
                    note += '；生产臂环序与 G 不同（%s，预期的正向证据）' % rAG
            elif kd == 'reg':
                ok = (rBG == 'OK') and ((rAG == 'OK') or not needA) and (hit > 0) and (fb == 0)
                note = '单批老路未动' if ok else '❌ 老路被弄坏'
            else:
                ok = (rBG == 'OK') and ((rAG == 'OK') or not needA) and (hit > 0) and (fb == 0)
                note = '闸已开 ≡ G ≡ A' if ok else '❌ 不合格'
                if ok and rAB != 'OK':
                    note += '（⚠ A≠B 但 A≡G：调试信息）'
            if not acct:
                ok = False
                note += ' ❌ 核账不平（hit+fb+skip=%d≠%d 或 sum(nq)=%d≠m=%d）' % (
                    hit + fb + sk, bn, q, m_)
            nbad += 0 if ok else 1
            nhit += hit
            nmulti += multi
            log('%-22s %-7s %-8s %-7s %-6d %-5d %-5d %5d/%-5d %-5d %s' %
                (name, kd, rBG, astr, hit, fb, multi, q, m_, bn, note))
    log('')
    log('汇总：hit 合计 %d 核次；multi 插桩合计 %d 核次；不合格 %d 条'
        '（每行 hit+fb+skip 已核平 = bn，进臂核 sum(nq) == m）' % (nhit, nmulti, nbad))
    if nbad == 0 and nhit > 0 and nmulti > 0:
        log('RESULT: PASS   （B≡G 逐 token 全等；正向 hit>0 且 fb==0；负向 fail-closed；多批插桩 > 0）')
        return done(0)
    if nbad == 0 and nhit == 0:
        log('RESULT: FAIL   （hit 恒 0：闸没开，"相同"是零证据）')
        return done(1)
    if nbad == 0:
        log('RESULT: FAIL   （multi 插桩恒 0：多批分支一次都没跑）')
        return done(1)
    log('RESULT: FAIL   (%d 条不合格)' % nbad)
    return done(1)


if __name__ == '__main__':
    sys.exit(main())
