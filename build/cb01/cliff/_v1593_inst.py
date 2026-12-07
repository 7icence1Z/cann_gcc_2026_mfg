# -*- coding: utf-8 -*-
"""v1593-ybulk 三条插桩（`AGENTS §9 ⑳`）—— **只数次数，不看时间**。血统 = `v940-c2vec`。

为什么必须另建：`_golden_cmp` / `v1032_pc` 的 8 个用例全是 cells 臂 shape（`m >= 5 100`、`n >= 16 384`
⇒ `armWorth > 0`），**根本不进本包改的 `RadiusGridScan`** ⇒ 那两门对新分支零覆盖。
本脚本用网格臂 shape（`armWorth = n*0.109125 - 2798 < 0`），把 shim 的全局计数器差出来：

  ① `g_n_dcc`（GM→UB `DataCopy` **调用**次数；v940 L58）：新路每条 (核, chunk) 恰好 +1 次
     ⇒ **Δdcc = 真跑次数 = 核数** ⇔ **每个核都跑了新路（逐核 ok=1）**；
     有核走容量闸退回 ⇒ 这个数会**小于**核数。它**不可能为 0**（`nq <= QM <= NB` 恒成立，见下面反证）。
  ② `g_n_get`（UB 标量读）：新路每条查询多 `DD` 次 `raw.GetValue`
     ⇒ **Δget 必须逐元素 == m·DD**（这是**精确**等式，不含任何补齐）⇔ 每条查询都走了新路、分区无重叠无遗漏。
  ③ `g_n_dc`（GM→UB **元素**数）：新路每次 chunk 多 `nfy = ceil(nq*DD/align)*align`
     ⇒ 用驱动的分区式 `nq_c = M*(c+1)/bn - M*c/bn` **逐核**预测 `Σ ceil(...)`，要求**完全相等**。

反证「容量闸永不触发」：`nq = min(QM, 余量)`、`QM = GRID_QMAX = 512`、`NB ∈ {512, 2048, 4096}`
⇒ `nq*DD <= NB*DD`，且 `NB*DD` 恒为 16 的倍数（512·2/512·3/2048·2/2048·3/4096·2/4096·3 全部被 16 整除）
⇒ `nfy == nq*DD` 恰等 ⇒ `ybulk` 在网格臂上**恒为 true**。所以旧逐查询标量代码在新路里是**不可达但保留**的兜底，
不是"有时候会退回"。—— 若本脚本某一格出现 `Δdcc < 核数`，那就是真 bug，不是设计内的回退。

用法: python -B build/cb01/cliff/_v1593_inst.py
"""
import importlib.util
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_v1593_inst2')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

DUMP = r'''
// ---- [v1593 插桩] 进程结束时打印 shim 全局计数（main 之后跑，只进 stderr，不进内核语义）----
static struct __V1593Dump {
    ~__V1593Dump() {
        fprintf(stderr, "INSTY dc=%lld dcc=%lld get=%lld set=%lld vec=%lld bar=%lld\n",
                g_n_dc, g_n_dcc, g_n_get, g_n_set, g_n_vec, g_n_bar);
    }
} __v1593_dump2;
'''


def compose(pkg, tag):
    with open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    parts = ['// 自动生成，勿手改（build/cb01/cliff/_v1593_inst.py）  %s' % pkg,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1', core, drv, DUMP]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    print('  编译 OK: %s  (%d B TU)' % (tag, os.path.getsize(tu)))
    return exe


# 判题拓扑：c1/c2/c7/c8 = 20 核，c3/c4/c5/c6 = 40 核（`blockDim = min(AIV核数, m)` 再钳到 20 或 40）
# name                   n      m     d   k    r     dtype  ign  same  half  bn
CASES = [
    ('c1-like-m75-d3',       4097,    75, 3,  8,   6.0, 'f32', False, False, 400, 20),
    ('c1-like-n256-d3',       256,    75, 3,  8,   6.0, 'f32', False, False, 400, 20),
    ('c2-like-seg-d2',       1025,    20, 2, 16,   6.0, 'f32', False, False, 400, 20),
    ('c3-like-m1500-f16',   16384,  1500, 2, 64,  6.0, 'f16', False, False, 400, 40),
    ('c3-like-m512-f16',    16384,   512, 2, 64,  6.0, 'f16', False, False, 400, 40),
    ('c6-like-m600-f32',     4097,   600, 2, 32,  6.0, 'f32', False, False, 400, 40),
    ('c7-like-m75-f16-d3',  16384,    75, 3, 32,  6.0, 'f16', False, False, 400, 20),
    ('c8-like-f16-seg-d3',   1025,    20, 3,  8,  6.0, 'f16', False, False, 400, 20),
    ('r0-edge-m40-d2',       4097,    40, 2,  8,  0.0, 'f32', False, False, 400, 20),
    ('fullk-dense-d3',       1025,  1025, 3, 64, 100.0, 'f32', False, True,    4, 20),
    # ↓ ②③ 的**精确**档：`nq·DD` 恰是 32 B 整数倍 ⇒ `Δdc` 无补齐误差，可与 `m·DD` 逐元素对拍
    ('sum-nq-d2-m1280',      4097,  1280, 2,  8,  6.0, 'f32', False, False, 400, 40),
    ('sum-nq-d3-m1280',      4097,  1280, 3,  8,  6.0, 'f16', False, False, 400, 40),
    ('sum-nq-d2-m1600',      4097,  1600, 2,  8,  6.0, 'f32', False, False, 400, 20),
]


def stats(err):
    d = {}
    for ln in err.split('\n'):
        if ln.startswith('INSTY '):
            for it in ln[6:].split():
                k, v = it.split('=')
                d[k] = int(v)
    return d


def expect_dc(m, d, bn, align):
    """按驱动分区式逐核预测 Σ ceil(nq_c·DD / align)*align。"""
    s = 0
    for bid in range(bn):
        q0 = m * bid // bn
        q1 = m * (bid + 1) // bn
        nq = q1 - q0
        if nq <= 0:
            continue
        x = nq * d
        s += ((x + align - 1) // align) * align
    return s


def main():
    print('== v1593-ybulk（血统 v940-c2vec）插桩：新分支在判题形状上真跑了几次（bn = 判题机核数）==')
    exP = compose('v940-c2vec', 'P')
    exC = compose('v1593-ybulk', 'C')
    bad = 0
    print('')
    print('  %-20s %3s %3s %6s %6s %7s %7s %5s %5s %5s %5s %s'
          % ('case', 'bn', '核', 'Δdcc', 'C/核', 'Δget', 'm·DD', 'Δdc', '预测', 'Δvec', 'Δbar', '判'))
    for (name, n, m, d, k, r, dt, ign, same, half, bn) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        oP = os.path.join(OUTD, '%s.P.txt' % name)
        oC = os.path.join(OUTD, '%s.C.txt' % name)
        rP, eP = ab.run(exP, c, oP, bn)
        rC, eC = ab.run(exC, c, oC, bn)
        if rP is None or rC is None:
            print('  %-20s 运行失败 P=%s C=%s' % (name, (rP is None), (rC is None)))
            bad += 1
            continue
        sP, sC = stats(eP), stats(eC)
        cores = sum(1 for bid in range(bn) if (m * (bid + 1) // bn - m * bid // bn) > 0)
        ddcc = sC.get('dcc', 0) - sP.get('dcc', 0)
        dget = sC.get('get', 0) - sP.get('get', 0)
        ddc = sC.get('dc', 0) - sP.get('dc', 0)
        dvec = sC.get('vec', 0) - sP.get('vec', 0)
        dbar = sC.get('bar', 0) - sP.get('bar', 0)
        align = 16 if dt == 'f16' else 8
        pred = expect_dc(m, d, bn, align)
        fire = ddcc                                  # ① 每次 (核,chunk) 恰好 +1 次 DataCopy
        getok = (dget == m * d)                      # ② 精确：无补齐
        dcok = (ddc == pred)                         # ③ 精确：逐核预测
        # shim 的 `Cast` **不计入 `g_n_vec`**（L163–L193 的 `++g_n_vec` 列表里没有它，也没有独立的 cast 计数器）
        # ⇒ 两种 dtype 的 Δvec 都应为 0。fp16 那条 `Cast` 确实跑了，证据链是：
        # `Δdc` = 半平面 DMA 的元素数（只可能来自 `DataCopy(rawH, gyh[...])`）+ `Δget == m·DD`（读的是 `raw`，
        # 而 fp16 下 `raw` 只由 `Cast` 写）+ 29 条 `_suite_vec` 逐字节相同（`Cast` 没跑 ⇒ `raw` 是块循环残留 ⇒ 必错）。
        vecok = (dvec == 0)
        barok = (dbar == (0 if dt == 'f16' else cores))   # fp32 每核一道 `PIPE_ALL`；fp16 侧用 flag 不用屏障
        ok = (rP == rC) and fire == cores and getok and dcok and vecok and barok
        if not ok:
            bad += 1
        print('  %-20s %3d %3d %6d %6d %7d %7d %5d %5d %5d %5d %s%s'
              % (name, bn, cores, ddcc, fire, dget, m * d, ddc, pred, dvec, dbar,
                 'OK' if ok else 'BAD',
                 '' if ok else '  [fire%s get%s dc%s vec%s bar%s]'
                 % ('' if fire == cores else '!', '' if getok else '!',
                    '' if dcok else '!', '' if vecok else '!', '' if barok else '!')))
    print('')
    print('RESULT: %s   (%d 个用例不合格 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
