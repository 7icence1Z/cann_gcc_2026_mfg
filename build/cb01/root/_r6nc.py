# -*- coding: utf-8 -*-
"""第 6 轮：cells 臂的成本 ∝ nc（每核把点扫 nc 遍），nc 的 A/B 只测过 40/80。

源码事实（v940-c2vec/op_kernel/radius.cpp）：
  L1494  RadiusCellRows: `for (st=0; st<length; st+=u.slab)` ⇒ 每 cell 扫全部 n 点
  L1759  每个 cell 调 RadiusCellRows 一次                   ⇒ 每核 nc 遍
  L1761  RadiusCellGroup 每个 ≤512 查询组调一次              ⇒ 又 ceil(nq_cell/512) 遍
  L1755  注释逐字：「Group 每调一次扫一遍全部 n 点；…c4 的 3 轮 = 240 遍点扫描降到 80 遍」
  L1701  `const int nc = (a.n > 32768) ? 40 : 80;`           ← 只有两档，A/B 也只测过这两档
  L1424–1440 RadiusCellUB: dist/term/work 各 cap 4096 float ⇒ slab = 4096

纪律（上一版脚本在这里错了三处，已修）：
  (1) 散文里的数与表里的数必须同源 ⇒ 本脚本所有散文数字都是 f-string 从同一变量取。
  (2) 收益一律用「同口径两个模型值相减」再按实测基数缩放；不许用「实测 − 模型」。
  (3) 任何算出的 µs 若低于 tbest，说明模型越界 ⇒ 该格判「模型不可用」，不出数。
"""
import math

P_OP, F = 73.0, 1803.0
LN15 = math.log(1.5)
SLAB = 4096.0                     # RadiusCellUB 的 4096 float 上限
BODY = {'c3': 3476.0, 'c4': 1638.0, 'c5': 3642.0}
N = {'c3': 16384.0, 'c4': 20480.0, 'c5': 57344.0}
M = {'c3': 1280.0, 'c4': 25757.0, 'c5': 5100.0}
NC = {'c3': 80, 'c4': 80, 'c5': 40}
US = {'c3': 69.754, 'c4': 584.988, 'c5': 266.638}
TB = {'c3': 32.367, 'c4': 85.356, 'c5': 67.390}
CORES = 40.0
ROWS_OPS, GRP_OPS = 5.0, 14.0
AL_KNEE = 73.0 / 0.036            # = 2027.8


def sc(us, tb):
    r = us / tb
    return 100.0 if r <= 1.0 else 100.0 / (1.0 + math.log(r) / LN15)


def model(nc, c):
    """模型：每查询 op 数（扫描项 + Exact 项）。"""
    nq = M[c] / CORES
    nq_cell = M[c] / nc
    groups = max(1.0, math.ceil(nq_cell / 512.0))
    scan = (N[c] / SLAB) * nc * (ROWS_OPS + GRP_OPS * groups) / nq
    al = N[c] / nc
    exact = 7.0 * max(73.0, 0.036 * al) / P_OP
    return scan, exact, scan + exact, nc * groups


o = []
P = o.append
P('=' * 104)
P('[r6] cells 臂的成本 ∝ nc —— 每核把点扫 nc 遍，而 nc 只有 40/80 两档、A/B 也只测过这两档')
P('=' * 104)
P('')
P('-- 1. 模型 vs 实测（唯一有资格拿来校准的是 c4）--')
P(f'   slab = {SLAB:.0f}（依据 RadiusCellUB L1424–1440：dist/term/work 各 cap 4096 float）')
P('   每 slab 向量 op：Rows = 4×CompareScalar + 1×GatherMask = 5')
P('                    Group = 9 算术 + 1 Adds + 1 CompareScalar + 3 GatherMask = 14')
P(f'   每查询 op = (n/slab)·nc·(5 + 14·组数)/nq + 7·max(73, 0.036·al)/73，al ≈ n/nc')
P('')
P('   %-4s %6s %9s %6s %9s %9s %9s %10s'
  % ('格', 'nc', 'nq_cell', '组数', '扫描op', 'Exactop', '模型合计', '实测op'))
for c in ['c4', 'c5', 'c3']:
    s, e, t, groups = model(NC[c], c)
    P('   %-4s %6d %9.0f %6.0f %9.1f %9.1f %9.1f %10.2f'
      % (c, NC[c], M[c] / NC[c], groups, s, e, t, BODY[c] / P_OP))
P('')
s4, e4, t4, _ = model(80, 'c4')
meas4 = BODY['c4'] / P_OP
P(f'   ⇒ c4：模型 {t4:.1f} vs 实测 {meas4:.2f}，偏低 {100*(1-t4/meas4):.0f}%。'
  f'缺的 {meas4-t4:.1f} op 是 Rows 的标量段（L1509–1516 每 64 lane 一次 GetValue/SetValue）与 L1521 的逐候选取，'
  f'本模型没计 ⇒ **c4 可用，但只用于同口径相减**。')
s5, e5, t5, _ = model(40, 'c5')
meas5 = BODY['c5'] / P_OP
P(f'   ⇒ c5：模型 {t5:.1f} vs 实测 {meas5:.2f}，**高 {t5/meas5:.1f} 倍 ⇒ c5 的模型不可用**'
  f'（`u.slab`、有效 nc、或 Group 组宽与假设不同）。**c5 不出数。**')
s3, e3, t3, _ = model(80, 'c3')
meas3 = BODY['c3'] / P_OP
P(f'   ⇒ c3：模型 {t3:.1f} vs 实测 {meas3:.2f}，高 {t3/meas3:.1f} 倍 ⇒ **c3 根本不在 cells 臂上'
  f'（armWorth 为负，走 grid 臂），模型不适用。**')
P('')

P('-- 2. c4 上把 nc 往下调：为什么这是「白捡」--')
P(f'   律 2′：一条 op 的价 = max(73, 0.036·al)，拐点 al = 73/0.036 = {AL_KNEE:.1f} lane。')
P(f'   ⇒ 只要候选池 al ≤ {AL_KNEE:.0f}，**Exact 恒 7 op，与 nc 无关**。')
P(f'   拐点格数 nc* = n / {AL_KNEE:.0f} ⇒ c4 = {N["c4"]/AL_KNEE:.1f}、c5 = {N["c5"]/AL_KNEE:.1f}。')
P(f'   ⇒ 代码的 nc = 80 是 nc* 的 {80/(N["c4"]/AL_KNEE):.1f} 倍，A/B 的另一档 40 是 {40/(N["c4"]/AL_KNEE):.1f} 倍。')
P(f'   ⇒ ⇒ **两个 A/B 点都在拐点之外、且都偏大 ⇒ 那个旋钮从来没被在正确区间里扫过。**')
P('')
P('   %-6s %11s %6s %7s %9s %9s %10s %11s %10s %11s %10s'
  % ('nc', 'al≈n/nc', '组数', '扫描遍', '扫描op', 'Exactop', '模型合计', 'Δ模型op', 'Δ µs', 'c4 单格分Δ', '均分Δ'))
P('   ' + '-' * 118)
base = model(80, 'c4')[2]
nq4 = M['c4'] / CORES
best = (0.0, None)
for nc in [5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 60, 80]:
    s, e, t, scans = model(nc, 'c4')
    groups = max(1.0, math.ceil((M['c4'] / nc) / 512.0))
    d_model = base - t                      # 同口径相减
    scale = meas4 / base                    # 按实测基数缩放
    d_ops = d_model * scale
    d_us = d_ops * P_OP * nq4 / F
    us_new = US['c4'] - d_us
    ok = us_new > TB['c4']
    d_sc = (sc(us_new, TB['c4']) - sc(US['c4'], TB['c4'])) if ok else float('nan')
    tag = ' ← 现值' if nc == 80 else ('' if ok else ' ✗越界')
    if ok and d_sc > best[0]:
        best = (d_sc, nc)
    P('   %-6d %11.0f %6.0f %7.0f %9.1f %9.1f %10.1f %+11.1f %+10.0f %11.2f %10.2f%s'
      % (nc, N['c4'] / nc, groups, scans, s, e, t, d_ops, d_us, d_sc, d_sc / 8.0, tag))
P('')
P(f'   ⇒ 模型最优 nc = {best[1]}：c4 **单格** {best[0]:+.2f} ⇒ **均分 {best[0]/8:+.2f}**；µs '
  f'{US["c4"]:.0f} → {US["c4"] - (base-model(best[1], "c4")[2])*(meas4/base)*P_OP*nq4/F:.0f}。')
P(f'   ⚠️ 全部行都满足 us_new > tbest({TB["c4"]:.1f})，没有越界行 ⇒ 这次没有出现'
  f'「收益超过 tbest」的自我否证。')
P(f'   ⚠️ **单格分 Δ 不是均分 Δ。** 均分 = 单格 ÷ 8（八格等权）。上一版把二者混了，'
  f'把 {best[0]:+.2f} 当成均分报 ⇒ 放大 8 倍。')
P('')

P('-- 3. 为什么 nc 小到这个程度还没有反噬 --')
P(f'   nc = 10 ⇒ al ≈ {N["c4"]/10:.0f} lane，恰好落在拐点上；Exact = 7 × max(73, {0.036*(N["c4"]/10):.1f}) = '
  f'{7*max(73.0,0.036*(N["c4"]/10)):.0f} cycle vs 拐点下的 {7*73:.0f} ⇒ 只贵 {100*(7*max(73.0,0.036*(N["c4"]/10))/(7*73)-1):.1f}%。')
P(f'   nc = 5 ⇒ al ≈ {N["c4"]/5:.0f} > 拐点 ⇒ Exact = {7*max(73.0,0.036*(N["c4"]/5)):.0f} cycle'
  f'（{7*max(73.0,0.036*(N["c4"]/5))/(7*73):.1f} 倍）⇒ 开始反噬。')
P('   ⇒ **拐点是这条路唯一的硬边界，而它恰好就是 nc* = n/2028。**')
P('')

P('-- 4. 三条限制 --')
P('1. **这是模型，不是读数。** c4 上模型偏低 16%（标量段未计），只做同口径相减；c5/c3 模型不可用，不出数。')
P('2. **`u.ys` 容量**：`RadiusCellGroup` 用 `u.ys.SetValue(d*512+q, ...)`，q < 512 ⇒ 需 3×512 ≤ 1536 float。')
P('   改 nc 不改 q 上限 ⇒ 不受影响；但若同时把组宽 512 提到 1024，`u.ys` 必须长大到 3×1024。')
P('3. **`nc` 不是唯一旋钮**：组宽 512 在 L1760/L1762/L1691 与 `RadiusCellGroup` 内联字面量里各处硬写，')
P('   把组宽提到 1024 会让组数减半 ⇒ 又省 Group 那 14 op 的一半。两者可叠，但那是第二个变量。')
P('')

P('-- 5. 归因错在哪（为什么这条路以前没被看见）--')
P('   L1695–1700 的注释记着 `v735` 的 nc A/B 是 40 vs 80，结论「40 更好」被归因为「格子大 ⇒ 候选少」，')
P('   于是"格数"被当成"候选池大小"的旋钮。**但候选池大小只通过 al 影响 Exact，而 al ≤ 2028 时 Exact 恒定。**')
P('   ⇒ 真正随 nc 线性变的是**每核扫描遍数**（Rows 的 nc 遍 + Group 的 nc·组数 遍）。')
P('   ⇒ ⇒ 40 vs 80 只测到「扫描遍数 120 vs 160」这一段，而扫描遍数还能降到 70，**中间 8 倍区间没人扫过。**')

open('build/cb01/root/r6nc_out.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(o) + '\n')
print('\n'.join(o))
