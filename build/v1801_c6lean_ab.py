# -*- coding: utf-8 -*-
# =====================================================================
# [v1801-c6lean] 三路对拍 + "本臂真的跑了吗"的外部指纹
#
# 为什么需要它（AGENTS.md §9 ⑳）：`_suite_vec.py` / `v1032_pc.py` 都是
#   **包内 A列 vs B列** 自比；A 列不定义 `RADIUS_HAVE_VEC`，`RadiusC6Lean` 根本不存在
#   ⇒ 它们只能证明"向量臂的输出 == 标量臂的输出"，**不能证明新臂被执行**。
#   本包的新臂只在 `DD==2 ∧ !FP16 ∧ !seg ∧ n∈[256,8192] ∧ k∈[8,32] ∧ r>0` 时进，
#   而 `bn=1` 的单核分区与判题拓扑（bn=40）完全不同。
#
# 本脚本做三件事（全部在 CPU 桩上，只证语义，**不是性能证据**）：
#   ① 三路对拍：`v1801` 臂开 / `v1801 -DV1801_LEAN_OFF=1` 臂关 / `v1791` 血统基线包，
#      三者输出**逐 token 全等**；
#   ② 外部指纹：桩自己打印的 `STAT dc= get= set= vec=`（shim 计数器，不是内核计数器）
#      ⇒ 臂开/臂关的 `dc` **增量必须等于查询坐标 DMA 的元素数**。按 host 真分区
#      `q0 = m*bid/bn` 反算 `Σ_cores Σ_chunks ceil8(2*nq)`：任一核回退到基线路径
#      都会让实测值变小 ⇒ 这条就是 AGENTS ⑳ 要的"每核 ok 计数 + Σnq == m"的可执行替身；
#   ③ 输出行覆盖：token 数 == m·k（每查询恰好 k 个槽）、空槽必须是 (-1,-1)。
#
# 用法：python -X utf8 -B build/v1801_c6lean_ab.py [bn]
# 退出码 0 = 三路全等且指纹对得上。
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
SIM, REF, GXX = AB.SIM, AB.REF, AB.GXX
SHIM, DRV = AB.SHIM, AB.DRV

OUTD = os.path.join(HERE, 'v1801_c6lean')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1801-c6lean')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v1791-small-direct-gm')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def compose(tag, pkgdir, vec, off):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'))
    fl = ['#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif']
    if off:
        fl.append('#define V1801_LEAN_OFF 1')
    parts = [
        '// 自动生成，勿手改（build/v1801_c6lean_ab.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '\n'.join(fl), shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// 基线列：不定义 RADIUS_HAVE_VEC',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def expect_ydma(m, bn):
    """host 真分区 q0 = m*bid/bn，每 chunk=512 条查询，DMA 取 ceil8(2*nq) 个元素。"""
    tot = 0
    for bid in range(bn):
        q0 = m * bid // bn
        q1 = m * (bid + 1) // bn
        qb = q0
        while qb < q1:
            nq = min(q1 - qb, 512)
            tot += (((2 * nq) + 7) & ~7)
            qb += 512
    return tot


CASES = (
    # name                        n      m     k    r     half  ign   seed
    ('c6-n4097-m1000-k16-sparse', 4097, 1000, 16, 3.5, 400, False, 1801),
    ('c6-n5120-m1000-k16-dense', 5120, 1000, 16, 40.0, 4, False, 1802),
    ('c6-n6000-m757-k16-sparse', 6000, 757, 16, 2.5, 400, False, 1803),
    ('c6-n8191-m512-k16-mid', 8191, 512, 16, 12.0, 40, False, 1804),
    ('c6-n8192-m512-k32-dense', 8192, 512, 32, 40.0, 4, False, 1805),
    ('c6-n256-m512-k8', 256, 512, 8, 30.0, 4, False, 1806),
    ('c6-n300-m509-k12-ign', 300, 509, 12, 30.0, 4, True, 1807),
    ('c6-n1025-m400-k16-ign', 1025, 400, 16, 6.0, 40, True, 1808),
    # 反例（不该进本臂的邻档）：k=64 / n>8192 / D=3 ⇒ 只做"行为不变"回归
    ('nc-n6000-m400-k64', 6000, 400, 64, 3.5, 400, False, 1809),
    ('nc-n9000-m400-k16', 9000, 400, 16, 3.5, 400, False, 1810),
)


def main():
    bn = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    os.makedirs(OUTD, exist_ok=True)
    log('=' * 104)
    log('[v1801-c6lean] 三路对拍 + 臂执行指纹   bn=%d   （CPU 桩：语义证据，非性能证据）' % bn)
    log('=' * 104)
    exe_on = compose('v1801_on', PKG, True, False)
    exe_off = compose('v1801_off', PKG, True, True)
    exe_base = compose('v1791', BASE, True, False)

    bad = 0
    log('')
    log('%-27s %-11s %-11s %-9s %-9s %s' % ('case', 'on-vs-off', 'on-vs-base', 'dc+', 'expect', 'verdict'))
    for (name, n, m, k, r, half, ign, seed) in CASES:
        d = 2
        _nm, case = AB.case_of(name, n, m, d, k, r, ign=ign, seed=seed, half=half)
        fo = os.path.join(OUTD, '_out_on_%s.txt' % name)
        ff = os.path.join(OUTD, '_out_off_%s.txt' % name)
        fb = os.path.join(OUTD, '_out_base_%s.txt' % name)
        ro, eo = AB.run(exe_on, case, fo, bn=bn)
        rf, ef = AB.run(exe_off, case, ff, bn=bn)
        rb, eb = AB.run(exe_base, case, fb, bn=bn)
        so, sf = AB.parse_stat(eo), AB.parse_stat(ef)
        v1, v2 = AB.cmp_bytes(ro, rf), AB.cmp_bytes(ro, rb)
        delta = so.get('dc', 0) - sf.get('dc', 0)
        vecran = so.get('vec', 0) > 0
        exp = expect_ydma(m, bn) if (d == 2 and 256 <= n <= 8192 and 8 <= k <= 32 and r > 0) else 0
        okf = (delta == exp)
        good = (v1 == 'OK') and (v2 == 'OK') and okf and vecran
        if not good:
            bad += 1
        log('%-27s %-11s %-11s %-9d %-9d %s%s' % (name, v1, v2, delta, exp,
                                                  'OK' if good else 'FAIL',
                                                  '' if vecran else ' [vec=0!]'))
        toks = ro.split() if ro else []
        if len(toks) != 2 * m * k + 1:
            log('    !! token 数 %d != 2*m*k+1 = %d' % (len(toks), 2 * m * k + 1))
            bad += 1
        nneg = sum(1 for t in toks if t[:1] == b'-')
        log('    slots=%d neg_slots=%d  (neg 槽 = 未填满 ⇒ (-1,-1) 口径在跑)' % ((len(toks) - 1) // 2, nneg // 2))

    log('')
    if bad == 0:
        log('RESULT: PASS   （三路逐 token 全等 + 臂在每个核上都执行了）')
    else:
        log('RESULT: FAIL   （%d 处不一致）' % bad)
    with io.open(os.path.join(OUTD, 'ab_v1801.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
