# -*- coding: utf-8 -*-
"""夜间收账：v520 读数与判词、v521 撤发、v522-vslock 的 md5、死臂发现写进档案。"""
import io
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(REPO, *a)
R = lambda p: io.open(p, encoding="utf-8").read()
W = lambda p, s: io.open(p, "w", encoding="utf-8", newline="").write(s)

# ---------------------------------------------------------------- 1. v520 判词
p520 = P("ops", "radius", "v520-tab2x", "NOTES.md")
s = R(p520)
assert "## 4. 读数\n\nsid `未发`。" in s, "v520 anchor"
verdict = """## 4. 读数

sid **`6b01f52985ad43bbe0f966e7`**（03:46:49），**8/8 Pass**，名义均分 **22.60**。
逐格 µs：`19.814 / 15.994 / 76.280 / 1342.903 / 936.674 / 457.231 / 18.280 / 15.073`
（同一时刻 `tbest` = `5.600 / 4.640 / 35.377 / 103.879 / 75.487 / 58.321 / 5.973 / 4.947`
⇒ 逐格分 `24.29 / 24.68 / 34.54 / 13.68 / 13.87 / 16.45 / 26.61 / 26.68`）。

### 4.1 与 v519（02:46:37）的逐格差 —— 这就是"多跑一遍建表"的定价

| 格 | v520 | v519 | Δ µs | 说明 |
|---|---|---|---|---|
| c1 | 19.814 | 18.387 | **+1.43** | 有代价，但远小于预登记的 +4 |
| c2 | 15.994 | 15.817 | +0.18 | 噪声内 |
| c3 | 76.280 | 71.592 | **+4.69** | 同向 |
| c4 | 1342.903 | 1331.316 | **+11.59** | 同向 |
| c5 | 936.674 | 928.520 | **+8.15** | 同向 |
| c6 | 457.231 | 422.316 | **+34.92** | **+8.3%**，远超噪声 |
| c7 | 18.280 | 20.487 | −2.21 | µs 格噪声（±3） |
| c8 | 15.073 | 18.640 | −3.57 | µs 格噪声（±3） |

### 4.2 判定（按 §3 预登记逐条落）

1. **预登记的"Δ(c1) ≥ +4 ⇒ 建表是主项"不成立**（+1.43）；**"≤ +1 ⇒ 几乎免费"也不成立**。
   落在中间 ⇒ 建表在 µs 四格上值 **1~1.5 µs**，占 c1 的 19.8 µs 的 7%，
   **µs 四格那 ~18 µs 不是它** ⇒ 按预登记：**"µs 四格的每核标量活"这条线降级，别再往那里花炮**。
2. **建表在稠密格上是真钱，而且量级第一次被量出来**：Δ 随 `ntab = min(n, NB)` 单调
   （c2 0.18 → c3 4.69 → c4 11.59 → c6 34.92）。反解 ⇒ **单个表项 ≈ 17 ns**
   （c6 的 ntab=2048 ⇒ 2048×17ns ≈ 35 µs，与实测 34.92 对得上），**是 4.9 ns/项 那个旧模型的 3.5 倍**。
   ⇒ c6 有 **7.6% 的整格成本**压在"每核一次的建表"上，这是本夜唯一被真机定价的固定开销。
3. **反向动作的可行空间很小**（这很重要，别再去试）：
   `ntab` 已经是 `min(n, NB)`、写入已经是 64 位并写两项（v429），
   而"往造表位置放向量原语"有 4 次 RE 记录（int32 `Muls` / `Cast` / `ArithProgression` / `CreateVecIndex` 位置有毒）
   ⇒ **建表这条线到此为止：已知它在 c6 上值 35 µs，但没有任何已验证的减法**。

## 5. 一句话

建表被定了价（**17 ns/项，c6 值 35 µs**），但预登记的 µs 格结论落空 ⇒ 该线关闭、不回锅。
"""
s = s.replace("## 4. 读数\n\nsid `未发`。\n", verdict, 1)
W(p520, s)
print("v520 NOTES backfilled")

# ---------------------------------------------------------------- 2. v521 撤发
p521 = P("ops", "radius", "v521-pipe", "NOTES.md")
s = R(p521)
head = """> ## 🔴 撤发（04:0x，未消耗任何额度）
>
> 本包改的是 `RadiusVecGateScan`（fp32）与 `RadiusVecGateScanHalf`（fp16）里的旗标位置。
> 04:0x 复核进臂路由时发现：`RadiusRunRange` 先试 `RadiusGridScan`，而它**只在 `ubEnd > 188 KB` 时
> `return false`**（实测 164608 B ⇒ 恒返回 true）⇒ **这两个门控臂对 c1–c8 是死代码**，
> 本包改动**精确 no-op**。已 kill 掉 04:47 的武装，未发。同理 v519 的两条"定律"作废（见
> `ops/radius/v522-vslock/NOTES.md` §0 与 `build/research/armmap/REPORT.md` §13）。

"""
if "🔴 撤发" not in s:
    W(p521, head + s)
print("v521 withdrawn")

# ---------------------------------------------------------------- 3. v522-vslock md5
p522 = P("ops", "radius", "v522-vslock", "NOTES.md")
s = R(p522)
s = s.replace("__MD5__", "9E7C9E92B20D27438457CAA239BB2770")
W(p522, s)
print("v522 md5 backfilled")

# ---------------------------------------------------------------- 4. 档案 §13
p13 = P("build", "research", "armmap", "REPORT.md")
s = R(p13)
if "## 13." not in s:
    s += """

## 13. 2026-11-22 04:0x —— **两个门控臂是死代码**（本夜最贵的一次自查）

`RadiusRunRange`（fp32）的路由：

```cpp
if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {
    if (RadiusBucketScan<DD>(...)) { return; }
    if (a.n >= 256) { if (RadiusGridScan<DD,false>(...)) { return; } }
    RadiusVecGateScan<DD>(...);              // 仅在 RadiusGridScan 返回 false 时到达
    return;
}
```

`RadiusGridScan` 的 `return false` 只有两处：L1030 的 UB 静态闸（`ubEnd > 188*1024`）与
L1093（在 `#if NRC_GM_PLANE` 内，本仓不编）。实测 `ubEnd = 164608 B` ⇒ **闸恒过 ⇒ 恒返回 true**
⇒ `RadiusVecGateScan` / `RadiusVecGateScanHalf` 在本仓 8 个格子上**不可能被执行**。

### 因此作废的三条

1. **v519-ubref 的两条"定律"**（"每块加一次 `PIPE_ALL` ⇒ +6 µs，说明臂是串行化受限"；
   "删 2048×DD 次 GM 重读，c4 −0.39 µs ⇒ 稠密 ms 格不是标量受限"）——两处改动都在死臂里，
   **前者是 ±3 µs 噪声的尾部，后者什么都没删**。稠密格对"每块标量活"的敏感度**至今未测**。
2. **v521-pipe 撤发**（挪的正是死臂里的旗标 ⇒ 精确 no-op）。
3. **第 166 炮那条"c8 走 `RadiusVecGateScanHalf`"的反推**：`n >= 256 → 64` 是 no-op 只证明 c8 的 `n >= 256`，
   而进臂是"先 GridScan"⇒ c8 走的也是 `RadiusGridScan<,true>`。

### 仍然成立

- **v520 的读数是真读数**（改的是 `RadiusGridScan` 的建表段）：**建表 17 ns/项，c6 值 35 µs（+8.3%）**。
- 真正在跑的稠密循环是 `RadiusGridScan` L1183–1290，它的形状是：
  `for 块 { DataCopy(raw) → 立刻等 ; Duplicate×3 + Gather×3 ; for 查询 { Adds/Mul/... + CompareScalar
  + GatherMask + **PipeBarrier<PIPE_ALL>** + 标量读 sel } ; SetFlag+WaitFlag<V_MTE2> }`
  ⇒ 每块**一次裸露的 DMA 延迟** + 每（块×查询）**一次全排空**。这两处才是 c4/c5/c6 的账。
"""
    W(p13, s)
print("armmap REPORT §13 appended")
