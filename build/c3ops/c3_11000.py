# -*- coding: utf-8 -*-
"""c3 的 12 700 cycle/查询 逐桶对账（Tile4 真身，v2474-t4tab）。

口径（全部来自源码/判题读数，不引入新假设）：
  f      = 1.803 GHz                      （lead 复核；1.6 GHz 作废）
  t      = 60.930 us                      （v2474-t4tab 判题 c3）
  t0(40) = 12.357 us / prep = 1.381 us     （FACTS 22.9 / v623 / v1702）
  n=16540 m=346 D=2 k=32 fp16 !seg B=40    （ARM_MAP_1204 L128；k=32 由 L1295 kk>32 证）
  真身 = RadiusTile4Scan<2,true>
  qchunk = min(32, 2048//kk) = 32 ; nq/核 = 346/40 = 8.65 ⇒ 单段
  tbMax  = min(2, 4096//al) = 2            （L1499）
  lane 价 = 由 body 反解，不外加常数
"""
NB = 2048
n, m, kk = 16540, 346, 32
B = 40
F = 1.803e9
T_US = 60.930
T0_US = 12.357
PREP_US = 1.381

cyc = lambda us: us * 1e-6 * F
nq = m / B
nblk = (n + NB - 1) // NB
full = n // NB
tailv = n - full * NB
al_tail = ((tailv + 63) // 64) * 64
PST = kk * nblk
MST = ((4 * nblk + 31) & ~31)


# ---------------- 每个（查询,块）向量的 lane 数（源码逐条） ----------------
def chain_lanes(al, na):
    """RadiusChainBatch L116-135：L121-126 循环内 2*na 道 Adds(al) +
    L127 Mul(mcnt) + L129 Mul(mcnt) + L131 Add(mcnt) + L133 CompareScalar(mcnt) = 2*na+4 道。"""
    mcnt = na * al
    return 2 * al * na + 4 * mcnt, 2 * na + 4


def block_lanes(al, nvu):
    """L1457 Cast(raw,rawH,al*DD) + L1469/L1472 两道解交错 GatherMask(nvu*DD) + L1492/L1493 CastH(al)"""
    return al * 2 + 2 * (nvu * 2) + 2 * al, 5


def row_lanes():
    """L1623..L1634 段末整行装配 7 道：5xPST + 2xkk lane"""
    return 5 * PST + 2 * kk, 7


# ---------------- 每核 lane 汇总 -----------------
npair = 4                      # 每核每块 4 个满批（8 或 9 条查询都够 4 对）
psing = 26.0 / 40.0            # 26 核有第 9 条 ⇒ 每块半个单条批
tot = {}
tot['chain'] = (chain_lanes(NB, 2)[0] * npair + chain_lanes(NB, 1)[0] * psing) * full
tot['chain'] += chain_lanes(al_tail, 2)[0] * npair + chain_lanes(al_tail, 1)[0] * psing
tot['block'] = block_lanes(NB, NB)[0] * full + block_lanes(al_tail, tailv)[0]
tot['gm'] = (NB * full + tailv) * nq
tot['row'] = row_lanes()[0] * nq
tot['misc'] = 2040 + 512 + 256          # 表 8 道 Adds(2040 lane) + jm 清零 512 + 解交错掩码 2x128

body_cyc = cyc(T_US) - cyc(T0_US) - cyc(PREP_US)
lanes = sum(tot.values())
price = body_cyc / lanes

print('=== 形状 ===')
print('n=%d m=%d kk=%d nq/核=%.3f  nblk=%d  尾块 valid=%d al=%d  PST=%d MST=%d'
      % (n, m, kk, nq, nblk, tailv, al_tail, PST, MST))
print('body=%.0f cycle/核 = %.4f us/核   lane 总=%.0f/核   反解价=%.5f cycle/lane'
      % (body_cyc, body_cyc / F * 1e6, lanes, price))
print('全时 = %.0f cycle = t0 %.0f + prep %.0f + body %.0f'
      % (cyc(T_US), cyc(T0_US), cyc(PREP_US), body_cyc))
print()

print('=== 四桶 + 摊销（每查询 cycle，分母 8.65）===')
rows = [
    ('A 距离链 6 道（fp16，2 查询合批）', tot['chain']),
    ('B 每(查询,块) 压实 GatherMask x%d' % nblk, tot['gm']),
    ('C 块级 Cast+解交错+fp16 转换 x%d' % nblk, tot['block']),
    ('D 段末整行装配 7 道', tot['row']),
    ('E 表/jm/解交错掩码（每核一次）', tot['misc']),
]
acc = 0
for name, L in rows:
    cq = L * price / nq
    acc += cq
    print('  %-34s lane=%-9.0f  %7.0f cyc/查询  %5.1f%% of body' % (name, L, cq, L / lanes * 100))
t0q = cyc(T0_US + PREP_US) / nq
print('  %-34s                        %7.0f cyc/查询  %5.1f%% of 12 700'
      % ('F t0(40)+prep 摊销', t0q, t0q / (cyc(T_US) / nq) * 100))
print('  %-34s                        %7.0f   (恒等式校验)' % ('合计', acc + t0q))
print()

# ---------------- 1 317 cycle/块 是什么 ----------------
L_block, _ = block_lanes(NB, NB)
print('=== 1 317 cycle/块 的鉴定 ===')
print('块级 lane = %d  = Cast(4096) + 2xGatherMask(4096) + 2xCastH(2048)' % L_block)
for p in (0.0767, 0.0804, 0.0801):
    print('  %d lane x %.4f = %7.1f cycle/块 -> x9 块 = %6.0f/核 = %5.0f/查询 = %.1f%% of 12 700'
          % (L_block, p, L_block * p, L_block * p * 9, L_block * p * 9 / nq, L_block * p * 9 / nq / (cyc(T_US) / nq) * 100))
print('  1 317 x 9 = %d/核 = %.0f/查询 = %.1f%% of 12 700 （lead 拿 11 853 直接比 12 700 是 core 比 query）'
      % (1317 * 9, 1317 * 9 / nq, 1317 * 9 / nq / (cyc(T_US) / nq) * 100))
print()

# ---------------- 8.65 vs c6 的 380.8 ----------------
print('=== 8.65 查询/核 这一件事值多少 ===')
tax = cyc(T0_US + PREP_US) / nq
for nqc, tag in ((nq, 'c3'), (380.8, 'c6')):
    print('  %s: %.1f 查询/核 -> 摊销税 %.0f cycle/查询 (占 12 700 的 %.1f%%)'
          % (tag, nqc, cyc(T0_US + PREP_US) / nqc, cyc(T0_US + PREP_US) / nqc / (cyc(T_US) / nq) * 100))
print('  => 若 c3 有 c6 的 380.8 查询/核：60.930 -> %.2f us（就是机身本身）'
      % (body_cyc / F * 1e6))
print()

# ---------------- tbest 拆 ----------------
print('=== tbest 30.554 拆 ===')
tb_body = cyc(30.554) - cyc(T0_US + PREP_US)
pts = n * nq
print('  tbest body = %.0f cycle/核 = %.0f cycle/查询' % (tb_body, tb_body / nq))
print('  每核点数x查询 = n*nq = %.0f ; tbest 每点查询 lane 预算 = %.2f (我们 %.2f)'
      % (pts, tb_body / price / pts, tot['chain'] / pts))
for ops in (3, 4, 5, 6):
    print('    %d 道/点查询 x %.0f lane x %.5f = %.0f cycle/核 = %.2f us body = %.2f us 全时'
          % (ops, pts, price, ops * pts * price, ops * pts * price / F * 1e6,
             (ops * pts * price + cyc(T0_US + PREP_US)) / F * 1e6))
print()

# ==================== 第二部分：两种物理与可判决的那一刀 ====================
import math


def score(t, tb=30.554):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))


# ---- 三参数模型（全用仓库独立实测常数，不带自由参数）：op 73/143 + lane 0.0353 ----
C_IND, C_DEP, C_LANE = 73.0, 143.0, 0.0353


def opc(lanes_, dep):
    return (C_DEP if dep else C_IND) + lanes_ * C_LANE


def chain_cost(al, na):
    """一批的 cycle：2*na 道 Adds(独立) + 2 道 Mul(独立) + Add(依赖) + Cmp(依赖)"""
    mcnt = na * al
    return 2 * na * opc(al, False) + 2 * opc(mcnt, False) + opc(mcnt, True) + opc(mcnt, True)


NQ9, NQ8 = 26, 14      # m=346, B=40 ⇒ 26 核 9 条、14 核 8 条（26*9+14*8=346）


def chain_block(nq_i, na):
    """一块的（cycle, 道数）；nq_i 条查询按 na 封顶合批"""
    full, rem = nq_i // na, nq_i % na
    c = full * chain_cost(NB, na)
    o = full * (2 * na + 4)
    if rem:
        c += chain_cost(NB, rem)
        o += 2 * rem + 4
    return c, o


def wavg(fn, na):
    return (NQ9 * fn(9, na) + NQ8 * fn(8, na)) / 40.0


chain_ops_pb = wavg(lambda q, a: chain_block(q, a)[1], 2)
gm_ops_pb = nq                    # 每(查询,块) 1 道
blk_ops = 5
row_ops = 7 * nq
misc_ops = 11
ops_core = chain_ops_pb * nblk + gm_ops_pb * nblk + blk_ops * nblk + row_ops + misc_ops
p_op = body_cyc / ops_core
print('=== 道数账（每核，按 26/14 核加权）===')
print('  链 %.1f 道/块 x%d = %.0f ; 压实 %.2f x%d = %.0f ; 块级 %d x%d = %d ; 段末 %.0f ; 表 %d'
      % (chain_ops_pb, nblk, chain_ops_pb * nblk, gm_ops_pb, nblk, gm_ops_pb * nblk,
         blk_ops, nblk, blk_ops * nblk, row_ops, misc_ops))
print('  合计 %.0f 道 ; body %.0f cycle => %.1f cycle/道  (仓库实测：依赖链 op 143 / 独立 op 73 / 紧凑循环 lane 0.0353)'
      % (ops_core, body_cyc, p_op))
print('  => 两种物理同解：R1 %.0f lane x %.5f ; R2 %.0f 道 x %.1f' % (lanes, price, ops_core, p_op))
print()

c_model = (wavg(lambda q, a: chain_block(q, a)[0], 2) * nblk
           + 81 * opc(NB, False) + 45 * opc(NB * 1.78, False)
           + 61 * opc(PST, False) + 11 * C_IND)
print('=== 三参数模型闭合（无自由参数）===')
print('  链 %.0f/块 x9 + 压实 81x%.0f + 块级 45x%.0f + 段末 61x%.0f + 表 11x%.0f = %.0f cycle/核'
      % (wavg(lambda q, a: chain_block(q, a)[0], 2), opc(NB, False), opc(NB * 1.78, False),
         opc(PST, False), C_IND, c_model))
print('  实测 body %.0f ⇒ 残差 %+.1f%%  (<=10%% 才算解释，不再是单位换算)'
      % (body_cyc, (c_model / body_cyc - 1) * 100))
print()

for tag, na in (('P0  tbMax=1（负实验，输出逐位不变）', 1), ('P1  tbMax=3（fp16 档）', 3)):
    d_all = (wavg(lambda q, a: chain_block(q, a)[1], na) - chain_ops_pb) * nblk
    d_ops = (wavg(lambda q, a: chain_block(q, a)[0], na)
             - wavg(lambda q, a: chain_block(q, a)[0], 2)) * nblk
    print('=== %s ===' % tag)
    print('  链 %.1f -> %.1f 道/块 ; 道数 %+.1f/核' %
          (chain_ops_pb, wavg(lambda q, a: chain_block(q, a)[1], na), d_all))
    for mm, dt in (('M1 纯道数 %.1f/道（错：lane 仍要付）' % p_op, d_all * p_op),
                   ('M2 只减 op 开销 73/道', d_all * C_IND),
                   ('M3 三参数模型 73/143+0.0353', d_ops),
                   ('R1 纯 lane 模型（lane 与 na 无关）', 0.0)):
        t = T_US + dt / F * 1e6
        print('    %-38s %+8.0f cycle/核 => %6.2f us (%+5.1f%%) 分 %.2f 均分 %+.2f'
              % (mm, dt, t, (t / T_US - 1) * 100, score(t), (score(t) - score(T_US)) / 8))
    print()

print('=== na 上限（UB 账，188 KB = %d B；现状 ubEnd=108352 wEnd=182336 余 10176）===' % (188 * 1024))
ubEnd0, wEnd0 = 108352, 182336
for na in (3, 4, 5, 8):
    sel = (na - 2) * NB * 4
    mk4 = ((na * NB + 7) // 8 + 63) // 64 * 64 - 576
    dd = max(0, na * NB * 4 - 16384) * 2      # d2b/ttb float —— 只有 fp32 链才用
    hh = max(0, na * NB * 2 - 16384)          # d2h/tth half —— 现 4*NBu 已够 na<=4
    bill16 = sel + mk4 + hh
    bill32 = sel + mk4 + dd + hh
    nbb = int(math.ceil(9.0 / na))            # 9 条查询按 na 封顶需要几批
    print('  na=%d: oSEL +%-6d oMK4 +%-4d (d2h/tth +%-5d d2b/ttb +%-6d) => fp16 账 +%-6d wEnd %-7d %-4s'
          ' | fp32 账 +%-6d wEnd %-7d %-4s | 批数 %d => 链道数/块 %d'
          % (na, sel, mk4, hh, dd, bill16, wEnd0 + bill16,
             'ok' if wEnd0 + bill16 <= 188 * 1024 else 'FAIL',
             bill32, wEnd0 + bill32, 'ok' if wEnd0 + bill32 <= 188 * 1024 else 'FAIL',
             nbb, 6 * nbb))
print('  （qchunk 32->24 可回收 %d B；c3 的 nq=8.65 <= 24 => 不分段）'
      % ((32 - 24) * PST * 4 + (32 - 24) * (MST >> 2) * 4))
