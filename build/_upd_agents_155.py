# -*- coding: utf-8 -*-
"""把 AGENTS.md §0 头条替换到「第 155 炮」（并顺手把 153/154 炮的过程块压成一行指针，腾预算）。
只动 §0 的头部块：从 `## 0. 一句话现状` 到 `> ## 🕘 以下为历史截面` 之前。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, 'AGENTS.md')
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
n0 = len(t.encode('utf-8'))

A = u'## 0. 一句话现状'
B = u'> ## 🕘 以下为历史截面'
i = t.index(A)
j = t.index(B)

NEW = u'''## 0. 一句话现状（**2026-11-20 08:57：第 155 炮 `v361-fp16grid` 真机 8/8 Pass —— fp16 稠密臂真机成立，c7 快 1.79×，衍生均分 23.17**）

> # 🚀🚀 第 155 炮：**fp16 稠密臂拿下** ⇒ 均分 **22.40 → 23.17**，c7 **62.245 → 34.871 µs（1.79×）**
>
> 台账 **155 炮**。**最好的一发 = 第 155 炮 `v361-fp16grid`**（sid `6aff9b0585ad43bbe07521f7`，08:57:41，**8/8 `Pass`**）。
> 第 154 炮 `v360-lown`（8/8，均分 22.40）为对照；第 144 炮是统一基线（15.68）。
>
> | 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
> |---|---|---|---|---|---|---|---|---|
> | 第 155 炮 µs | 41.447 | 20.353 | 94.685 | 1571.234 | 1026.263 | 595.412 | **34.871** | 14.017 |
> | 第 154 炮 µs | 38.775 | 19.167 | 92.300 | 1577.260 | 1020.770 | 607.477 | 62.245 | 17.550 |
> | 第 155/154 | 1.07× | 1.06× | 1.03× | 0.99× | 1.005× | 0.98× | **0.56×** | 0.80× |
> | 官方 `tbest` µs（**实时**） | 7.087 | 5.350 | 53.134 | 223.071 | 125.519 | 112.717 | 7.107 | 5.177 |
> | `t/tbest` | 5.85× | 3.80× | **1.78×** | 7.04× | **8.18×** | 5.28× | 4.91× | 2.71× |
> | 逐格衍生分 | 18.67 | 23.28 | **41.24** | 17.20 | 16.18 | 19.59 | 20.31 | 28.93 |
>
> 衍生均分按实时 tbest = **23.17**；同刻 tbest 下第 144 炮 = 15.68 ⇒ **+7.49**（`build/_read_shot.py latest` 现算）。
> **报账逐格列 `t/tbest` 绝对变化，不许只报均分。**
>
> ## ✅ 第 155 炮判下的能力（唯一变量 = fp16 稠密臂）
>
> 唯一变量 = `RadiusGridScan` 加 `template <int DD, bool FP16>`：fp16 块载入用
> `DataCopy(rawH, gxh[nbase*DD], nfh)`（**32 B = 16 half 粒度**）+ `Cast(raw, rawH, RoundMode::CAST_NONE, al*DD)`，
> y 行解码走**原标量函数** `RadiusHalf2Float`（指针必须 `__gm__ uint16_t *`，抄 v361 真机形态）。
>
> 1. **fp16 稠密臂真机成立**（8/8）：`Cast` 载入 + 交错 `Gather` + `CompareScalar` 全链可用 ⇒ **fp16 算力线打通**，
>    v364（fp16 多批臂）因此可以发。
> 2. **c7 是 fp16 单批**（此前 8.58× 最烂），换稠密臂后 **1.79×**；它同时证明 `n ∈ [256,2048)` 的小 case 也吃得下造表开销。
> 3. **c3/c5（同样 fp16 单批）构造性 no-op**：94.685/1026.263 基本不动 ⇒ 它们本来就在稠密臂里、已贴 roofline。
> 4. **c1 涨 6.9%、c8 降 20%、c2 涨 6%**：±10–20% 是 kernel 体积/UB 布局效应（本文件 §5 第 5 条），**不做归因**。
>
> ## 🔊 剩余病灶（第 155 炮后重排，worst→best）
>
> `c5 8.18× > c4 7.04× > c1 5.85× > c6 5.28× > c7 4.91× > c2 3.80× > c8 2.71× > c3 1.78×`
>
> - **c4/c5/c6/c3 贴向量 roofline**（0.156 cycle/元素 = 9–10 条指令 ÷ 64 lane）。
>   ⛔ **`MulAddDst`/FMA 融合已判死、不许重做**：`refs/others/1_submission_1060506pinv/.../linalg_pinv.cpp:80` 有真签名，
>   但 FMA 单次舍入会改 `d2` 末位 ⇒ 大 E 格（c4 约 5.6e8 次判距）**期望 ~50 个边界翻判** ⇒ 必 WA。
> - **裁剪这条路对 c4/c5 关闭**（硬推论见下：下标序点云 + 置换装不下大 n）。
> - **c2/c8 = 多批标量臂**（`a.seg`，`RadiusScanQuery` 逐点，~15–40 cycle/点，是向量路径的 ~100×）
>   —— **c2 与 c8 是同 shape 只差 dtype（c2 fp32 / c8 fp16）**，证据 [`v343-tinypro/NOTES.md`](ops/radius/v343-tinypro/NOTES.md) §3.2。
>   ⇒ 多批这条线是眼下最大的一块：第 156/157 炮就是它。
> - **c1 5.85×**：单批 fp32 已是稠密臂，`m·n` 很小（E₁ = 2400 槽）却读 41 µs ⇒ **固定开销性质未明**；
>   第 156/157 炮的读数会顺手裁决"c1 到底是不是多批"（若是，走新臂会显著掉；若不是，则另有固定开销）。
>
> ## 🎯 在飞与已就绪
>
> | 炮 | 包 | md5 | 目标格 | 状态 |
> |---|---|---|---|---|
> | 156 | [`v363-wrapvec`](ops/radius/v363-wrapvec/NOTES.md) | `52DDD4BD4930EC5472EA8243F8101930` | **c2**（fp32 多批） | **已武装 09:28:10** |
> | 157 | [`v364-wrapvec-half`](ops/radius/v364-wrapvec-half/NOTES.md) | `C47F5ABF10AF28AA41DDE20EEC643250` | **c8**（fp16 多批） | 建好、门禁 PASS、待发 |
>
> 两包同一机制：`RadiusWrapScanVec<DD[,FP16]>` —— 两段 `[xb,p0end) ++ [lo,p1end)` 块升序 × 32 位 LSB 掩码字 × `g ∈ [lo,hi)` 过滤，
> `_wv_equiv.py` 400 组随机配置 **5259253 点 0 差异**。基础 = 第 155 炮那一版（血统必须跟最新的，否则白丢 c7）。
>
> ## ⛔ 已作废的前提，不要再引用
>
> ① 「`CompareScalar` 要 256 B 对齐」= 假；② 「稠密压实族真机不可用」= **假**（`GatherMask` 已脱罪，`CreateVecIndex` 仍是唯一嫌疑）；
> ③ **「块 AABB 预筛能裁剪」= 假**（下标连续分块 ⇒ 跳过率恒 0.000，`build/_boxmodel*.py`、[`v357-boxskip/NOTES.md`](ops/radius/v357-boxskip/NOTES.md) §7）；
> ④ 「FMA 融进 `d2`」= 必 WA（舍入）。**硬推论**：想裁剪必须先在 UB 做空间置换，而置换装不下大 n（`M·K ≤ 4e6` ⇒ c4/c5 `n ≥ 15200`）。
>
> ## 六条硬事实（第 155 炮后更新）
>
> ① c4/c5/c6/c3 的病是 `M·n`，向量侧已贴 roofline ⇒ 剩余差额不是调参能拿的（**每格仍需各自的动作，不许顺延**）。
> ② **c2/c8 = 多批标量臂**（同 shape 只差 dtype）⇒ 第 156/157 炮直打它。
> ③ c1（41 µs，E₁ = 2400）**固定开销性质未明**，第 156/157 炮的读数可顺手裁决其是否多批。
> ④ **`CreateVecIndex` 仍是唯一未脱罪嫌疑**（`GatherMask` 已脱罪）。`WholeReduceSum`/`CumSum`/`Select`/`ReduceSum` 从未证过。
> ⑤ 进臂路由（现行）：fp32 `!seg` → 稠密臂（`n ≥ 256`）→ `RadiusVecGateScan`；fp16 `!seg` → 稠密 fp16 臂（`n ≥ 256`）→ `RadiusVecGateScanHalf`；
>    `seg`（多批）→ 第 156 炮起的 `RadiusWrapScanVec`；`!seg && qblk > 0` → `RadiusRunRangeBlocked`；其余逐查询标量 `RadiusScanQuery`。
> ⑥ 写端（`RadiusPut`）**一字未动**，随 `m·K`（≤4e6 槽）增长，是 c4/c5 降到 2× 附近时的下一层瓶颈。
>
> **发炮纪律**：过夜窗口相邻两发 **≥ 30 min**，按**上一发真实时刻**算。**宁可空过窗口，也不发已知会负的机制。**
> **AscendC 调用签名一律逐字抄「本仓真机编过的那一版」（`v361` / `v355` / 官方 265 行），不抄桩、不凭记忆。**
> **「真机编过」≠「真机跑过」**：`_syn342.py` 用自写 shim，本地**没有**任何 CANN 头 ⇒ 它只证明语法。
> `RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim 从不编译向量段 ⇒ **S1–S6 全绿不证明真机能编过**（每次改向量段必须另跑 `build/_syn342.py`）。
> 剩余额度约 **31 发**（11-20 已用 19 发：137–155）。

---

'''

t2 = t[:i] + NEW + t[j:]
bad = [(k + 1, c) for k, c in enumerate(t2) if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad[:5]
assert '\r' not in t2
data = t2.encode('utf-8')
if len(data) > 65536:
    sys.exit('OVER BUDGET: %d B' % len(data))
io.open(P, 'wb').write(data)
print('AGENTS.md %d -> %d B  (%+d), budget 65536, headroom %d' % (n0, len(data), len(data) - n0, 65536 - len(data)))
