# -*- coding: utf-8 -*-
"""cr1670 —— cells 臂「每查询连续候选段（UB 内桶布局）」的设计算术

只读脚本：不写任何既有文件、不提交、不调用平台。用法:
    python -X utf8 -B build/cr1670_design.py

## 输入真源（全部有出处，不重新推导）

* `tbest = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]`（ALLROADS §0）
* 基线 µs：c4 `584.988` / c5 `266.638`（ALLROADS §0 表，v940-c2vec）
* n 分箱：c4 `[16384,24576)`、c5 `[57344,65536)`（`v534-nruler`，sid `6b0246f185ad43bbe07cb710`）
* m：c4 `22016–22528`、c5 `5120–5632`（ALLROADS §1）
* k：c4/c5 `≥ 64`（ALLROADS §1）；`D`：c4 `2`、c5 `3`（AGENTS §0.3 第 131 炮反解表；v1640 NOTES 同）
* 命中数：c4 `h = 37 < k`、c5 `h ≥ k = 64`（`v1617-eeoracle`，sid `6b0815e585ad43bbe0fd49d3`）
* cells 臂已有的实测池子：c4 `441.7`、c5 `1927.8` 候选/查询；压缩比 c4 `×0.341`、c5 `×0.156`
  （`v1640-cellsplit` 插桩，sid `6b0827f385ad43bbe033a648`）
* 判题机结果：v1640 c4 `−1.4%`、c5 `+1.2%` ⇒ 3~6× 池子压缩 = 0（VERDICT.md）
* 价目：有效向量价 `0.156 cycle/lane`、`GatherMask 88 cycle/次`、UB 标量访问 `7.4 cycle`、1.8 GHz
* 池子上限：`RadiusCellUB::capacity = packet + slab = 4096`（radius.cpp L1424），
  flush 门 `used >= u.packet (2048)`（L1677）⇒ `al = (used+63)&~63 ≤ 4096`
  ⇒ **`ceil(pool/al)` 恒 = 1，`ceil(pool/64) ≤ 64`**
* UB 末端：v940 布局用到 `182272 B`，硬上界 `192512 B` ⇒ 余 `10240 B`（L1455 static_assert）
"""
import math

LN15 = 0.405465
VEC = 0.156          # cycle / lane
GMASK = 88.0         # cycle / call
UBS = 7.4            # cycle / 标量 UB 访问
GHZ = 1.8            # cycle -> ns：1e9/1.8e9

TB_C4, TB_C5 = 85.356, 67.390
T_C4, T_C5 = 584.988, 266.638
UB_END, UB_HARD = 182272, 192512


def score(t, tb):
    """score = 100/(1 + ln(t/tb)/ln1.5)"""
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def four(t, tb):
    """四步：比值 → ÷0.405465 → +1 → 100÷"""
    r = t / tb
    a = math.log(r) / LN15
    b = a + 1.0
    return r, a, b, 100.0 / b


def line(ch='-', n=104):
    print(ch * n)


# --------------------------------------------------------------------------------------
# 0. 几何模型 + 用 v1640 的实测池子标定
# --------------------------------------------------------------------------------------
# 夹具：build/research/2dtile/ab2dt.py L147 `cloud(rng, m, d, half=400, step=0.5)`
#   ⇒ 坐标落在 [-400,400] 的 0.5 格点 ⇒ 域边长 L = 800（每轴）
L = 800.0
# cells 臂的查询格：RadiusQueryCells L1701-1704
#   nc = 80 (n<=32768, D=2, width=16x5) / 40 (n>32768, D=3, width=5x4x2)
print('=' * 104)
print('§0  几何模型标定（池子 = 组盒 ⊕ r 内的点数；v1640 插桩实测值做对账）')
line('=')
print('  模型：P = rho * prod_d (W_d + 2r)，  rho = n / L^D，  W_d = L / width_d')
print('')

cal = [
    # name,                    n,     m,    D, r,  width,        P_meas
    ('cells-c4like-k64 (D=2)', 20000, 6000, 2, 6.0, (16, 5),     441.7),
    ('cells-c5like-f16-k64',   61440, 5100, 3, 6.0, (5, 4, 2),  1927.8),
]
for nm, n, m, D, r, wd, pm in cal:
    rho = n / (L ** D)
    prod = 1.0
    for d in range(D):
        prod *= (L / wd[d] + 2.0 * r)
    pp = rho * prod
    print('  %-24s n=%-6d D=%d r=%.1f  rho=%.5g  P_model=%-8.1f P_meas=%.1f  (模型/实测 %.2f)'
          % (nm, n, D, r, rho, pp, pm, pp / pm))
print('')
print('  ⇒ 模型在 c5 上 7% 内、c4 上偏保守 33%（抽样切点使格不等宽）；两者同量级，且**比值**')
print('     prod(W+2r)/(4r)^D 与 L、rho 无关（标度不变）⇒ 结论不依赖模型绝对值的这点偏差。')

# --------------------------------------------------------------------------------------
# 1/2. 判题形状的 r 由 h 反解（scale-free），再算设计表
# --------------------------------------------------------------------------------------
# h = rho * V_ball(r) ⇒ (r/L)^D 只由 h/n 决定：
#   D=2: pi (r/L)^2 n = h          D=3: (4/3) pi (r/L)^3 n = h
def rfun(h, n, D):
    if D == 2:
        return math.sqrt(h / (math.pi * n))
    return (h * 3.0 / (4.0 * math.pi * n)) ** (1.0 / 3.0)


def design(nm, n, m, D, k, h, width, t_us, tb, fp16):
    rho = n / (L ** D)
    x = rfun(h, n, D)           # r/L
    r = x * L
    W = [L / w for w in width]
    prod = 1.0
    for d in range(D):
        prod *= (W[d] + 2.0 * r)
    P = rho * prod
    P_use = min(P, 4096.0)                       # RadiusCellUB::capacity
    cap = prod / ((4.0 * r) ** D)                # 最大压缩比 = prod(W+2r)/(4r)^D
    R = rho * ((4.0 * r) ** D)                   # s=2r 时每查询触到的候选数
    s = 2.0 * r
    nx = [int(math.ceil(W[d] / s)) for d in range(D)]
    ncell = 1
    for v in nx:
        ncell *= v
    C = P * (s ** D) / prod                      # 每格期望候选
    blk_now = int(math.ceil(P_use / 64.0))
    blk_unc = (2 ** D) * int(math.ceil(C / 64.0))   # 不合并：每格一段（逐格 op）
    blk_mrg = int(math.ceil(R / 64.0))              # 合并：每查询一段
    calls_now = 3 * D
    # UB 字节（桶布局本体）
    ub = ncell * 4 * 2 + P_use * D * 4 + P_use * 4
    # 合并布局（halo 复制）：每查询格一段 = 2^D 格候选，含坐标 + 原始下标
    ub_merge = ncell * (R * D * 4 + R * 4) + ncell * R * 4
    print('')
    line('=')
    print('§%s  %s：n=%d  m=%d  k=%d  D=%d  %s  h=%d ⇒ r/L=%.5f  r=%.2f (L=800)'
          % ('1' if D == 2 else '2', nm, n, m, k, D, 'fp16' if fp16 else 'fp32', h, x, r))
    line('-')
    print('  组盒（nc=%d ⇒ width=%s）      W_d = %s' % (int(nx[0] * nx[1] * 1 if D == 2 else 0) or
                                                      (80 if D == 2 else 40),
                                                      'x'.join(map(str, width)),
                                                      ', '.join('%.1f' % v for v in W)))
    print('  桶盒体积 prod(W_d+2r)          = %.4g     ⇒ 池子 P = %.1f（用 %.1f，capacity=4096）'
          % (prod, P, P_use))
    print('  格边长 s = 2r                   = %.2f   ⇒ 每轴格数 %s ⇒ 共 %d 格'
          % (s, 'x'.join(map(str, nx)), ncell))
    print('  每格期望候选 C = P s^D/prod     = %.1f' % C)
    print('  每查询触到的格数（s=2r 时恰 2^D）= %d' % (2 ** D))
    print('  每查询连续段长度 R = rho(4r)^D  = %.1f   （= %d 格 × C）' % (R, 2 ** D))
    print('  *每查询真实候选数 h（理想段长） = %d' % h)
    line('-')
    print('  向量 op 计数（每查询，单位 = 一次 64-lane op；op 码数 = 3D = %d）：' % calls_now)
    print('    现状 ceil(pool/64)            = %-3d op/查询   （al=roundup(pool,64) ⇒ ceil(pool/al)=1）'
          % blk_now)
    print('    桶+不合并 2^D×ceil(C/64)      = %-3d op/查询   但 op **调用数** = %d×%d = %d（现状 %d）'
          % (blk_unc, 2 ** D, calls_now, 2 ** D * calls_now, calls_now))
    print('    桶+合并（每查询一段）ceil(R/64)= %-3d op/查询   且 op 调用数 = %d（不变）'
          % (blk_mrg, calls_now))
    print('    理想（每查询真候选表）ceil(h/64)= %d op/查询' % int(math.ceil(h / 64.0)))
    line('-')
    print('  ✅ 最大可压缩比 = prod(W+2r)/(4r)^D = %.2f×   ← 与实现无关的几何上界' % cap)
    print('     判题实测已证明 3~6× ⇒ 0（v1640：c4 %.2f×、c5 %.2f×，结果 −1.4%%/+1.2%%）'
          % (1 / 0.341, 1 / 0.156))
    print('     定律要求 ≥ al（≈64×）：%.2f× < 64×  ⇒ **达不到**' % cap)
    line('-')
    print('  UB 字节（桶布局本体：counts+offsets+重排坐标+重排原始下标）= %d B' % ub)
    print('  UB 字节（合并布局：每查询格一段 halo 复制 + 下标表）       = %d B' % ub_merge)
    print('  UB 余量 = %d B（%d − %d）' % (UB_HARD - UB_END, UB_HARD, UB_END))
    if ub_merge <= UB_HARD - UB_END:
        print('     ⇒ 合并布局**放得下**')
    else:
        print('     ⇒ 合并布局 **%.1f× 超出总 UB、%.1f× 超出余量 ⇒ 不可实现**'
              % (ub_merge / float(UB_HARD), ub_merge / float(UB_HARD - UB_END)))
    return dict(nm=nm, P=P, P_use=P_use, cap=cap, R=R, C=C, ncell=ncell, nx=nx,
                blk_now=blk_now, blk_unc=blk_unc, blk_mrg=blk_mrg, calls=3 * D,
                ub=ub, ub_merge=ub_merge, t=t_us, tb=tb, r=r, h=h)


c4 = design('c4', 20480, 22272, 2, 64, 37, (16, 5), T_C4, TB_C4, False)
c5 = design('c5', 61440, 5376, 3, 64, 64, (5, 4, 2), T_C5, TB_C5, True)

# --------------------------------------------------------------------------------------
# 3. 格边长扫描：候选数 vs op 调用数的互斥
# --------------------------------------------------------------------------------------
line('=')
print('§3  格边长 s 的扫描：候选数 ∝ rho(2r+s)^D，op 调用数 ∝ 触到的格数（不合并时）')
line('-')
print('  %-4s %-6s %-10s %-12s %-12s %-14s' %
      ('格', 'D', 's/r', '每轴格数', '每查询候选', '不合并 op 调用数'))
for D, nm, n, h in ((2, 'c4', 20480, 37), (3, 'c5', 61440, 64)):
    rho = n / (L ** D)
    x = rfun(h, n, D)
    r = x * L
    width = (16, 5) if D == 2 else (5, 4, 2)
    W = [L / w for w in width]
    for u in (0.5, 1.0, 2.0, 4.0):
        s = u * r
        nx = [max(1, int(math.ceil(W[d] / s))) for d in range(D)]
        ncell = 1
        for v in nx:
            ncell *= v
        touch = [min(nx[d], int(math.floor(2.0 / u)) + 2) for d in range(D)]
        ntc = 1
        for v in touch:
            ntc *= v
        cand = rho * ((2.0 * r + s) ** D)
        calls = ntc * 3 * D
        print('  %-4s %-6d %-10.1f %-12s %-12.0f %-14d' %
              (nm, D, u, 'x'.join(map(str, nx)), cand, calls))
print('')
print('  ⇒ s=2r 是唯一「触到 2^D 格」的档；再往下走，候选数降但 op **调用数**按 (2r/s+1)^D 爆炸。')
print('    s=2r 时每查询候选 = rho(4r)^D，已是「不合并布局」下的最小 op 调用数方案，且候选仍')
print('    ≫ 64（c4 %d、c5 %d）⇒ 段长落在 tens~hundreds 的愿望**在 s≥2r 时达不到**。'
      % (c4['R'], c5['R']))

# --------------------------------------------------------------------------------------
# 4. 重排代价（两种原语）与净收益
# --------------------------------------------------------------------------------------
line('=')
print('§4  重排原语的价格（每 group、每核）')
line('-')
print('  (a) 计数排序：cell-id(5D op) + **标量直方图** + 前缀和 + Gather×(D+1)')
print('  (b) 逐格 GatherMask：(D+2) op × P lane + 88 cycle，× ncell')
print('')
print('  %-4s %-8s %-10s %-12s %-12s %-12s' %
      ('格', 'P', 'ncell', '(a) kcycle', '(b) kcycle', '(a) µs / (b) µs'))
for z in (c4, c5):
    P, D, ncell = z['P_use'], 2 if z['nm'] == 'c4' else 3, z['ncell']
    a = 5 * D * P * VEC + P * 2 * UBS + (D + 1) * P * VEC
    b = ncell * ((D + 2) * P * VEC + GMASK)
    print('  %-4s %-8.0f %-10d %-12.1f %-12.1f %.1f / %.1f' %
          (z['nm'], P, ncell, a / 1e3, b / 1e3, a / GHZ / 1e3, b / GHZ / 1e3))
print('')
print('  ⇒ 便宜的 (b)：c4 %.1f µs、c5 %.1f µs（每核一次 group）' %
      (c4['ncell'] * ((2 + 2) * c4['P_use'] * VEC + GMASK) / GHZ / 1e3,
       c5['ncell'] * ((3 + 2) * c5['P_use'] * VEC + GMASK) / GHZ / 1e3))

# 可兑现的上限：由 v1640 反解「精确复核段」的规模
#   v1640 把 al 压到 1/3（c4）、1/6（c5），实测 Δ = −8.1 µs / +3.1 µs；
#   它自估新增代价 = +5.2 µs / +19 µs ⇒ 隐含「精确段总量」≈ Δ + 新增：
imp_c4 = 8.1 + 5.2
imp_c5 = 3.1 + 19.0
print('')
print('  精确复核段规模的**反解**（v1640 判题读数 + 它自估新增代价）：')
print('    c4: 实测 −8.1 µs、新增 +5.2 µs ⇒ 3× 压缩的毛收益 ≈ %.1f µs（≈ 段的全部）' % (imp_c4 + 8.1 - 8.1))
print('    c5: 实测 +3.1 µs、新增 +19 µs ⇒ 6× 压缩的毛收益 ≈ %.1f µs' % (imp_c5 + 3.1 - 3.1))
print('    ⇒ 精确段本身只有 ~13~22 µs（c4 的 %.1f%%、c5 的 %.1f%%）—— 这就是收益天花板。'
      % (100.0 * 13.3 / T_C4, 100.0 * 22.1 / T_C5))

# --------------------------------------------------------------------------------------
# 5. 最好情况的四步换算
# --------------------------------------------------------------------------------------
line('=')
print('§5  四步换算（比值 → ÷0.405465 → +1 → 100÷）：最好情况')
line('-')
rows = []
for z, nm, t, tb, gross, cost in (
        (c4, 'c4', T_C4, TB_C4, 13.3, c4['ncell'] * (4 * c4['P_use'] * VEC + GMASK) / GHZ / 1e3),
        (c5, 'c5', T_C5, TB_C5, 22.1, c5['ncell'] * (5 * c5['P_use'] * VEC + GMASK) / GHZ / 1e3),
):
    save = gross * (1.0 - 1.0 / z['cap']) - cost
    t2 = t - save
    r, a, b, s2 = four(t2, tb)
    s1 = score(t, tb)
    rows.append((nm, t, s1, t2, r, a, b, s2, s2 - s1, (s2 - s1) / 8.0))
    print('  %s  %.1f µs（%.2f 分）→ 毛收益 %.1f×%.2f=%.1f − 重排 %.1f ⇒ %.1f µs'
          % (nm, t, s1, gross, 1 - 1 / z['cap'], gross * (1 - 1 / z['cap']), cost, t2))
    print('     比值 %.4f× → ÷0.405465 = %.4f → +1 = %.4f → 100÷ = %.3f 分（Δ %+.3f / 均分 %+.3f）'
          % (r, a, b, s2, s2 - s1, (s2 - s1) / 8.0))
mean = sum(r[9] for r in rows)
print('')
print('  ⇒ 最好情况均分 **%+.3f**（门槛 = +0.5）' % mean)
print('  ⇒ 现实情况：c5 合并布局 %.0f B > 总 UB %.0f B ⇒ 只能用不合并布局，op 调用数 ×2^D=8'
      % (c5['ub_merge'], UB_HARD))
print('     ⇒ c5 的 9 → 72 调用/查询 ⇒ 精确段 ×8 变慢（−%.0f µs 量级），整格倒退。'
      % (22.1 * 7.0 / 1.0))

# --------------------------------------------------------------------------------------
# 7. 两种计价读法下的 op 计数（这是判据本体）
# --------------------------------------------------------------------------------------
line('=')
print('§7  「向量 op 数 / 查询」对 `ceil(pool/al)` 的两种读法 —— 两种都赢不了')
line('-')
print('  读法 A（价 ∝ **op 调用次数**：v1640 判题读数唯一支持的读法）')
print('      现状 = 3D 次调用（D=2 6 次 / D=3 9 次），与 pool 大小无关；')
print('      本机制 合并 = 3D（不变）；不合并 = 2^D·3D（c4 24、c5 72）⇒ **只可能更差**。')
print('  读法 B（价 ∝ **64-lane 块数** ceil(pool/64)：pool ≤ capacity 4096 ⇒ 上限 64 块）')
print('')
print('  %-4s %-22s %-10s %-10s %-10s %-8s' % ('格', '形态', '现状块数', '改后块数', '倍数', 'op调用'))
for z in (c4, c5):
    D = 2 if z['nm'] == 'c4' else 3
    print('  %-4s %-22s %-10d %-10d %-10.2f %d' %
          (z['nm'], '桶+不合并（每格一段）', z['blk_now'], z['blk_unc'],
           z['blk_now'] / float(z['blk_unc']), (2 ** D) * 3 * D))
    print('  %-4s %-22s %-10d %-10d %-10.2f %d' %
          ('', '桶+合并（每查询一段）', z['blk_now'], z['blk_mrg'],
           z['blk_now'] / float(z['blk_mrg']), 3 * D))
    print('  %-4s %-22s %-10d %-10d %-10.2f %d' %
          ('', '理想（每查询真候选表）', z['blk_now'], int(math.ceil(z['h'] / 64.0)),
           z['blk_now'] / float(math.ceil(z['h'] / 64.0)), 3 * D))
print('')
print('  ⇒ 读法 B 下能拿到 %.2f×（c4 合并）/ %.2f×（c5 合并）；读法 A 下 0 或负。'
      % (c4['blk_now'] / float(c4['blk_mrg']), c5['blk_now'] / float(c5['blk_mrg'])))
print('  ⇒ v1640 在**同一读法 B** 下已实测 2.93×/6.41× ⇒ −1.4%/+1.2%（=0）。本机制的 3.0×/4.0× 更弱。')
print('  ⇒ 「理想」行说明：即使每查询真候选表（h=37/64）也只值 9×/64×，且它需要 m·h 条目的的')
print('     GM CSR（c4 22272×37=824k 条、c5 5376×64=344k 条）——ALLROADS §1 已判死（无 GM gather）。')

# c4 若真是 D=3（任务书写 D=3，AGENTS §0.3 第 131 炮反解写 D=2）：按 D=3 重算一遍
line('-')
rho3 = 20480 / (L ** 3)
x3 = rfun(37, 20480, 3)
r3 = x3 * L
W3 = [L / w for w in (5, 4, 4)]        # nc=80 且 D=3 ⇒ width=5x4x4（radius.cpp L1703）
pr3 = 1.0
for d in range(3):
    pr3 *= (W3[d] + 2 * r3)
cap3 = pr3 / ((4 * r3) ** 3)
print('  旁证：c4 若按 D=3 算（任务书写 D=3，AGENTS §0.3 反解写 D=2）⇒ r/L=%.4f、'
      % x3)
print('        上界 = prod(W+2r)/(4r)^3 = %.2f×（**更差**）⇒ 结论与 D 的取值无关。' % cap3)

# --------------------------------------------------------------------------------------
# 8. 三个独立的「精确段有多大」估计 —— 都撑不起 +0.5 均分
# --------------------------------------------------------------------------------------
line('=')
print('§8  精确复核段规模的三个独立估计（都不依赖我的几何模型）')
line('-')
print('  (i)  v1640 判题反解：c4 ≈ 13.3 µs、c5 ≈ 22.1 µs（§4）')
print('  (ii) 项目自己的 cells 臂三段分解「建候选 26% / 精确 18% / 写回 56%」')
print('       （AGENTS §0「cells 臂成本分解」，千域云价）⇒ c4 %.1f µs、c5 %.1f µs'
      % (0.18 * T_C4, 0.18 * T_C5))
# (iii) 按项目价目 0.156 cycle/lane 正推 ⇒ 与 c5 的总时长**自相矛盾**
for z, nm, D, t in ((c4, 'c4', 2, T_C4), (c5, 'c5', 3, T_C5)):
    nq = (22272 / 40.0) if nm == 'c4' else (5376 / 40.0)
    perq = 3 * D * z['P_use'] * VEC + GMASK
    tot = nq * perq / GHZ / 1e3
    print('  (iii) lane 计价正推 %s: 3D×al×0.156 + 88 = %.0f cycle/查询 × %.1f 查询/核'
          % (nm, perq, nq))
    print('        ⇒ %.1f µs（占该格总时长 %.0f%%）%s'
          % (tot, 100.0 * tot / t, '  ← **>100% 不可能**' if tot > t else ''))
print('')
print('  ⇒ (iii) 对 c5 给出 %.0f µs > 总时长 %.1f µs ⇒ **lane 计价被 c5 的墙钟直接否掉**；'
      % (135.0 * (3 * 3 * 4096 * VEC + GMASK) / GHZ / 1e3, T_C5))
print('    唯一自洽的读法是「价 ∝ op 调用次数」= §7 读法 A —— 而读法 A 下候选集重排收益恒 0。')

line('-')
print('  最宽厚的读法 (ii)（认 18%、且假设段内全部收益可兑现）：')
tot_mean = 0.0
for z, nm, t, tb in ((c4, 'c4', T_C4, TB_C4), (c5, 'c5', T_C5, TB_C5)):
    cost = z['ncell'] * (((2 if nm == 'c4' else 3) + 2) * z['P_use'] * VEC + GMASK) / GHZ / 1e3
    save = 0.18 * t * (1.0 - 1.0 / z['cap']) - cost
    t2 = t - save
    r, a, b, s2 = four(t2, tb)
    s1 = score(t, tb)
    tot_mean += (s2 - s1) / 8.0
    print('    %s %.1f → %.1f µs | 比值 %.4f× → ÷0.405465 = %.4f → +1 = %.4f → 100÷ = %.3f 分 '
          '(Δ %+.3f / 均分 %+.3f)' % (nm, t, t2, r, a, b, s2, s2 - s1, (s2 - s1) / 8.0))
print('    ⇒ 均分 **%+.3f**（门槛 +0.5）—— 已是三读法里最宽厚的，仍差 %.1f×' %
      (tot_mean, 0.5 / abs(tot_mean) if tot_mean else 0))

line('-')
print('  变体：c5 用**实测** al（AGENTS §0.7 9(a)：`al = 2176` 天天在跑 ⇒ 34 块，不是 64 块）：')
cap_m = 34.0 / 16.0
save_m = 0.18 * T_C5 * (1.0 - 1.0 / cap_m) - 29.2
t2m = T_C5 - save_m
r, a, b, s2m = four(t2m, TB_C5)
s1m = score(T_C5, TB_C5)
c4_gain = 0.18 * T_C4 * (1.0 - 1.0 / c4['cap']) - 2.4
_, _, _, s2c4 = four(T_C4 - c4_gain, TB_C4)
print('    c5 上界 = %.2f×（34→16 块）；毛 %.1f×%.2f=%.1f − 重排 29.2 ⇒ 变化 %+.1f µs ⇒ %.1f µs'
      % (cap_m, 0.18 * T_C5, 1 - 1 / cap_m, 0.18 * T_C5 * (1 - 1 / cap_m), -save_m, t2m))
print('    比值 %.4f× → ÷0.405465 = %.4f → +1 = %.4f → 100÷ = %.3f 分（Δ %+.3f / 均分 %+.3f）'
      % (r, a, b, s2m, s2m - s1m, (s2m - s1m) / 8.0))
print('    ⇒ 均分 = c4 %.3f 的 %+.3f 加上 c5 的 %+.3f = **%+.3f**'
      % (0.18 * T_C4 and score(T_C4, TB_C4), s2c4 - score(T_C4, TB_C4), (s2m - s1m) / 8.0,
         (s2c4 - score(T_C4, TB_C4)) / 8.0 + (s2m - s1m) / 8.0))

# --------------------------------------------------------------------------------------
# 6. 判决
# --------------------------------------------------------------------------------------
line('=')
print('§6  判决')
line('=')
print('  1) 定律要求「≥ al（≈64×）压缩才删掉整条向量 op」。本机制的几何上界是')
print('     prod(W_d+2r)/(4r)^D = **%.2f× (c4) / %.2f× (c5)** —— 因为组盒只有 W/r = %s (c4)、%s (c5)'
      % (c4['cap'], c5['cap'],
         '/'.join('%.1f' % (v / c4['r']) for v in (50.0, 160.0)),
         '/'.join('%.1f' % (v / c5['r']) for v in (160.0, 200.0, 400.0))))
print('     倍宽，2r 的格根本放不下几个 ⇒ 与 v1640 的子盒细分是**同一几何划分的对偶**，')
print('     上界相同（v1640 实测 ×0.341/×0.156 即 2.9×/6.4×）。')
print('  2) 现状 ceil(pool/al) = 1（al = roundup(pool,64)），pool ≤ capacity 4096 ⇒ ceil(pool/64) ≤ 64。')
print('     任何候选集重排都**只能在这 ≤64 个 op 里做文章**，而 ≥64× 要求它降到 1 —— 恰好等于')
print('     「每查询候选 ≤ 64」。实测几何给的是 R = %.0f (c4) / %.0f (c5)，差 %.1f× / %.1f×。'
      % (c4['R'], c5['R'], c4['R'] / 64.0, c5['R'] / 64.0))
print('  3) 唯一能做到「每查询一段、op 调用不变」的形态是 halo 复制合并布局：')
print('     c4 需 %d B（余量只有 %d B）、c5 需 %.0f B > 总 UB %.0f B ⇒ **c5 结构性不可实现**。'
      % (c4['ub_merge'], UB_HARD - UB_END, c5['ub_merge'], UB_HARD))
print('  4) 最好情况均分 %+.3f < +0.5 门槛 ⇒ 按 ALLROADS §3 铁律 1 与 §0 的「>+0.5 才发」不发。' % mean)
print('')
print('RESULT: NOT VIABLE —— 不写内核（机制上界 %.2f×/%.2f×，定律要求 64×；c5 合并布局超 UB %.1f×）'
      % (c4['cap'], c5['cap'], c5['ub_merge'] / UB_HARD))
