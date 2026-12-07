# -*- coding: utf-8 -*-
"""v1608-bd8c2 的唯一有效门禁：AGENTS §9 ⑳ 的「每核 ok / Σnq」台账 + 4 项模型预测。

为什么必须另写：`build/_golden_cmp.py|_suite_vec.py|_suite_cells.py|_suite_seg.py|_prefire_check.py`
五道门里 **op_host 出现次数 = 0**（已 grep 核过），全部只读 `op_kernel/radius.cpp`。
本包**只改 op_host**（内核 md5 与 v940 逐字节相同）⇒ 六门对本次改动是**结构性零覆盖**，
"六门全绿"只等于"内核没被我手滑"。真正有牙的是下面这张逐核表。
"""
import os, io, hashlib, math

ROOT = r'D:\cann_gcc_2026_mfg'
PAR, PKG = 'v940-c2vec', 'v1608-bd8c2'
OTE = r'D:\cann_gcc_2026_mfg\ops\radius'

AIV = 40          # 判题拓扑（AGENTS §4(b)：ms 三格 blockDim=40）。千域云是 48，结论不变。
QM  = 512         # GRID_QMAX：tile 粒度。nq > QM **不是失败**，由 `for (qbase=qs0; qbase<qs1; qbase+=QM)`
                  # 多转几圈消化（L1101）——那是它存在的理由，本脚本用 tiles 列显示它被转了几圈。
BETA = 0.0812     # t0(B) = 3.466 + 0.0812*B  （FACTS L6905）
T0A  = 3.466
PREP = 1.381
DISINT = {'c1': 0.888, 'c2': 0.591, 'c7': 0.888, 'c8': 0.591}
CQ     = {'c1': 0.3727, 'c2': 0.1780, 'c7': 0.4060, 'c8': 0.2360}
TBEST  = {'c1': 5.130, 'c2': 4.527, 'c7': 5.197, 'c8': 4.660}
BASE   = {'c1': 8.850, 'c2': 7.240, 'c7': 8.983, 'c8': 7.298}
# (m, n, k, wide_axis 由判据算；这里给 m/n/k 的判题机口径)
CELL   = {
    'c1': dict(m=75,     n=448,      k=32,  fp16=0, D=3),
    'c2': dict(m=20,     n=448,      k=32,  fp16=0, D=2),
    'c3': dict(m=1500,   n=16384,    k=64,  fp16=1, D=2),
    'c4': dict(m=1500,   n=16384,    k=64,  fp16=0, D=3),
    'c5': dict(m=5100,   n=57344,    k=64,  fp16=1, D=3),
    'c6': dict(m=52028,  n=4096,     k=16,  fp16=0, D=2),
    'c7': dict(m=75,     n=448,      k=32,  fp16=1, D=3),
    'c8': dict(m=20,     n=448,      k=32,  fp16=1, D=2),
}
LEN = 1.0 / math.log(1.5)
def score(t, tb): return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))
def t0(B):  return T0A + BETA * B
def T(c, B):
    R = -(-CELL[c]['m'] // B)
    return t0(B) + PREP + DISINT[c] + R * CQ[c]

def md5(p): return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()

# ---------- 0. 内核必须逐字节相同 ----------
print('=' * 96)
print('0. 内核字节级同一性（本包唯一"改动在 host"的硬前提）')
print('=' * 96)
for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    ma, mb = md5(os.path.join(OTE, PAR, rel)), md5(os.path.join(OTE, PKG, rel))
    print('  %-26s %s  %s' % (rel, mb, 'IDENTICAL' if ma == mb else '*** DIFF ***'))
    assert ma == mb, rel

# ---------- 1. host 谓词：wide_axis 与 cap ----------
def wide_axis(m, n, k): return (n >= 8192) or ((m > 0) and (m * k >= 65536))
def cap_old(m, n, k):
    wa = wide_axis(m, n, k); return (None if wa else 20), wa
def cap_new(m, n, k):
    wa = wide_axis(m, n, k); return (None if wa else (8 if (m > 0 and m <= 24) else 20)), wa

print('\n' + '=' * 96)
print('1. 生效面：host L148 谓词逐格核对（wide_axis==True ⇒ cap 两侧都是 block_dim ⇒ 字节级不变）')
print('=' * 96)
print('  %-4s %-7s %-7s %-9s %-10s %-9s %-9s %s' %
      ('格', 'm', 'n', 'm*k', 'wide_axis', 'cap(v940)', 'cap(v1608)', '结论'))
surface = []
for c in ('c1','c2','c3','c4','c5','c6','c7','c8'):
    d = CELL[c]; m, n, k = d['m'], d['n'], d['k']
    co, wa = cap_old(m, n, k); cn, _ = cap_new(m, n, k)
    if wa:
        verdict = 'wide_axis 分支，两侧同式 ⇒ 不变'
    elif co == cn:
        verdict = 'predicate 未命中 ⇒ 不变'
    else:
        verdict = '★ 变化  %d -> %d' % (co, cn); surface.append(c)
    print('  %-4s %-7d %-7d %-9d %-10s %-9s %-9s %s' %
          (c, m, n, m * k, str(wa), ('bd' if wa else co), ('bd' if wa else cn), verdict))
print('\n  ⇒ 实际生效面 = %s   （要求精确等于 {c2,c8}：%s）'
      % (surface, 'OK' if surface == ['c2', 'c8'] else '*** 不符 ***'))
assert surface == ['c2', 'c8']

# ---------- 2. AGENTS §9 ⑳ 逐核台账 ----------
print('\n' + '=' * 96)
print('2. AGENTS §9 ⑳ 逐核台账（真实拓扑：block_dim = min(AIV, m) 再被 cap 钳）')
print('=' * 96)
def ledger(m, bn):
    rows = []
    for bid in range(bn):
        q0, q1 = m * bid // bn, m * (bid + 1) // bn
        rows.append((bid, q0, q1, q1 - q0))
    return rows

ALL_OK = True
print('  判据（ok=1 三条件）：Σnq == m ∧ 无空核 ∧ bn <= m。')
print('  ⚠️ 不把 nq <= QM 当条件：tile 循环 L1101 专门消化 nq > QM。')
for c in ('c1','c2','c3','c4','c5','c6','c7','c8'):
    d = CELL[c]; m = d['m']
    bd = min(AIV, m)                       # host L112
    cn, wa = cap_new(d['m'], d['n'], d['k'])
    bn_final = min(bd, cn) if cn is not None else bd
    bn_final = max(1, bn_final)
    rows = ledger(m, bn_final)
    nz = [r for r in rows if r[3] >= 1]
    sig = sum(r[3] for r in rows)
    mx = max(r[3] for r in rows)
    ok = 1 if (sig == m and len(nz) == len(rows) and bn_final <= m) else 0
    ALL_OK &= (ok == 1)
    tag = '<== 本包生效' if c in ('c2','c8') else ''
    print('  %-3s m=%-6d bd=%-3d cap=%-4s bn=%-3d | 非空核 %2d/%-2d  Σnq=%-6d(=m? %-5s)  nq_max=%-5d tiles(最大)=%-2d  ok=%d  %s'
          % (c, m, bd, ('bd' if cn is None else cn), bn_final, len(nz), bn_final, sig, sig == m,
             mx, -(-mx // QM), ok, tag))
print('\n  全部 ok=1 且 Σnq==m :', 'PASS' if ALL_OK else '*** FAIL ***')
assert ALL_OK
print('\n  ── §9 ⑳ 的 bn=40 对 µs 四格结构上不可达 ──')
print('  host L112 `block_dim = min(num_cores_aiv, m)`；µs 四格 m = 75/20/75/20')
print('  ⇒ bd = 40/20/40/20，再被 cap 钳 ⇒ 真实拓扑 bn = 20/8/20/8。**40 在 m=20 上不可能出现**')
print('  ⇒ 上表给的就是真实拓扑；ms 三格（m ≥ 1500）才是 bn=40 的适用面，全部 ok=1、Σnq==m。')

print('\n  ── 关键两格的逐核分段（bn=8, m=20） ──')
rows = ledger(20, 8)
print('   bid      : ' + ' '.join('%3d' % r[0] for r in rows))
print('   [q0,q1)  : ' + ' '.join('%2d-%-2d' % (r[1], r[2]) for r in rows))
print('   nq       : ' + ' '.join('%3d' % r[3] for r in rows) + '   Σ=%d' % sum(r[3] for r in rows))
print('   ⇒ ⌈m/8⌉ = %d 条/核（最多），无空核，Σnq = %d = m  ⇒ B=8 真生效' % (-(-20 // 8), sum(r[3] for r in rows)))
# 与 bn=20 对照
r20 = ledger(20, 20)
print('   对照 bn=20: nq 恒 = %d/核，共 20 核' % r20[0][3])

# ---------- 3. 4 项模型预测（v940 口径）----------
print('\n' + '=' * 96)
print('3. 预测（4 项模型 T = t0(B) + prep + disint + ⌈m/B⌉·cq；ΔT 中 prep/disint 精确抵消）')
print('=' * 96)
print('  %-4s %-8s %-8s %-9s %-9s %-9s %-9s %-8s' %
      ('格', 'B=20 µs', 'B=8 µs', 'Δµs', '分(v940)', '分(v1608)', 'Δ分', '备注'))
dsum = 0.0
for c in ('c1','c2','c7','c8'):
    to = T(c, 20)
    active = c in ('c2', 'c8')          # c1/c7 的 cap 仍是 20 ⇒ 读数不变，Δ 恒为 0
    tn = T(c, 8) if active else to
    so, sn = score(to, TBEST[c]), score(tn, TBEST[c])
    dsum += sn - so
    note = '★ 生效  cap 20->8' if active else '不生效  cap 仍 20，Δ 恒 0'
    print('  %-4s %-8.3f %-8.3f %-9.3f %-9.2f %-9.2f %-9.2f %-8s'
          % (c, to, tn, tn - to, so, sn, sn - so, note))
print('  %-4s %-8s %-8s %-9s %-9s %-9s %-9.2f' % ('ΣΔ分', '', '', '', '', '', dsum))
print('  ⇒ **均分增量 = ΣΔ分 / 8 = %+.3f**（八格等权；ms 四格未动，Δ=0）' % (dsum / 8))
print('  ⇒ 均分 33.595（v940）-> %.3f' % (33.595 + dsum / 8))

print('\n  ── ΔT 的口径免疫性（这是本包最强的性质）──')
for c in ('c2', 'c8'):
    d = CELL[c]['m']
    dt = (t0(8) + PREP + DISINT[c] + (-(-d // 8)) * CQ[c]) - (t0(20) + PREP + DISINT[c] + (-(-d // 20)) * CQ[c])
    print('   %s: ΔT = [t0(8)-t0(20)] + [R8-R20]·cq = %.4f + %d×%.4f = %.4f µs'
          % (c, t0(8) - t0(20), -(-d // 8) - 1, CQ[c], dt))
print('   prep 与 disint 在 ΔT 中**逐项抵消**（同为每核常数，与 B 无关）')
print('   ⇒ 本条预测**不依赖 prep 口径之争**：v940 的 1.381 还是 v624 的 1.597，ΔT 都是 -0.618/-0.502')

# ---------- 4. 稳健性：B 的平台 ----------
print('\n' + '=' * 96)
print('4. 稳健性：B 在 [4,10] 是平台 ⇒ "离开 20" 比 "取到 8" 重要')
print('=' * 96)
print('  %-4s %s' % ('格', ' '.join('%7s' % ('B=%d' % b) for b in (20, 16, 13, 10, 8, 7, 5, 4, 3))))
for c in ('c2', 'c8'):
    ds = []
    for b in (20, 16, 13, 10, 8, 7, 5, 4, 3):
        ds.append(score(T(c, b), TBEST[c]) - score(T(c, 20), TBEST[c]))
    print('  %-4s %s' % (c, ' '.join('%+7.2f' % x for x in ds)))
print('  （读出：Δ分，相对 B=20）')
print('  ⇒ c2 在 [4,10] 全程 +5.0~+6.1；c8 在 [4,10] 全程 +2.9~+5.1；只有 B≤3 才翻负。')
print('  ⇒ 预登记判据因此写成「c2<6.9 ∧ c8<6.9」而不是「落在 6.622/6.796」：敏感的是离开 20。')
