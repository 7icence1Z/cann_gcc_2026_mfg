# -*- coding: utf-8 -*-
"""第 11 轮补：修正 §63.63.3 的表。`T` 只摊 4 条 op（不是 7 条），且 UB 只允许 c4 到 `T=4`。"""
import io, math

P = 'FACTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '§63.63.7' not in t

F_CLK, T0, LN15 = 1803.0, 3.547, math.log(1.5)
TB, US = 85.356, 584.988
M, B, AL, RG = 25757.0, 40.0, 504.0, 46.5
H, UB_RD, NOPS = 36.86, 7.4, 7.0
UB_FREE = 129280 - 81920


def sc(us):
    return 100.0 if us <= TB else 100.0 / (1.0 + math.log(us / TB) / LN15)


body = (US - T0) * F_CLK / (M / B)
ex = body - RG
cur = sc(US)
tail = H * UB_RD + 5 * UB_RD
barr = 7 * 1.04 + 2 * 1.04
chain = ex - tail - barr
popop = chain / NOPS
# 可摊：Mul×2 + Add×1 + CompareScalar×1 = 4 条；不可摊：Adds×2（被 ysTiled 铺开替代）+ GatherMask×1
AMORT, FIXED = 4.0, 3.0


def perq(t):
    return FIXED + AMORT / t


def run(t, kill_tail):
    ch = chain * perq(t) / NOPS
    tl = 0.0 if kill_tail else tail
    bd = ch + tl + RG
    us = bd * (M / B) / F_CLK + T0
    return ch, bd, us, sc(us), (sc(us) - cur) / 8.0


tmaxub = int(UB_FREE / (16.0 * AL))
rows = []
for lab, tt, kt in (('现状', 1, False), ('① `T=4` 摊链', 4, False),
                    ('①+T=8（UB 不允许）', 8, False), ('② `T=1` 只 DMA 写', 1, True),
                    ('①②③ `T=4`+DMA 写', 4, True), ('①②③ `T=8`+DMA 写（不允许）', 8, True)):
    ch, bd, us, s, dm = run(tt, kt)
    rows.append('| %s | %.2f | %.0f | %.0f | %.0f | %.1f | %.2f | %+.2f |'
                % (lab, perq(tt), ch, bd, us, s, dm * 8, dm))
TBL = '\n'.join(rows)

SEC = """### §63.63.7 🔴 修正 §63.63.3：`T` 只摊 4 条 op，不是 7 条；且 UB 只允许 c4 到 `T=4`

`[源码逐行]` `RadiusCellExact` 的 7 条 op 里**只有 4 条能摊**：

| op | 能摊 | 理由 |
|---|---|---|
| `Mul(dx²)` `Mul(dy²)` `Add(d²)` | ✅ | 纯 lane 运算，换 `tpAl` 即可 |
| `CompareScalar` | ✅ | 掩码是连续位串 ⇒ 段 `t` = 基址 + `t·al/8` |
| **`Adds(dx)` `Adds(dy)`** | ❌ | `-u.ys.GetValue(d*512+q)` 是**逐查询标量**。要摊宽就得把 `T` 个标量铺成 `T` 段向量 ⇒ 每组 `T·DD` 次 `Duplicate` ⇒ **摊到每查询仍是 `DD = 2` 条 op**。与不摊一样多。 |
| **`GatherMask`** | ❌ | 输出必须是**逐查询压实**的命中表 ⇒ 1 条/查询 |

⇒ **每查询 op 数 = `3 + 4/T`**（不是 `7/T`）。`T=1` 给 7 ✓，`T=4` 给 **4.0**（1.75×），`T→∞` 给 **3.0**（**2.33× 是硬上界**）。

**第二条硬界：UB 装不下 `T=8`。** 摊宽后要 4 份 `tpAl` 张量（`xT`、`yT`、`dist`、`term`）：
`4 × T·al × 4 B`。c4 的 UB 余量 `129280 − 81920 = 47 360 B` ⇒
**`T ≤ 47360 / (16 × 504) = %d`。** ⇒ 第 10 轮那个 `4096 // al = 8` 是**只按单张量算的**，漏了另外三份。

| 做法 | 每查询 op | 链 | 机身 | µs | 分 | 单格Δ | Δ均分 |
|---|---|---|---|---|---|---|---|
%s

⇒ **① 单独只有 `%+.2f` 均分**（上表 `① T=4`），不到项目自己的 +0.5 发炮门槛；
⇒ **①②③ 一起 `%+.2f`**（`T=4`，已取到 UB 允许的最大值）；
⇒ **`T=8` 在 c4 上不可实现**（要 `%d`，UB 只给 `%d`）。
⇒ 而第 10 轮拟合的 `c1 = 0.246/lane` 若为真（世界 B），`tpAl` 从 504 涨到 2016 **会让单价涨**，① 可能为负。

**⇒ 所以 ① 的价值是「判定世界 A/B 的仪器」，不是「+1.3 的收益」。** 我 20 分钟前给的 `+1.30` 与 `+10.32` 都作废。

""" % (tmaxub, TBL, run(4, False)[4], run(4, True)[4], int(4096 / 504), tmaxub)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t.rstrip('\n') + '\n\n' + SEC)
t2 = io.open(P, encoding='utf-8', newline='').read()
print('%s %d B lines=%d' % (P, len(t2.encode('utf-8')), t2.count('\n')))
print(TBL)
print('Tmax_ub(c4) = %d   [4096//al = %d]' % (tmaxub, int(4096 / 504)))
