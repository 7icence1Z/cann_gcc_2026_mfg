# -*- coding: utf-8 -*-
import io, hashlib

P = r"build\VERDICTS_1204.md"
t = io.open(P, encoding="utf-8", newline="").read()
assert "\r" not in t
assert t.rstrip("\n").endswith("今晚四连零的共同病根就在这里。"), repr(t[-60:])

ADD = u"""## 20. query-tile 也不立项 —— 而且否决它的是一发已经跑过的 A/B

`build/qtile_DESIGN.md`（18 138 B / 202 行 / md5 `1170ef12`）的判决。**这是 `AGENTS §0.2` 记的「还开着的两条」里最后一条。**

### 20.1 决定性证据：`v2378` 本身就是 `Tb` 4→16 的对照

| 发 | c4 走的臂 | 批宽 | c4 µs |
|---|---|---|---|
| `v2378-csrgate` `USE_CSR=1` | CSR（`RadiusGlobalCSR`） | `TbB ≤ 16` | **415.409** |
| `v2378-csrgate` `USE_CSR=0` | cells（`RadiusCellExactFast`） | `Tb ≤ 4` | **422.002** |

同发其余五格 A/A 内控**全部向上**（+0.11 / +0.33 / +0.44 / +0.60 / +2.46）⇒ 那一发的窗口更冷，不是更热。
⇒ **批宽 4→16 兑现 −1.6 %。**

而 query-tile 的模型上界是 **−18.7 %**（`Δ = 3·3 890/16 = 729 cycle/查询`，3 890 → 3 161，c4 单格 18.20 → 20.07 分 = **+1.87**）。
**⇒ 模型说够，实测说零，差 11 倍。这个差值就是 `A_effective ≈ 0`。**

**物理上自洽**：批宽能摊的只有「一块 DMA 喂更多查询」；而**每查询仍要对这一块付 `al` lane 的距离运算**，
工作量随查询数**线性**长。`1 317 cycle/次块访问` 是**向量工作量**、不是 DMA 事务，按 `(查询 × 块)` 付
（这正是 `AGENTS §0.7(e)` 那条分母规则）。

### 20.2 另外三条独立否决（任一条单独成立即可）

1. **没有任何一条臂真的到 16。** 三处批宽全被钳住：`RadiusCellExactFast` **L1924–1926** `if (Tb > 4) { Tb = 4; }`
   （cells 臂，c4/c5）；`RadiusSmallDirect` **L2584** `Tb = (NBB/as > 4) ? 4 : NBB/as`（µs 四格）；
   只有 `RadiusGlobalCSR` **L5128–5129** `if (TbB > 16) TbB = 16;` 到 16。⇒ **cells 臂上「骨架/16」实为「骨架/4」。**
2. **任务书点名的 `L5106–L5243` 在判题机上是死代码。** `RadiusGlobalCSR` 签名在 **L4198**、四个显式实例化在 **L5665–5668**，
   该段确在它体内；而 `v2378`（sid `6b11c9cf85ad43bbe03efb2b`）的判决是这一整族臂**从没在判题机上执行过**。
   在死代码上做设计 = `v1290-qtile8` 的失败形态复刻。
3. **`Tb = 4` 是 UB 容量的因变量**（`T_max = min(4, 4096//al)`；`yy0[4]/yy1[4]/yy2[4]` 在 **L2606**），
   抬到 16 必须重排 UB 布局，而 UB 瘦身这条路 `v2354-ubal` 已实测 **−0.90**。

附：`v2377-c4qtile` 已被取消过两次（`_v2378_verdict.py:50` 因「每查询一次 V→S 的前提不存在于任何路径」；
`verdicts_10a.py:48` 因「V→S 只有 4.2 %」）。

### 20.3 ⇒ 四个轴全部封口，终局盘点

| 轴 | 状态 | 封它的读数 |
|---|---|---|
| **压地板** | 封 | µs 四格已贴 `t0(20)+prep = 6.471`（c2 只高 0.34 = 5 %）；`t0` 在 B=1..20 之间**从未测过**且通道不允许测（§19） |
| **换算法族** | 封 | cells 臂已是同炮 A/B 的 2.05×/2.90× 胜利；CSR 臂在判题机上没执行过；**query-tile 实测 1.6 % ≪ 需要 25 %** |
| **压算法** | 封 | c3 算术重排被编译器消除（§2.3）；排序已定价且不在 c4 臂上（§18.2） |
| **逐格特化** | 封 | `Gs`/`gsC` 双读数负（§18.8）、`cap` 族 `[v2121]`、`spOK` 族 `v2382`、`k&7` 门、`segGate` 全闭 |

### 20.4 剩下的那一个病人（写清楚，但今晚不建包）

八格要 70 分必须**全部** ≈ 1.19×`tbest`；c2/c8 的目标（5.31 / 5.55）**低于我们自己的地板 6.471**，
c4/c5/c6 分别要 −77 % / −63 % / −80 %。

`tbest` 的 629 cycle 与我们的 3 890 之间那 **3 261 cycle**，**不在任何"每查询一次"的构件里** ——
V→S 4.2 %、排序 33 %（且不在 c4 臂上）、池守恒、`Gs` 守恒、批宽 1.6 %、算术 8 %，全部已定价或已实测。

⇒ **唯一还没被排除的形态**：`al × nb` 这个乘积被**付了两三遍**。
判它只需要一次**本地**读数（不需要判题通道）：数 c4 每格「块访问实际写了多少 lane、读了几次、
`GatherMask` 输出有没有被二次扫」，并要求它整除 `n_elem` 自校验。

**⇒ 这就是下一个会话的第一件事，也是今晚能诚实交接的最远点。**
**⇒ 在此之前，这条线上没有任何一发值得建包** —— 连续低于 +0.5 的计数已是 2/3（`v2373`、`v2382`），
再发一发不达标的性能炮就会触发停止条件，而按 §20.3 我们现在**没有任何一个 ≥+0.5 的候选**。
"""

t2 = t.rstrip("\n") + "\n\n" + ADD
io.open(P, "w", encoding="utf-8", newline="\n").write(t2)
b = io.open(P, "rb").read()
t3 = b.decode("utf-8")
print("VERDICTS bytes=%d lines=%d crlf=%d FFFD=%d ctrl=%d md5=%s"
      % (len(b), t3.count("\n"), t3.count("\r\n"), t3.count(u"\ufffd"),
         sum(1 for c in t3 if ord(c) < 32 and c not in "\n\t"), hashlib.md5(b).hexdigest()))

# ---- 同步更新交接块的「下一步」----
Q = r"build\OVERNIGHT_1204_STATUS.md"
s = io.open(Q, encoding="utf-8", newline="").read()
assert "\r" not in s
s = s.replace(u"## 3. 那个 5× 的缺口 —— 明天的第一个动作", u"## 3. 那个 5× 的缺口 —— 但分解它的通道已经证明不存在（见 §7）")
s = s.rstrip("\n") + u"""

## 7. 收尾补记（05:5x）：两条路当天就被判死，四轴全封

**`stagetimer` 判决：判题通道没有分阶段分解的能力。**
判题机上没有数据落点（`out` 不许改、`workspace` 必须 0、tiling offset ≥ 48 不搬运、插桩指针恒 `nullptr`），
唯一活通道是把值编码成时间，而回执分辨率 0.05 µs ≈ 90 cycle、编码器 4.2 cycle/迭代 ⇒ 一次读数 ±21 迭代；
`GetSystemCycle` 在判题机上**零先例**（只有 devlab 910B2 有）。
⇒ **6 个阶段最少 6 发，单包阶段计时仪器不存在；而"截断一个阶段再量 µs"必然改结果 ⇒ WA，而 WA 的 µs 不是速度数据点。**
报告：`build/stagetimer_REPORT.md`（17 364 B / md5 `72974cc2`）。

**`qtiledesign` 判决：query-tile 不立项，否决来自一发已有的 A/B。**
`v2378` 本身就是 `Tb` 4→16 的对照：CSR 臂（`TbB ≤ 16`）**415.409 µs** vs cells 臂（`Tb ≤ 4`）**422.002 µs**
⇒ **批宽 4→16 兑现 −1.6 %（噪声内），而模型上界 −18.7 % ⇒ `A_effective ≈ 0`。**
原因是每查询仍要对同一块付 `al` lane 的距离运算，工作量随查询线性长。
另：cells 臂 `Tb` 被 L1924–1926 钳在 4；任务书点名的 `L5106–5243` 是判题机上的死代码；`Tb=4` 是 UB 容量因变量。
报告：`build/qtile_DESIGN.md`（18 138 B / md5 `1170ef12`）。

**⇒ 四个轴（压地板 / 换算法族 / 压算法 / 逐格特化）现在全部有实测封口**，明细见 `VERDICTS_1204.md` §20.3。
**⇒ 这一夜之后再没有"参数级"的候选。** 剩余唯一未被排除的形态是「`al × nb` 这个乘积被付了两三遍」，
判它只需要一次**本地**读数（不需要判题通道），是下个会话的第一件事，见 `VERDICTS_1204.md` §20.4。
**⇒ 在那之前不许再发性能炮**：止损计数 2/3，且手里没有任何 ≥ +0.5 的候选。
"""
io.open(Q, "w", encoding="utf-8", newline="\n").write(s)
b2 = io.open(Q, "rb").read()
s2 = b2.decode("utf-8")
print("STATUS   bytes=%d lines=%d crlf=%d FFFD=%d md5=%s"
      % (len(b2), s2.count("\n"), s2.count("\r\n"), s2.count(u"\ufffd"), hashlib.md5(b2).hexdigest()))
