# -*- coding: utf-8 -*-
"""REPRICE 复账：把「每核块序列」折算成 µs 与逐格分（两端各算一遍分再相减，AGENTS §0.7-(b)）。

输入全部来自本目录的插桩读数（`pkg/inst_judge.log`）与 v940 判题 µs（FACTS L1425），
没有一处是"按斜率外推"。三种价模型：

  A 吞吐臂   : `GatherMask` 按 64 lane/cycle 走 ⇒ α = 1/64（硬件上限，DD 无关）
  B 32 元素臂: lead 的假设 α = 1/32
  C 依赖链臂 : **本仓唯一实测的向量 op 价** = `73 cycle 起 + lane/64` ⇒ 每次调用 `73 + DD·nvu/64`
               （73 = `celltab` 73.4 = 448 lane × 0.163，出处 FACTS/OPLAW §2）
  D 一刀切臂 : 单 op 价 73 cycle 就当整次调用的价（把 DD·nvu 个 lane 当 448 lane 收）⇒ α = 73/448 = 0.163
  E 同价臂   : `GatherMask` 与 `Gather` 每元素同价（机制反向）

  每块被扫元素 = DD 次调用 × 每次 DD·nvu = DD²·nvu；每块基线价 = DD·1.19·nvu
  打平点       = 1.19/DD（DD=2 0.595 / DD=3 0.397）
  建表税       = 每核一次（DD=2 16 次 SetValue / DD=3 72 次），与块数无关

用法：python -B build\\cb01\\gmask\\_rep_price.py
"""
import io
import math
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

F = 1800.0            # cycle/µs（c1 3.75×4248 = 15930 cycle ≡ 8.850 µs）
L15 = 0.405465        # ln 1.5
OP0 = 73.0            # 依赖链上单条向量 op 的启动价（本仓实测 73.4）

# 格 : (v940 µs, tbest µs, DD, 每核块序列 nvu, 块数来源)
CELL = {
    'c1': (8.850, 5.1300, 3, [448],
           '插桩 40/40 核各 1 块 nvu=448（NB=2048 档）'),
    'c2': (7.240, 4.5273, 2, [336, 112],
           '插桩 seg 逐 y 批，最坏核 = (336,112)；其余核 (448)/(224,224)/(112,336)，Σnvu 恒 448'),
    'c3': (69.754, 32.3702, 2, [2048] * 8,
           '插桩 320 块 / 40 核 = 8.00，nvu 恒 2048（NB=2048 档）'),
    'c6': (385.774, 38.8358, 2, [512] * 33 + [481] * 3,
           '插桩 12 块/核（NB=512, 11×512+481）× 3 个 qbase tile（1301 查询/核 > QM=512）'),
    'c7': (8.983, 5.1971, 3, [448],
           '同 c1，dtype=fp16'),
    'c8': (7.297, 4.6599, 2, [448],
           '插桩 bx=1 ⇒ n0=head=0 ⇒ rot 不空转；1 次调用 1 块'),
}
A_LIST = [0.015625, 0.03125, 0.05, 0.081, 0.163, 0.25, 0.397, 0.595, 1.19]
ARM = {0.015625: 'A 吞吐臂 64 lane/cycle', 0.03125: 'B 32 元素/cycle（lead）',
       0.163: 'D 单 op 价一刀切', 0.397: 'DD=3 打平', 0.595: 'DD=2 打平',
       1.19: 'E 与 Gather 同价'}


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / L15)


def gm_alpha(S, DD, alpha):
    return alpha * DD * DD * S


def gm_lat(blocks, DD):
    """依赖链臂：每次调用 = 启动价 73 + 扫过的 lane/64。"""
    return sum(DD * (OP0 + DD * x / 64.0) for x in blocks)


def cell_t(t0, blocks, DD, cost):
    return t0 - (1.19 * DD * sum(blocks) - cost) / F


def tax(DD, price=7.4):
    nsv = (72 if DD == 3 else 16)
    return nsv * price / F


def mean_delta(fn, taxprice=None):
    d = 0.0
    for c, (t0, tb, DD, blocks, _src) in CELL.items():
        t = fn(t0, blocks, DD)
        if taxprice is not None:
            t += tax(DD, taxprice)
        d += score(t, tb) - score(t0, tb)
    return d / 8.0


def t_of(alpha):
    return lambda t0, blocks, DD: cell_t(t0, blocks, DD, gm_alpha(sum(blocks), DD, alpha))


def t_lat(t0, blocks, DD):
    return cell_t(t0, blocks, DD, gm_lat(blocks, DD))


def main():
    out = []
    w = out.append
    w('# REPRICE 复账表（`build/cb01/gmask/_rep_price.py` 生成，勿手改）')
    w('')
    w('基线价：`Gather` = **1.19 cycle/输出元素**。替代价：`GatherMask` 每次调用扫 `DD·nvu` 个 float，')
    w('一个块共 `DD²·nvu` ⇒ 打平点 `α* = 1.19/DD`（DD=2 → 0.595，DD=3 → 0.397）。')
    w('')
    w('## 1 每格几何（全部插桩读数）')
    w('')
    w('| 格 | DD | 每核块序列 | Σnvu/核 | `Gather` 基线 (cycle/核) | 被扫 float/核 | `α*` |')
    w('|---|---|---|---|---|---|---|')
    for c, (t0, tb, DD, blocks, _src) in CELL.items():
        S = sum(blocks)
        w('| **%s** | %d | `%s` | %d | %.0f | %d | %.3f |'
          % (c, DD, '+'.join(str(x) for x in blocks) if len(blocks) <= 40 else
             '33×512+3×481', S, 1.19 * DD * S, DD * DD * S, 1.19 / DD))
    w('')
    w('## 2 五种价模型下的逐格 µs / 分')
    w('')
    w('| 格 | v940 µs | 旧分 | A 吞吐臂 | B 32 元素 | **C 依赖链臂** | D 单 op 价 | E 同价 |')
    w('|---|---|---|---|---|---|---|---|')
    for c, (t0, tb, DD, blocks, _src) in CELL.items():
        row = '| **%s** | %.3f | %.2f |' % (c, t0, score(t0, tb))
        ts = [(cell_t(t0, blocks, DD, gm_alpha(sum(blocks), DD, 0.015625)), None),
              (cell_t(t0, blocks, DD, gm_alpha(sum(blocks), DD, 0.03125)), None),
              (t_lat(t0, blocks, DD), None),
              (cell_t(t0, blocks, DD, gm_alpha(sum(blocks), DD, 0.163)), None),
              (cell_t(t0, blocks, DD, gm_alpha(sum(blocks), DD, 1.19)), None)]
        for t, _ in ts:
            row += ' %.3f / %.2f |' % (t, score(t, tb))
        w(row)
    w('')
    w('（每格 `新µs / 新分`。）')
    w('')
    w('## 3 均分（8 格等权）')
    w('')
    w('| 模型 | 毛 | 净（建表税 @7.4） | 净（@1） |')
    w('|---|---|---|---|')
    rows = [('A 吞吐臂 α=1/64（64 lane/cycle，硬件上限）', t_of(0.015625)),
            ('B 32 元素/cycle（lead 的假设）', t_of(0.03125)),
            ('**C 依赖链臂 = 本仓唯一实测 op 价（73 + lane/64）**', t_lat),
            ('D 单 op 价一刀切 α=0.163', t_of(0.163)),
            ('α=0.25（4 元素/cycle）', t_of(0.25)),
            ('α=0.397（DD=3 打平：c1/c7 归零）', t_of(0.397)),
            ('α=0.595（DD=2 打平：c3/c2/c6/c8 归零）', t_of(0.595)),
            ('E 与 Gather 同价 α=1.19', t_of(1.19))]
    for nm, fn in rows:
        w('| %s | **%+.2f** | %+.2f | %+.2f |'
          % (nm, mean_delta(fn), mean_delta(fn, 7.4), mean_delta(fn, 1.0)))
    w('')
    # 打平 α
    lo, hi = 0.005, 1.19
    for _ in range(90):
        mid = 0.5 * (lo + hi)
        if mean_delta(t_of(mid)) > 0:
            lo = mid
        else:
            hi = mid
    lo2, hi2 = 0.005, 1.19
    for _ in range(90):
        mid = 0.5 * (lo2 + hi2)
        if mean_delta(t_of(mid), 7.4) > 0:
            lo2 = mid
        else:
            hi2 = mid
    w('打平点（二分）：毛 **α₀ = %.4f**，净@7.4 **α₀ = %.4f** ⇒ `GatherMask` 只要快于 **%.2f / %.2f float/cycle** 就不亏。'
      % (lo, lo2, 1.0 / lo, 1.0 / lo2))
    w('')
    w('## 4 依赖链臂的逐格拆解（最可能臂）')
    w('')
    w('| 格 | 每次调用 cost = 73 + DD·nvu/64 | 块内调用数 | 每块 cost(均) | `Gather` 每块价(均) | 每块省(均) | 每核省 µs |')
    w('|---|---|---|---|---|---|---|')
    for c, (t0, tb, DD, blocks, _src) in CELL.items():
        x = blocks[0]
        per_call = OP0 + DD * x / 64.0
        nb = len(blocks)
        pc = gm_lat(blocks, DD) / nb
        g = 1.19 * DD * sum(blocks) / nb
        rng = ('%d~%d' % (min(blocks), max(blocks))) if len(set(blocks)) > 1 else str(x)
        w('| **%s** | 73 + %d·[%s]/64 = %.1f~%.1f | %d | %.1f | %.1f | %.1f | %.3f |'
          % (c, DD, rng, OP0 + DD * min(blocks) / 64.0, OP0 + DD * max(blocks) / 64.0,
             DD, pc, g, g - pc,
             (1.19 * DD * sum(blocks) - gm_lat(blocks, DD)) / F))
    w('')
    w('## 5 建表固定税（每核一次，与块数无关）')
    w('')
    w('| 格 | `SetValue` 次数 | 税 @7.4 | 税 @1 | 占该格 A 臂毛省 |')
    w('|---|---|---|---|---|')
    for c, (t0, tb, DD, blocks, _src) in CELL.items():
        g = 1.19 * DD * sum(blocks) - gm_alpha(sum(blocks), DD, 0.015625)
        w('| **%s** | %d | %.3f µs | %.3f µs | %.1f%% ~ %.1f%% |'
          % (c, 72 if DD == 3 else 16, tax(DD, 7.4), tax(DD, 1.0),
             100 * tax(DD, 1.0) / (g / F), 100 * tax(DD, 7.4) / (g / F)))
    w('')
    buf = '\n'.join(out) + '\n'
    with io.open('build/cb01/gmask/pkg/rep_price.md', 'w', encoding='utf-8', newline='\n') as f:
        f.write(buf)
    sys.stdout.reconfigure(errors='replace')
    print(buf.encode('utf-8', 'replace').decode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
