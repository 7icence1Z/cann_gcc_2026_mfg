# -*- coding: utf-8 -*-
# [v2544-c4forge] cells 臂本地覆盖（c4 形态 · bn=40）+ 变异体自证
#
# 为什么需要这个脚本（而不是只跑那两道门）：
#   `RadiusRunRange` 的进臂闸（`radius.cpp:3522`）是
#       armWorth = n*(0.156 - 6/128) - 1400 - n*128/m > 0   且  bx==1 && by==1
#   ⇒ 本地两道门里**没有任何一条用例**能进 cells 臂：
#       门1 最大 n=24576（bigpool / csr-c4-n24k），但 m=33 / 1280：
#           24576*0.109 - 1400 - 24576*128/1280 = 2679 - 1400 - 2458 = **-1179 < 0**
#       门2 最大 n=8192、m=75：893 - 1400 - 13981 < 0
#   ⇒ 「门绿」对 `RadiusCellExactFast` 的行落盘尾**零覆盖**（AGENTS.md 政策 20 的同一个坑）。
#
#   **踩过的坑（2026-12-05）**：第一版用 r=6.0（门1/门2 的稀疏档）拉 cells 臂，5 条用例全 PASS，
#   但**变异体也 PASS** —— 因为 `RadiusCellGroup:2179` 的收尾快路还卡着
#       `fastOk && cleanSinglePass`
#   （L2106 `kk<=64 && (kk&7)==0 && o0/o1 32 B 对齐`；L2143 中途 flush 过就 `cleanSinglePass=false`）。
#   r=6.0 让池溢出 4096 ⇒ 中途 flush ⇒ **走 `RadiusCellExact`（我不改的那条）**，
#   我改的 `RadiusCellExactFast` 一次没跑。判题 c4（h≈37、池≈500）**不溢出** ⇒ 快路是活的。
#   ⇒ 本脚本改用**稀疏 r**（池 ≤ 2048、且命中 ≥ 1），让快路真跑；用**变异体**（对调 o0/o1 源）自证。
#
# 用法: python -X utf8 -B build/v2544_cells.py [包名] [--bn=40]
import importlib.util
import io
import os
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUTD = os.path.join(HERE, 'v2544_cells')
os.makedirs(OUTD, exist_ok=True)

_spec = importlib.util.spec_from_file_location(
    'rs2202', os.path.join(HERE, 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)          # 只取它的 build_exe / cmp_gold / SHIM 拼装，不跑 main
ab = rs.ab
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
# **必须**把 rs.OUTD 也搬到本脚本私有目录：`build/v2202_suite/_out/` 是多 agent 共享的，
# 别的 agent 跑完 run_suite.py 会把它整空（非 --keep 时的清理）⇒ 我们的 exe 会在半路被删掉
# （2026-12-05 实测：第 4 个用例 `FileNotFoundError [WinError 2]`，前 3 例已绿）。
rs.OUTD = OUTD
# 注：`o0` 的 64 B 对齐**不用我操心** —— `run_suite.DRVFIX` 已经把驱动改成
#   `o0 += (((64 - (u & 63)) & 63) >> 3)` 并把哨兵/dump 都换成按 `o0` 取，
#   注释写明"真机 GM 基址恒对齐；CSR 臂的门 `o0&63==0`"。⇒ 本机走的就是对齐后的那条。

# name, n, m, d, k, r, dtype, ign, same, half
#   r 要稀疏到「每个 cell 的候选池 ≤ 2048（= u.packet）且命中 ≥ 1」才进 `RadiusCellExactFast`：
#   袋域点数密度 ≈ n，池 ≈ n × (格宽+2r)×(格高+2r)，命中 ≈ n × πr²。
#   n=20000（armWorth 需要 n≥12845）、m=4000 ⇒ armWorth = 2180 - 1400 - 640 = +140 > 0。
CASES = [
    ('cells-sp-r002',  20000, 4000, 2, 64, 0.02, 'f32', 0, False, 400),   # 池≈460 命中≈25（最贴判题 c4）
    ('cells-sp-r005',  20000, 4000, 2, 64, 0.05, 'f32', 0, False, 400),   # 池≈900 命中≈157（顶满 K）
    ('cells-sp-r010',  20000, 4000, 2, 64, 0.10, 'f32', 0, False, 400),   # 池≈1950（逼近 2048 边）
    ('cells-sp-k32',   20000, 4000, 2, 32, 0.02, 'f32', 0, False, 400),   # 窄行 256 B
    ('cells-sp-k10',   20000, 4000, 2, 10, 0.02, 'f32', 0, False, 400),   # kk%8!=0 ⇒ fastOk 假 ⇒ 走基线路径
    ('cells-sp-d3',    20000, 4000, 3, 64, 0.02, 'f32', 0, False, 400),   # DD=3
]

MUT_FAST_OLD = """                DataCopy(g0, u.o0tie[qq * kk], (uint32_t)kk);
                DataCopy(g1, u.o1tie[qq * kk], (uint32_t)kk);"""
MUT_FAST_NEW = """                DataCopy(g0, u.o1tie[qq * kk], (uint32_t)kk);
                DataCopy(g1, u.o0tie[qq * kk], (uint32_t)kk);"""

# ---- 探针 B：`RadiusCellExact`（逐查询精确路的收尾 flush，L1913）对调 o0/o1 源 ----
MUT_FLUSH_OLD = """                DataCopyPad(g0, u.o0tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
                DataCopyPad(g1, u.o1tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});"""
MUT_FLUSH_NEW = """                DataCopyPad(g0, u.o1tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
                DataCopyPad(g1, u.o0tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});"""

# ---- 探针 A：`RadiusCellGroup` 的候选掩码（L2130）掐死 ⇒ 池恒空、每行全 -1 ----
#      这一条**与精确路无关**，只要 cells 臂真进过就必炸 ⇒ 回答"臂到底跑没跑"。
MUT_ARM_OLD = """        Adds(u.work,u.serial,(float)st,al);
        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);"""
MUT_ARM_NEW = """        Adds(u.work,u.serial,(float)st,al);
        CompareScalar(u.mask,u.dist,(float)(a.r2 * 0.0f),CMPMODE::LE,al);"""

MUTS = [
    ('A-arm',   MUT_ARM_OLD,   MUT_ARM_NEW,   'CellGroup 掩码掐死（证明 cells 臂进过）'),
    ('B-flush', MUT_FLUSH_OLD, MUT_FLUSH_NEW, 'RadiusCellExact 收尾 flush（逐查询路）'),
    ('C-fast',  MUT_FAST_OLD,  MUT_FAST_NEW,  'RadiusCellExactFast 收尾写（本包改的那条）'),
]


def case_of(spec):
    name, n, m, d, k, r, dt, ign, same, hf = spec
    return ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      same=same, bx=1, by=1, half=hf)[1]


def one(exe, pkg, spec, bn, tag):
    name = spec[0]
    c = case_of(spec)
    out = os.path.join(OUTD, '%s_%s_%s_b%d.txt' % (pkg, name, tag, bn))
    t0 = time.monotonic()
    raw, err = ab.run(exe, c, out, bn)
    if raw is None:
        return False, 'CRASH ' + (err or '')[-160:], time.monotonic() - t0
    ok, msg, det = rs.cmp_gold(raw, c)
    return ok, (msg + (('  ' + det) if det else '')), time.monotonic() - t0


def main(argv):
    pkg = argv[1] if len(argv) > 1 and not argv[1].startswith('-') else 'v2544-c4forge'
    bn = 40
    for a in argv[1:]:
        if a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
    print('=' * 112)
    print('[v2544_cells] %s —— cells 臂 c4 形态（n=20000 m=4000）· bn=%d · 朴素全量扫 golden' % (pkg, bn))
    print('  进臂依据: armWorth = 20000*0.109 - 1400 - 20000*128/4000 = +140 > 0')
    print('  快路依据: fastOk(k<=64, k%8==0, o0/o1 32B 对齐) && cleanSinglePass(池不溢出 4096)')
    print('=' * 112)

    bad = 0
    exe, dt = rs.build_exe(pkg, tag='_cells')
    print('编译: OK %.2f s  (%s)' % (dt, os.path.basename(exe)))
    clean = {}
    for spec in CASES:
        ok, msg, rd = one(exe, pkg, spec, bn, 'clean')
        clean[spec[0]] = ok
        bad += 0 if ok else 1
        print('  %-16s b%-2d %-5s %s  %5.0f ms' % (spec[0], bn, 'PASS' if ok else 'FAIL', msg[:80], rd * 1e3))

    # ---- 变异体阶梯：每条单独编译、只跑最贴判题的那条用例（cells-sp-r002）----
    #      目的不是"证明包对"，而是**证明哪条路在本机真执行**：
    #      A 炸 ⇒ cells 臂进过；B 炸 ⇒ 走逐查询 `RadiusCellExact`；C 炸 ⇒ 走收尾快路（本包改的那条）。
    _orig = ab.SIM.extract_core
    verdict = {}
    for tag, old, new, why in MUTS:
        def _mut(path, _o=old, _n=new, _tag=tag):
            t = _orig(path)
            assert t.count(_o) == 1, '%s 变异锚点命中 %d 次' % (_tag, t.count(_o))
            return t.replace(_o, _n)

        ab.SIM.extract_core = _mut
        try:
            exe_m, dtm = rs.build_exe(pkg, tag='_cells_mut_' + tag.split('-')[0])
        finally:
            ab.SIM.extract_core = _orig
        ok, msg, rd = one(exe_m, pkg, CASES[0], bn, 'mut')
        verdict[tag] = caught = (not ok)
        print('  变异体 %-7s 编译 %.1f s  跑 %-14s → %s   (%s)' % (
            tag, dtm, CASES[0][0], '被抓 (该路真执行)' if caught else '**没被抓 (该路没执行)**', why))
    print('-' * 112)
    if not verdict.get('A-arm'):
        bad += 1
        print('  ⇒ 连 A 都没被抓 ⇒ cells 臂在本机根本没进 ⇒ 本次覆盖无效（先查 armWorth / RadiusQueryCells 前闸）')
    elif not verdict.get('C-fast'):
        bad += 1
        print('  ⇒ 臂进了、但走的是逐查询 `RadiusCellExact`（B=%s）⇒ 本包改的收尾快路在本机没被执行' % verdict.get('B-flush'))
    else:
        print('  ⇒ 收尾快路真执行且变异被抓 ⇒ 本包改的那条 DataCopy 在 cells 臂上被覆盖')

    print('-' * 112)
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
