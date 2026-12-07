# -*- coding: utf-8 -*-
# =====================================================================
# [v2030-split-c2] 新分支的**专项对拍**（本包唯一新增门禁）
#
# 为什么要新脚本：`_suite_vec.py` / `_suite_cells.py` / `_suite_seg.py` / `v1032_pc.py` 四个套件
#   都只调 `RadiusRunRange<DD, FP16>` 的**默认实例**，而且驱动 `build/research/2dtile/drv.cpp`
#   是冻结区、**不会**调 `RadiusSmallDirect`，更不会传 `entryFull=true`。
#   可是本包的两个改动恰好全落在那两处：
#     改动 1/2 = `RadiusSmallDirect` 的进臂闸 `bx == 1` → `bx == 1 ∨ (by == 1 ∧ px[0] == 0)`；
#     改动 2/2 = 入口 `fastOK` 的 `tvBx == 1` → `tvBx == 1 ∨ uniWin`。
#   ⇒ 不新写一个驱动，这两处**本地零覆盖**（AGENTS §0 第 5 条：`bn=1` 门禁对分区类分支零覆盖）。
#
# 三列（同一个二进制，靠 argv 的 `mode` 选入口，见 `drv2030.cpp`）：
#   A = mode 0 oracle   `RadiusRunRange<DD,FP16>`                ← 父包默认实例（全臂）
#   B = mode 1 sd       `RadiusSmallDirect<...,entryFull=true>`  ← 复刻入口快路；decline 则逐位回落 A
#   C = mode 2 csr1     `RadiusRunRange<DD,FP16,false,true>`     ← USE_CSR=1 实例（Tile4Scan/UbDirect 被裁）
#
# 判据（三条，缺一不算过）：
#   ① A ≡ B 逐 token 全等（输出是 int64 ⇒ 逐 token = 逐字节）；
#   ② 正向用例的 B 列 `hit > 0`（**闸真的开了**，否则"相同"是零证据 —— AGENTS §8.5）；
#   ③ 负向用例（`px[0] != 0` / `by > 1`）的 B 列 `hit == 0`（fail-closed，一个字节都不许自己写）；
#   ④ A ≡ C 逐 token 全等（**裁臂不改语义**：C 列没有 Tile4Scan/UbDirect ⇒ 必须与 A 同输出）。
#
# ⚠️ 本脚本**只证语义**。`RadiusSmallDirect` 比老路便宜多少，本地一个字都证明不了。
# ⚠️ 入口 `radius()` 本体（TilingKey 三分支 / `KernelRadius::Process()` 的 CSR 分派）在 `[CORE-END]`
#   之后、且 shim 没有 `GetBlockNum` ⇒ 本地编不进来 ⇒ **改动 2/2 只有真机覆盖**（NOTES §5 已登记）。
#
# 用法：python -B build/v2030_split_c2/test_c2_by1.py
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
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2030-split-c2', 'op_kernel', 'radius.cpp')
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
DRV = os.path.join(HERE, 'drv2030.cpp')
EXE = os.path.join(HERE, '_drv2030.exe')
TU = os.path.join(HERE, '_tu2030.cpp')
CASE = os.path.join(HERE, '_case2030.txt')
OUTD = os.path.join(HERE, '_out2030')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def compose():
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(PKG)
    parts = [
        '// 自动生成，勿手改（build/v2030_split_c2/test_c2_by1.py）',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    with io.open(TU, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', EXE, TU],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % EXE)


def run(mode, case, bn=8, qblk=0, probe=0, bhead=0):
    name, cobj = case
    REF.dump_case(cobj, CASE)
    tag = '%s_m%d_bn%d' % (name, mode, bn)
    out = os.path.join(OUTD, tag + '.txt')
    p = subprocess.run([EXE, CASE, out, str(mode), str(bn), str(qblk), str(probe), str(bhead)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    st = {}
    for ln in (p.stderr or '').strip().split('\n'):
        if ln.startswith('STAT '):
            for it in ln[5:].split():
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


def cmp_bytes(a, b):
    ta, tb = toks(a), toks(b)
    if len(ta) != len(tb):
        return 'LEN %d/%d' % (len(ta), len(tb))
    bad = sum(1 for x, y in zip(ta, tb) if x != y)
    return 'OK' if bad == 0 else 'DIFF %d tok' % bad


# ---------------------------------------------------------------------------
# 用例表
#   kind = 'pos'  ⇒ 期望 hit > 0（闸开了）
#   kind = 'neg'  ⇒ 期望 hit == 0（fail-closed）
#   kind = 'reg'  ⇒ 旧路回归（`bx == 1` 仍然进得去，改动不许把它弄坏）
#   kind = 'csr'  ⇒ 只跑 A vs C（裁臂等价），不跑 B
# ---------------------------------------------------------------------------
def build_cases():
    C = [
        # ---- 正向：c2 画像（fp32 D=2 多批 by=1）----
        mk('pos-bx2-d2-k32', 1024, 64, 2, 32, 6.0, 2, 1),                  # k%8==0
        mk('pos-bx2-d2-k25', 1024, 64, 2, 25, 6.0, 2, 1),                  # k%8!=0（c2 的 k 档）
        mk('pos-bx2-d2-k31', 1024, 80, 2, 31, 6.0, 2, 1),                  # k%8!=0 ⇒ qa=8
        mk('pos-bx4-d2-k16', 2048, 128, 2, 16, 6.0, 4, 1),                 # bx=4
        mk('pos-bx2-d2-k40-ign', 1024, 64, 2, 40, 6.0, 2, 1, ign=True),    # ignSame 开
        # ---- 正向：D=3 也不许被误伤 ----
        mk('pos-bx2-d3-k40', 1024, 64, 3, 40, 6.0, 2, 1),
        # ---- 正向：fp16 模板实例 ----
        mk('pos-bx4-d2-f16-k24', 2048, 64, 2, 24, 6.0, 4, 1, dtype='f16'),
        # ---- 负向：px[0] != 0（题面禁止，但闸必须 fail-closed）----
        mk('neg-px0-8-d2-k25', 1024, 64, 2, 25, 6.0, 2, 1, px=[8, 512, 1024]),
        mk('neg-px0-64-d2-k16', 1024, 64, 2, 16, 6.0, 2, 1, px=[64, 512, 1024]),
        # ---- 负向：by > 1（多批 y ⇒ 不再是一条升序窗）----
        mk('neg-bx2-by2-d2-k25', 1024, 64, 2, 25, 6.0, 2, 2),
        mk('neg-bx4-by3-d2-k16', 2048, 96, 2, 16, 6.0, 4, 3),
        # ---- 回归：bx == 1 的老路（c8 画像）必须照旧进得去 ----
        mk('reg-bx1-by2-d2-k25', 1024, 64, 2, 25, 6.0, 1, 2),
        mk('reg-bx1-by1-d2-k32', 1024, 64, 2, 32, 6.0, 1, 1),
        # ---- 裁臂等价（A vs C）：这几条在 A 列会走 UbDirect / Tile4Scan ----
        mk('csr-c6like-d2-k56', 4096, 128, 2, 56, 6.0, 1, 1),              # fp32 D=2 k%8!=0 ⇒ UbDirect
        mk('csr-c4like-d3-k64', 8192, 256, 3, 64, 6.0, 1, 1),              # fp32 D=3 ⇒ Tile4Scan
        mk('csr-c5like-d3-f16-k64', 8192, 256, 3, 64, 6.0, 1, 1, dtype='f16'),
        mk('csr-d2-k8', 4096, 128, 2, 8, 6.0, 1, 1),
    ]
    kind = {}
    for name, _ in C:
        if name.startswith('pos-'):
            kind[name] = 'pos'
        elif name.startswith('neg-'):
            kind[name] = 'neg'
        elif name.startswith('reg-'):
            kind[name] = 'reg'
        else:
            kind[name] = 'csr'
    return C, kind


def main():
    os.makedirs(OUTD, exist_ok=True)
    log('=' * 104)
    log('[v2030-split-c2] 专项对拍：`uniWin` 进臂闸 + `USE_CSR` 裁臂')
    log('  A = RadiusRunRange<DD,FP16>（父包默认实例，全臂）')
    log('  B = RadiusSmallDirect<...,entryFull=true>（复刻入口快路，decline ⇒ 回落 A）')
    log('  C = RadiusRunRange<DD,FP16,false,true>（USE_CSR=1：无 Tile4Scan / 无 UbDirect）')
    log('=' * 104)
    compose()
    log('  编译 OK: %s' % os.path.basename(EXE))
    log('')
    log('%-26s %-4s %-9s %-9s %-6s %-6s %-6s %s' %
        ('case', 'kind', 'A==B', 'A==C', 'hit', 'fb', 'skip', 'note'))
    log('-' * 104)
    cases, kind = build_cases()
    nbad = 0
    for bn in (8, 40):
        log('---- bn = %d%s ----' % (bn, '（判题 ms 拓扑）' if bn == 40 else ''))
        for name, c in cases:
            kd = kind[name]
            rawA, stA = run(0, (name, c), bn)
            rawC, stC = run(2, (name, c), bn)
            rAC = cmp_bytes(rawA, rawC)
            if kd == 'csr':
                ok = (rAC == 'OK')
                nbad += 0 if ok else 1
                log('%-26s %-4s %-9s %-9s %-6s %-6s %-6s %s' %
                    (name, kd, '-', rAC, '-', '-', '-', '裁臂等价'))
                continue
            rawB, stB = run(1, (name, c), bn)
            rAB = cmp_bytes(rawA, rawB)
            hit = stB.get('hit', 0)
            fb = stB.get('fb', 0)
            skip = stB.get('skip', 0)
            if kd == 'pos':
                need = hit > 0
                strict = (fb == 0)          # 每核都兑现：AGENTS §20「全部核 ok=1」
                note = '闸已开' if need else '❌ 闸没开（正向用例必须 hit>0）'
                if need and not strict:
                    note += '；⚠ 有 %d 核 decline（真机上这些行会漏写）' % fb
                need = need and strict
            elif kd == 'neg':
                need = (hit == 0)
                note = 'fail-closed ✓' if need else '❌ 负向用例却进了臂'
            else:
                need = hit > 0
                note = '老路仍通' if need else '❌ bx==1 的老路被弄坏'
                need = need and (fb == 0)
            ok = (rAB == 'OK') and (rAC == 'OK') and need
            nbad += 0 if ok else 1
            log('%-26s %-4s %-9s %-9s %-6d %-6d %-6d %s' %
                (name, kd, rAB, rAC, hit, fb, skip, note))
    log('')
    if nbad == 0:
        log('RESULT: PASS   （A≡B、A≡C 逐 token 全等；正向 hit>0；负向 hit==0）')
        return 0
    log('RESULT: FAIL   (%d 条不合格)' % nbad)
    return 1


if __name__ == '__main__':
    sys.exit(main())
