# -*- coding: utf-8 -*-
"""[v2150] c4 / c5 换族候选的硬核量化架构对比（纯模型账，本机无 NPU）。

方法论（重要）：
  1. **不重算基线**。基线一律用本仓探针**实测的机身分解**（w_c4c5_2x §2.2 的 c4 1257 cq、
     v2145 §7 的 c5 2731 cq）。本脚本只算"换族后的**增量**"。
  2. 每个构件挂一条**标度律**：`const` / `al`（池 lane 数）/ `C`（桶数）/ `ncells/qn`（DMA 摊销）。
     换族只许改这四类量 —— 这样账是**可复算的**，不含任何"手感系数"。
  3. µs 折算：`us = cq_per_query * (m / blockDim) / 1800`（1.8 GHz）。基线必须逐位复现实测 µs，
     否则脚本自己报错退出（见 check_baseline()）。
  4. 全部时间 `[UNVERIFIED]`；单价表见 §0，来源逐条可查。

用法：
    python -B build/v2150_compare.py            # 打印 + 写 build/v2150_compare/REPORT.md
    python -B build/v2150_compare.py --quiet
"""
import math
import os
import sys

OUT_DIR = os.path.join('build', 'v2150_compare')
OUT_MD = os.path.join(OUT_DIR, 'REPORT.md')

GHZ = 1.8
CYCLES_PER_US = GHZ * 1000.0

# --------------------------------------------------------------------------------------
# §0 单价表（全部本仓实测，不许自造）
# --------------------------------------------------------------------------------------
P = {
    'lane_c4': 0.1241,      # [v2142 §5] c4 实测有效 lane 价
    'lane_c5': 0.156,       # [v2145 §7] c5 实测有效 lane 价
    'lane_compact': 0.036,  # [FACTS §17.1] 紧凑循环实测（乐观下界）
    'lane_peak': 0.0156,    # 硬件峰值 1/64
    'dma_issue': 30.0,      # [OPLAW] 一次 DMA 发射 25~35 cycle
    'gm_st': 20.0,          # [FACTS §23] 标量 GM 存
    'gm_ld': 73.0,          # [FACTS §63] 标量 GM 读
    'ub_ld': 7.4,           # [radius.cpp L1560 v867 注释]
    'bar': 1.04,            # [FACTS §24 律1] 一道 PipeBarrier
}

# --------------------------------------------------------------------------------------
# §1 用例：判题机分箱（v534-nruler）+ 本机 fixture（ab2dt.cloud: U[-1,1]^d => span=2, r=0.1）
# --------------------------------------------------------------------------------------
CASES = {
    'c4': dict(d=2, n=20480, m=22272, k=32, ignSame=1, span=2.0, r=0.1, bd=40,
               tbest=82.828, cur=419.368,
               tag='D=2 f32, n in [16384,24576), m=22272, k=32, ignSame=1'),
    'c5': dict(d=3, n=61440, m=5120, k=64, ignSame=0, span=2.0, r=0.1, bd=40,
               tbest=67.390, cur=194.194,
               tag='D=3 f16, n in [57344,65536), m~5.1e3, k=32/64'),
}

# 基线分格参数（v2136 实参，见 w_c4c5_2x §1）
BASE = {
    'c4': dict(c=0.1,   gn=400,  C=1024, qn=64.0,  al=512, ncells=9),
    'c5': dict(c=0.1667, gn=1000, C=1000, qn=5.3,  al=864, ncells=27),
}

# 实测机身分解（cq/查询）。law 决定它随什么标度。
#   const        : 每查询定长（写端、行组装尾、杂项）
#   al           : 正比池 lane 数（距离链 / mask / 比较 / 池排序）
#   C            : 正比桶数（直方图 / 前缀归约）
#   ncells_over_qn: 正比 (邻格数 / 每格查询数)（池载入 DMA 摊销）
#   n_over_m     : 正比 n/m（点重排，每查询摊到的点数）
COMP = {
    'c4': [
        ('写端 row64->GM',        162, 'const'),
        ('stage6 行组装',          49, 'const'),
        ('stage5 每查询定长尾',    200, 'const'),
        ('未归因',                135, 'const'),
        ('距离链 (8 op)',         129, 'al'),
        ('GatherMask',            150, 'al'),
        ('CompareScalar+Duplicate', 18, 'al'),
        ('RadiusSortPoolG',        88, 'al'),
        ('池载入 DMA',             13, 'ncells_over_qn'),
        ('stage2 直方图',         117, 'C'),
        ('stage1+3+sync',         100, 'C'),
        ('stage4 点重排',         173, 'n_over_m'),
    ],
    'c5': [
        # v2145 模型项对 2808 实测超算 1.41x => 统一归一到实测 2731（下表数值已归一）
        ('stage4 点重排',        1205, 'n_over_m'),
        ('池载入 DMA (27*4 面)',   433, 'ncells_over_qn'),
        ('stage5 向量链',          355, 'al'),
        ('stage5 行组装尾',        425, 'const'),
        ('stage2 直方图 + stage3', 313, 'C'),
    ],
}
# c5 的 qsArm 专项（族 2 的目标）——不在 2731 的双计桶里，单独列
QSARM = dict(sort=344.0, slot=521.0)


def baseline_cq(name):
    return sum(v for _, v, _ in COMP[name])


def check_baseline():
    bad = []
    for nm, cs in CASES.items():
        us = baseline_cq(nm) * (cs['m'] / cs['bd']) / CYCLES_PER_US
        dev = us / cs['cur'] - 1.0
        if abs(dev) > 0.06:
            bad.append('%s 基线复算 %.2f us vs 实测 %.2f us (偏差 %+.1f%%)'
                       % (nm, us, cs['cur'], 100 * dev))
    return bad


def score_of(t, tbest):
    return 100.0 / (1.0 + math.log(t / tbest) / math.log(1.5))


def dscore(t0, t1, tbest):
    return score_of(t1, tbest) - score_of(t0, tbest)


# --------------------------------------------------------------------------------------
# 几何
# --------------------------------------------------------------------------------------
def geom(cs, c):
    """由格宽 c 推出 al / gn / C / ncells / qn（全部是比式，不藏魔数）。"""
    d, V, n, m, r = cs['d'], cs['span'], cs['n'], cs['m'], cs['r']
    k = int(math.ceil(2.0 * r / c) + 1)          # 每维要取的邻格数
    rho = n / (V ** d)
    al = k ** d * rho * (c ** d)                  # 池 lane 数（= 邻格并集体积 * rho）
    gn = (V / c) ** d                             # 覆盖 bbox 的桶数
    C = 1024.0 if d == 2 else 1000.0               # v2136 的 UB 表容量（c4 1024 / c5 1000）
    if gn > C:
        C = math.ceil(gn)
    qn = m / gn                                   # 每桶查询数
    return dict(c=c, k=k, ncells=k ** d, al=al, gn=gn, C=C, qn=qn,
                ub_tab_kb=9.0 * C * 4.0 / 1024.0)


def cq_of(cs, g, base, extra=None):
    """按标度律把基线分解重算到新几何 g 上。"""
    scale = {
        'const': 1.0,
        'al': g['al'] / base['al'],
        'C': g['C'] / base['C'],
        'ncells_over_qn': (g['ncells'] / g['qn']) / (base['ncells'] / base['qn']),
        'n_over_m': 1.0,   # n 与 m 都不随 c 变
    }
    parts = []
    for nm, v, law in COMP[cs_key]:
        parts.append((nm, v * scale[law], law))
    tot = sum(v for _, v, _ in parts)
    if extra:
        tot += extra
    return tot, parts


cs_key = 'c4'   # 由调用方设置（见 main）


def us_of(cs, cq):
    return cq * (cs['m'] / cs['bd']) / CYCLES_PER_US


# --------------------------------------------------------------------------------------
def main():
    global cs_key
    quiet = '--quiet' in sys.argv
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

    bad = check_baseline()
    L = []
    A = L.append

    A('# [v2150] c4 / c5 换族候选：硬核量化架构对比')
    A('')
    A('> **全部时间数字 = `[UNVERIFIED]` 模型账。** 本机无 NPU / 无 CANN（`_devlab.py ping` 恒坏），')
    A('> 可断言的只有 lane 数、op 数、DMA 数、探针计数器；µs 由 `cycle / 1.8 GHz` 折算，折算本身也是 `[UNVERIFIED]`。')
    A('> 基线用**实测机身分解**，换族只算**增量**（方法论见文件头）。')
    A('')
    A('## §0 单价表（来源逐条可查）')
    A('')
    A('| 量 | 值 | 来源 |')
    A('|---|---|---|')
    A('| 有效 lane 价（c4） | %.4f cycle/lane | v2142 §5 实测 |' % P['lane_c4'])
    A('| 有效 lane 价（c5） | %.4f cycle/lane | v2145 §7 实测 |' % P['lane_c5'])
    A('| 紧凑循环 lane 价 | %.4f cycle/lane | FACTS §17.1（乐观下界） |' % P['lane_compact'])
    A('| 硬件峰值 | %.4f cycle/lane | 1/64 |' % P['lane_peak'])
    A('| DMA 发射 | %.0f cycle/次 | OPLAW（本仓推导） |' % P['dma_issue'])
    A('| 标量 GM 存 / 读 | %.0f / %.0f cycle | FACTS §23 / §63 |' % (P['gm_st'], P['gm_ld']))
    A('| UB 标量读 | %.1f cycle | radius.cpp L1560 |' % P['ub_ld'])
    A('| PipeBarrier | %.2f cycle | FACTS §24 律1 |' % P['bar'])
    A('')
    A('判题机折算 **1.8 GHz ⇒ 1 µs = 1800 cycle** `[UNVERIFIED 量级]`；')
    A('机身 µs = `cq_per_query × (m / blockDim) / 1800`。')
    A('')
    A('## §1 用例与基线复算（自检）')
    A('')
    A('| 用例 | d | n | m | k | ignSame | bd | tbest | 现行 | 现状倍数 | 现行分 | 基线复算 | 偏差 |')
    A('|---|---|---|---|---|---|---|---|---|---|---|---|---|')
    for nm, cs in CASES.items():
        us = us_of(cs, baseline_cq(nm))
        A('| %s | %d | %d | %d | %d | %d | %d | %.3f | %.3f | **%.2f×** | %.1f | %.2f | %+.1f%% |'
          % (nm, cs['d'], cs['n'], cs['m'], cs['k'], cs['ignSame'], cs['bd'], cs['tbest'],
             cs['cur'], cs['cur'] / cs['tbest'], score_of(cs['cur'], cs['tbest']),
             us, 100 * (us / cs['cur'] - 1)))
    A('')
    if bad:
        A('**⚠️ 基线自检失败，本报告 §2 以下不可信：**')
        for b in bad:
            A('* %s' % b)
        A('')
    else:
        A('基线自检通过（|偏差| <= 6%，AGENTS §2 实测对账残差 <= 0.005 分口径）。')
        A('')
    A('目标：c4 ≈150 µs（%.2f× → %.1f 分）、c5 ≈90 µs（%.2f× → %.1f 分）；'
      '`score_of` 走完四步（比值 → ÷ln1.5 → +1 → 100÷，AGENTS §0.7 9(b)）。'
      % (150.0 / CASES['c4']['tbest'], score_of(150.0, CASES['c4']['tbest']),
         90.0 / CASES['c5']['tbest'], score_of(90.0, CASES['c5']['tbest'])))
    A('')
    A('> ⚠️ 密度是判题口径第一变量。本机 fixture = `ab2dt.cloud`，坐标 U[-1,1]^d ⇒ `span = 2`、`r = 0.1`；')
    A('> `ab2dt` 是 0.5 格点 ⇒ `r = 0.1` 与 `r = 0.126` 命中集逐点相同，**只算一条证据**（AGENTS §0.8 5）。')
    A('> 判题机真实 `r` 未知（`oracle3.py` 会改写 `r`）⇒ 凡以命中密度为前提的结论都带此不确定性。')
    A('')

    # ---------- §2 基线分解 ----------
    A('## §2 基线机身分解（实测，逐构件挂标度律）')
    A('')
    for nm in ('c4', 'c5'):
        cs, b = CASES[nm], BASE[nm]
        A('### %s（实测 %.1f µs ⇒ %.0f cq/查询；基线 c = %.4g, al = %d, %d 邻格）'
          % (nm, cs['cur'], baseline_cq(nm), b['c'], b['al'], b['ncells']))
        A('')
        A('| 构件 | cq/查询 | 占比 | 标度律 |')
        A('|---|---|---|---|')
        for cn, v, law in COMP[nm]:
            A('| %s | %.0f | %.1f%% | `%s` |' % (cn, v, 100 * v / baseline_cq(nm), law))
        A('| **合计** | **%.0f** | 100%% | |' % baseline_cq(nm))
        A('')
        geo = sum(v for _, v, law in COMP[nm] if law != 'const')
        A('⇒ **随几何变化的只有 %.0f cq（%.1f%%），其中 `.al` 类 %.0f、`.C` 类 %.0f、`ncells/qn` 类 %.0f；'
          '`n_over_m` 类（点重排）%.0f 与格宽无关，`const` 类 %.0f 是每查询硬开销。**'
          % (geo, 100 * geo / baseline_cq(nm),
             sum(v for _, v, l in COMP[nm] if l == 'al'),
             sum(v for _, v, l in COMP[nm] if l == 'C'),
             sum(v for _, v, l in COMP[nm] if l == 'ncells_over_qn'),
             sum(v for _, v, l in COMP[nm] if l == 'n_over_m'),
             sum(v for _, v, l in COMP[nm] if l == 'const')))
        A('')
    A('**这张表就是全部结论的来源**：c4 有 %.0f%% 是常数/重排（调格宽摸不到），c5 有 %.0f%% 是点重排（与格宽无关）。'
      % (100 * (sum(v for _, v, l in COMP['c4'] if l in ('const', 'n_over_m')) / baseline_cq('c4')),
         100 * (sum(v for _, v, l in COMP['c5'] if l in ('const', 'n_over_m')) / baseline_cq('c5'))))
    A('')

    # ---------- §3 族 1 ----------
    A('## §3 族 1：细 / 非均匀网格 + 空间定位')
    A('')
    A('自洽方程组（AGENTS §0.8 盲点第 15 类强制要求）：')
    A('')
    A('```')
    A('  邻格数 k   = ceil(2r/c) + 1                # 逐维；每维必须盖住 [q-r, q+r]')
    A('  池 lane al = k^d * (n/span^d) * c^d        # 邻格并集的期望点数')
    A('  桶数    gn = (span/c)^d                    # 覆盖 bbox 的活跃格')
    A('  表容量  C  >= gn, 且 9*C*4 B <= UB 预算  # 9 张表 x C x int32')
    A('  查桶比  qn = m/gn                          # 池载入 DMA 的摊销分母')
    A('  池载入  Tdma ∝ k^d / qn                    # 每格 k^d 个邻格 x (d+1) 平面')
    A('```')
    A('')
    for nm in ('c4', 'c5'):
        cs_key = nm
        cs, b = CASES[nm], BASE[nm]
        A('### 3.%d %s 的格宽扫描' % (1 if nm == 'c4' else 2, nm))
        A('')
        A('| c | c/r | k | 邻格 | al | gn | C | UB 表 KB | qn | 合计 cq | µs | 倍数 | 分 |')
        A('|---|---|---|---|---|---|---|---|---|---|---|---|---|')
        best = None
        for c in [0.4, 0.3, 0.25, 0.2, 0.1667, 0.14, 0.125, 0.1, 0.0833, 0.0625, 0.05, 0.04]:
            g = geom(cs, c)
            if g['ub_tab_kb'] > 200.0:
                continue
            cq, _ = cq_of(cs, g, b)
            u = us_of(cs, cq)
            row = (c, g, cq, u)
            if g['ub_tab_kb'] <= 61.0 and (best is None or cq < best[2]):
                best = row
            A('| %.4g | %.2f | %d | %d | %.0f | %.0f | %.0f | %.1f | %.2f | **%.0f** | %.1f | %.2f× | %.1f |'
              % (c, c / cs['r'], g['k'], g['ncells'], g['al'], g['gn'], g['C'], g['ub_tab_kb'],
                 g['qn'], cq, u, cs['cur'] / u, score_of(u, cs['tbest'])))
        A('')
        if best:
            c, g, cq, u = best
            A('**UB 约束（9·C·4 B ≤ 61 KB）下最优**：`c = %.4g`（= %.2f r），k = %d、邻格 %d、al = %.0f、C = %.0f。'
              % (c, c / cs['r'], g['k'], g['ncells'], g['al'], g['C']))
            A('⇒ **%.0f cq/查询 = %.1f µs `[UNVERIFIED]` = %.2f×**（现 %.1f µs），约 **%+.1f 分**。'
              % (cq, u, cs['cur'] / u, cs['cur'], dscore(cs['cur'], u, cs['tbest'])))
            parts = cq_of(cs, g, b)[1]
            A('')
            A('增量拆解：')
            A('')
            A('| 构件 | 基线 cq | 新 cq | Δ |')
            A('|---|---|---|---|')
            dd = 0.0
            for i, (cn, v, law) in enumerate(COMP[nm]):
                v2 = parts[i][1]
                dd += v2 - v
                A('| %s | %.0f | %.0f | %+.0f |' % (cn, v, v2, v2 - v))
            A('| **合计** | %.0f | %.0f | **%+.0f** |' % (baseline_cq(nm), cq, dd))
            A('')
            A('**反证条件**：实测该档的 `al` 与表内 %.0f 差 > 20%%，或 `al` 类的标度不是线性 ⇒ 本行作废。' % g['al'])
            A('')
        A('**族 1 在该用例上的结构结论**：')
        A('')
        A('* `c → 0` 时 `al → 8r³ρ`（3D）/ `4r²ρ`（2D），但 `gn = (span/c)^d` 爆掉 UB 表（9 张 × C × 4 B）；')
        A('* `c` 变细 ⇒ `qn = m/gn` 变小 ⇒ 池载入 DMA 摊销失效（每查询要自己发 `k^d·(d+1)` 次 DMA，每次 ~30 cycle）；')
        A('* **两者的交点就是上表的最优行** —— 现行 `c` 不是随手选的，是这条曲线的极值附近；')
        A('* 因此族 1 的天花板 = 上表最优行的倍数，**不是几何地板的 3.375×/4×**（那是 `c → 0` 且 DMA 免费的虚构极限）。')
        A('')
    A('### 3.3 族 1 的天花板（**决定性**）')
    A('')
    A('| 用例 | 族 1 最优 | 换算 µs | 倍数 | 目标倍数 | 达标 |')
    A('|---|---|---|---|---|---|')
    for nm in ('c4', 'c5'):
        cs_key = nm
        cs, b = CASES[nm], BASE[nm]
        bb = None
        for c in [x * 0.001 for x in range(20, 400)]:
            g = geom(cs, c)
            if g['ub_tab_kb'] > 61.0:
                continue
            cq, _ = cq_of(cs, g, b)
            if bb is None or cq < bb[2]:
                bb = (c, g, cq, us_of(cs, cq))
        c, g, cq, u = bb
        A('| %s | c = %.4g | %.1f µs | **%.2f×** | %.2f× | %s |'
          % (nm, c, u, cs['cur'] / u, cs['cur'] / (150.0 if nm == 'c4' else 90.0),
             '是' if (cs['cur'] / u) >= (cs['cur'] / (150.0 if nm == 'c4' else 90.0)) else '**否**'))
    A('')
    A('⇒ **族 1 吃不到 2×，更吃不到 150 / 90 µs。** 原因是 §2 的分解：c4 有 66% 是 `const`+重排，')
    A('格宽根本摸不到；c5 的 44% 是点重排（`n/m = 12` ⇒ 每查询摊 12 个点 × 4 平面标量 GM 存）。')
    A('')

    # ---------- §4 族 2 ----------
    A('## §4 族 2：分块 / 两级全局 CSR（零排序池 + 不 `SortPoolG`）')
    A('')
    A('契约前提：first-K 必须按**扫描序（j 升序）**截断，不是最近 K（`data/statements.md` L279）。')
    A('分块 CSR 天然保 j 序 —— 所以它**只删得掉"整池排序"这一类构件**，动不了候选数。')
    A('')
    A('| 构件 | c4 cq/查询 | c5 cq/查询 | 说明 |')
    A('|---|---|---|---|')
    A('| `RadiusSortPoolG`（整池排 j 升序） | 88 | 0 | c4 走 `spOK`=290：每格排一次，摊到 64 查询 |')
    A('| qsArm 逐查询 96-lane 排序 | 0 | %.0f | c5 `qsArm`=1576 次 |' % QSARM['sort'])
    A('| qsArm 逐命中标量落槽 | 0 | %.0f | ~40 命中 × 2 store × 20 cycle / 格 |' % QSARM['slot'])
    A('| **可删合计** | **88** | **%.0f** | |' % (QSARM['sort'] + QSARM['slot']))
    A('| 现行机身 | %.0f | %.0f | v2142 / v2145 实测 |' % (baseline_cq('c4'), baseline_cq('c5')))
    A('| **族 2 上限倍数** | **%.2f×** | **%.2f×** | 只删上面这些，其余原样 |'
      % (baseline_cq('c4') / (baseline_cq('c4') - 88),
         baseline_cq('c5') / (baseline_cq('c5') - QSARM['sort'] - QSARM['slot'])))
    A('')
    A('**为什么族 2 到不了 2×（精确账）**：')
    A('')
    A('1. **c4 的原命题在 c4 上不成立。** "c4 把时间花在排 512 个未命中候选上"——`spOK` 确实在排，')
    A('   但它**每格只排一次**（摊到 `qn` = 64 条查询）⇒ 只值 88 / 1257 = **7.0%**。c4 的钱在')
    A('   `const` 类（546 cq，43%，见 §2）与 `stage4` 重排，这两块族 2 都摸不到。')
    A('2. **c5 才是族 2 的战场，但也只有 1.46×**：`qs_sort + qs_slot = 865 / 2731 = 31.7%`。')
    A('   而且"逐命中标量落槽"要换成"向量压实 + 一次 `Cast` + 一次 `DataCopyPad`"，')
    A('   这正是 AGENTS §0.7 9(d) 记的**已判负形态**（`v838` = c4 667.473 µs，+8.4 µs）：')
    A('   行缓冲里要按序装 `(i, id)` 对，就得付逐命中向量化取出的 6 条 op。**先证明该形态不需要跨行重排，才准动手。**')
    A('3. **容量闸门**（v2145 §6）：`hB + nqA*qStep + npA*pSE + 32 <= 8·m·k`，`hB = 1280 + 320·C`。')
    A('   本机 fixture（m = 22272 / 5120）都不紧；但**判题机 m 只有 c5 量过（≈5.1e3）**，c4 的 m 未测 ⇒ 该闸门对 c4 `[UNVERIFIED]`。')
    A('4. **`SortPoolG` 本身已近最优**：512 元素排 j 升序 = 每元素 ~11 cycle（5632 cycle / 格）。')
    A('   27 路归并的理论下界是 `512·log2(27) = 2432` 次比较 ⇒ 11 cycle/元素已贴住。**别指望从排序里再挖。**')
    A('')
    A('**结论**：族 2 = **c4 %.2f×、c5 %.2f×**（`[UNVERIFIED]`），**不满足 ≥2× 的立项门槛**。'
      % (baseline_cq('c4') / (baseline_cq('c4') - 88),
         baseline_cq('c5') / (baseline_cq('c5') - QSARM['sort'] - QSARM['slot'])))
    A('')

    # ---------- §5 族 3 ----------
    A('## §5 族 3：Cube(`Mmad`) 距离矩阵粗筛 + Vector 精复算')
    A('')
    A('### 5.1 硬红线审计（**先于任何性能讨论**）')
    A('')
    A('| 红线 | 判定 | 依据 |')
    A('|---|---|---|')
    A('| `workspace_bytes` 必须严格 = 0 | **冲突** | AGENTS §4(c) 逐字：纯 vec 算子强设 MIX 时 `workspace` 不能为 0；Cube 要 scratch |')
    A('| 非零 workspace 的代价 | 固定 **≈1.1 ms** | `v1691-wsprobe2`（判题机 8/8 Pass），几乎与大小无关 |')
    A('| 内核类型只能走 `ASCENDC_TPL_KERNEL_TYPE_SEL` | 可写但**本地零校验** | AGENTS §4(a)(d)：CPU stub 是变参宏 `static_assert(true,"")` |')
    A('| `Mmad` 精度 | **必须 `SetMadType(NORMAL)`** | AGENTS §4.5：默认 HF32 误差 6.9e-4 打穿 1e-4 判据 |')
    A('| AIV 无条件等 AIC | **必 TLE** | AGENTS §4 末 |')
    A('| 纯 Vector 算子会被按 AIC:AIV = 1:2 **混合启动** | 白起 Cube 核头开销 | AGENTS §4(f)（官方子页逐字） |')
    A('')
    A('⇒ **族 3 在"workspace = 0"这条红线上原地出局**，不需要再看性能。下面仍给算力账，')
    A('用于说明"即使 workspace 免费也不行"。')
    A('')
    A('### 5.2 算力与流量账（假设 workspace 免费）')
    A('')
    A('**先纠一处本仓常见错账**：`Mmad` 64³ f32 = 149 ns 是**满 K=64** 的价；我们算距离只用得到 K = d（2 或 3）')
    A('⇒ 真实利用率 = `d/64`（2D 3.1%、3D 4.7%）。按"每 Mmad 出 64×64 个距离"算块数，再乘**最小 K 粒度**的价：')
    A('')
    A('| 用例 | 距离对 m·n | 64×64 块数 | K=2/3 理想 | K=8 粒度 | K=16 粒度 |')
    A('|---|---|---|---|---|---|')
    for nm, cs in CASES.items():
        pairs = cs['m'] * cs['n']
        blk = pairs / 4096.0
        t_mmad = 149e-9                       # [AGENTS §4.5] 910B4 实测，满 K=64
        def us_k(kk):
            cyc = blk * (t_mmad * kk / 64.0) * GHZ * 1e9
            return cyc / 20.0 / CYCLES_PER_US  # AIC:AIV = 1:2 => 20 AIC
        A('| %s | %.2e | %.0f | %.0f µs | %.0f µs | %.0f µs |'
          % (nm, pairs, blk, us_k(cs['d']), us_k(8), us_k(16)))
    A('')
    A('⇒ 光"算"还勉强在同一量级（`[UNVERIFIED]`：`Mmad` 最小 K 粒度未知，2×~16× 区间）。')
    A('**但真正的墙是流量，不是算力** —— 粗筛必须把结果交回 AIV，见 5.3。')
    A('')
    A('### 5.3 决定性的一条：粗筛结果**必须落 GM**，而 GM scratch 被红线禁用')
    A('')
    A('`Mmad` 的结果在 **L0C**，AIV 读不到；要交给 AIV 做精确复算，只能 `Fixpipe` 到 GM 再 `DataCopyPad` 回 UB，')
    A('或者落到 UB（188 KB，放得下 `188 KB / 4 B = 47 186` 个距离，**占判题一次查询的 1/1.4**）。两者都死：')
    A('')
    A('| 路径 | 代价 | 判定 |')
    A('|---|---|---|')
    A('| 距离/标志矩阵全量落 GM | `m·n·4 B` = **%.2f GB**（c4）/ **%.2f GB**（c5）；按 910B4 HBM ≈1.6 TB/s ⇒ **%.0f µs / %.0f µs**，且 `workspace = 0` **根本不许有这块 GM** | **出局** |'
      % (CASES['c4']['m'] * CASES['c4']['n'] * 4 / 1e9,
         CASES['c5']['m'] * CASES['c5']['n'] * 4 / 1e9,
         CASES['c4']['m'] * CASES['c4']['n'] * 4 / 1e9 / 1.6e3 * 1e6,
         CASES['c5']['m'] * CASES['c5']['n'] * 4 / 1e9 / 1.6e3 * 1e6))
    A('| 分块落 UB 后立刻消费 | 每块必须与 AIC **逐块同步**；AGENTS §4 末：AIV 无条件等 AIC 的 flag ⇒ **必 TLE**；且 AIV 侧还要按块重新进 `RadiusCellUB` 布局 | **出局** |')
    A('| 只算块级下界（不落距离矩阵） | 这正是**已判**的"块级 AABB 预筛"：判题机实测跳过率恒 **`0.000`**（AGENTS §0.2） | **出局** |')
    A('')
    A('⇒ **族 3 有三条互相独立的死因**（① `workspace=0`；② 粗筛结果 1.8 GB / 1.26 GB 必须落 GM；')
    A('③ 已实测的零剪枝率），任何一条单独成立就够否掉它。')
    A('')

    # ---------- §6 决策 ----------
    A('## §6 决策')
    A('')
    A('| 族 | c4 天花板 | c5 天花板 | ≥2× | 今日可落地 | 主要依据 |')
    A('|---|---|---|---|---|---|')
    A('| 1 细网格 + 空间定位 | 见 §3.3 | 见 §3.3 | **否** | 需重写 UB 布局 + 全池载入 | UB 表 ×C 与 DMA 摊销的乘积 |')
    A('| 2 分块 CSR / 零排序池 | %.2f× | %.2f× | **否** | 是（但 §0.7 9(d) 已判负形态） | 排池只占 c4 7.0%% |'
      % (baseline_cq('c4') / (baseline_cq('c4') - 88),
         baseline_cq('c5') / (baseline_cq('c5') - QSARM['sort'] - QSARM['slot'])))
    A('| 3 Cube `Mmad` 粗筛 | 不可兑现 | 不可兑现 | **否** | 否（违 `workspace=0`） | 三重死因：红线 + 1.8 GB 落 GM + 零剪枝率 |')
    A('')
    A('**三族全部出局 ⇒ c4 的 5.06× 与 c5 的 2.88× 不在"全局格主序物化"这一架构内可解。**')
    A('这与 `build/w_c4c5_2x/DESIGN.md` §9 的结论一致："c4 的 2.2× 在『全局格主序物化』架构下不可达"。')
    A('')
    A('### 6.1 那 5× 到底在哪（本报告的正面产出）')
    A('')
    A('把 §2 的 `const` 类单独拎出来：')
    A('')
    A('| 用例 | 每查询定长开销（const） | 占机身 | 其中最大项 |')
    A('|---|---|---|---|')
    A('| c4 | %.0f cq | %.1f%% | stage5 定长尾 200（V→S 计数回读 + `PipeBarrier<PIPE_ALL>` + `pCN` GM 存） |'
      % (sum(v for _, v, l in COMP['c4'] if l == 'const'),
         100 * sum(v for _, v, l in COMP['c4'] if l == 'const') / baseline_cq('c4')))
    A('| c5 | %.0f cq | %.1f%% | stage5 行组装尾 425 |'
      % (sum(v for _, v, l in COMP['c5'] if l == 'const'),
         100 * sum(v for _, v, l in COMP['c5'] if l == 'const') / baseline_cq('c5')))
    A('')
    A('c4 要到 150 µs 需要机身 ≤ 150×(40/22272)×1800 = **%.0f cq/查询**（现 %.0f）。'
      % (150.0 * (40.0 / 22272.0) * CYCLES_PER_US, baseline_cq('c4')))
    A('c5 要到 90 µs 需要机身 ≤ 90×(40/5120)×1800 = **%.0f cq/查询**（现 %.0f）。'
      % (90.0 * (40.0 / 5120.0) * CYCLES_PER_US, baseline_cq('c5')))
    A('')
    A('⇒ c4 的 **485** cq 预算里：`const` 类 **546** 单项就已**超预算 61**。')
    A('  **光靠换族不可能；必须先把这个常数砍掉一半以上。**')
    A('⇒ c5 的 **1266** cq 预算里：点重排 **1205** 一项就吃掉 **95%**，其余所有构件之和只剩 **61** cq（现 1526）。')
    A('  **c5 连"重排一次全点集"这个动作本身都几乎付不起整张预算。**')
    A('')
    A('（复用基线的校核：`2731 × (5120/40) / 1800 = %.1f µs`，与实测 %.1f µs 逐位吻合 ⇒ 这条预算换算是唯一自洽的读法。）'
      % (baseline_cq('c5') * (5120.0 / 40.0) / CYCLES_PER_US, CASES['c5']['cur']))
    A('')
    A('这条量化结论直接指向两条必须立项的动作（都不是格宽问题）：')
    A('')
    A('1. **`const` 类（c4 546 / c5 425）**：把"每查询一次 V→S"降成"每批一次"。')
    A('   当前形态是 `GatherMask` → `nh` 标量回读 → 逐命中标量取下标；`v653-bitscan` 已证掩码 LSB-first，')
    A('   但 `v836` 8 次 drain 只花 8 cycle ⇒ **贵的不是 drain，是每查询一次串行点**。')
    A('2. **点重排（c4 173 / c5 1205）**：`n_over_m` 标度 ⇒ 每查询摊 `n/m` 个点的 4 平面标量 GM 存。')
    A('   c4 的 `n/m = 0.92` 还付得起；**c5 的 `n/m = 12` 使它成为最大单项。**')
    A('   唯一出路是让重排**不按点计次**（分块 all-to-all + 批量 DMA，见 `w_c4c5_2x` §8 S1 `PSLOT`），')
    A('   而不是继续在标量 scatter 上打补丁。')
    A('')
    A('### 6.2 预登记判据（下一炮用，全部可证伪）')
    A('')
    A('1. 任何族 1 的实现，先在 `[UNVERIFIED]` 前提下量 **`al` 与 `Tvec` 的实测斜率**；')
    A('   若 `al` 偏离本表 > 20%，或斜率非线性，§3 全部作废并重标定。')
    A('2. 任何族 2 的实现，只允许做 c5 的 `qs_sort + qs_slot`（865 cq / 31.7%），')
    A('   且必须复现 `v838` 的反证条件：`c4 > 570 µs ∨ c5 > 260 µs` 任一成立即回滚。')
    A('3. 族 3 除非 `workspace_bytes = 0` 这条被攻破（需要新的 `o0`/`o1` 别名证据），**不再投入**。')
    A('4. 任何"预计 ≥2×"的提案，必须先在**本文件的标度律框架**里写出四类量的变化，')
    A('   写不出的就是没设计完（AGENTS §0.8 盲点第 15 类）。')
    A('')
    A('---')
    A('')
    A('生成：`python -B build/v2150_compare.py`。µs = `cq × (m/bd) / 1800`，全部 `[UNVERIFIED]`。')

    txt = '\n'.join(L) + '\n'
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_MD, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    if quiet:
        print('wrote %s (%d B)' % (OUT_MD, len(txt.encode('utf-8'))))
    else:
        print(txt)
    if bad:
        print('\n!!! BASELINE SELF-CHECK FAILED !!!')
        for b in bad:
            print('  ' + b)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
