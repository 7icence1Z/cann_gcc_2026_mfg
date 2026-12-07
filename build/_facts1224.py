# -*- coding: utf-8 -*-
"""补登 v859-gm8x + 改写 FACTS §12.23（把 44 改成两发互吻的 88，并记 mmad 的残余法被否）。"""
import math
import pathlib

TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
L = math.log(1.5)
V = [9.170, 7.373, 75.831, 841.490, 378.764, 387.188, 9.647, 7.963]
s = [100.0 / (1.0 + math.log(a / b) / L) for a, b in zip(V, TB)]
print("v859 mean %.2f" % (sum(s) / 8), " ".join("%.2f" % x for x in s))

# 单价反解
c4_base = 639.572
for extra, t in ((1, 667.980), (7, 841.490)):
    per = (t - c4_base) / extra
    cyc = per * 1e-6 * 2e9 / 650.0
    print("extra=%d  per=%.2f us  %.1f cyc/query" % (extra, per, cyc))
per5 = (378.764 - 302.629) / 7
print("c5 per=%.2f us" % per5)

ROW = "\t".join([
    "2026-11-25 08:59",
    "v859-probe-gm8x",
    "6b0632ee85ad43bbe0433c28",
    " / ".join("%.3f" % x for x in V),
    "**8/8 Pass prec 1**（压实 1 次 → **8 次**，幂等放大器）。c4 **+31.6%**、c5 +25.2%、c6 **−2.0%**（干净窗口没变慢 ⇒ 增量是真机制不是漂移）。"
    "与 `v858-gm2x` 互吻：+1 遍 = 28.4 µs / +7 遍 = 201.9 µs ⇒ **一次逐查询压实 = 28.6 µs ≈ 88 cycle/查询**。"
    "⇒ **子代理 xmask 的「420 cycle/查询」「151 µs」「删 5 道屏障值 36~63 µs」全部否掉**（两者都是残余法反解，本仓纪律禁止据此下注；"
    "屏障单价 §12.21 已直测 = 1.04 cycle ⇒ 5 道 × 650 查询 = 1.7 µs）。",
    "",
])
p = pathlib.Path("build/shotlog.tsv")
t = p.read_text(encoding="utf-8")
while t.endswith("\n\n"):
    t = t[:-1]
assert t.endswith("\n") and "6b0632ee85ad43bbe0433c28" not in t
assert len(ROW.split("\t")) == 6
p.write_text(t + ROW + "\n", encoding="utf-8", newline="")
print("rows", len(p.read_text(encoding="utf-8").strip().split("\n")) - 1)

ADD = """
### 12.24 ★★★ 2026-11-25 09:0x：**两发放大器把「逐查询压实」定价为 28.6 µs / 88 cycle —— 残余法（420、151 µs、删屏障 36~63 µs）全部作废**

同血统（`v848`）、纯净变量（`RadiusCellExact` 里那条 `GatherMask` 多跑 N 遍，纯函数+同 dst ⇒ 逐字节等价），**两发互吻**：

| 发 | N（额外遍数） | c4 µs | c4 增量 | 反解单次 | c5 增量 | c6（干净窗） |
|---|---|---|---|---|---|---|
| `v848` 基线 | 0 | 639.572 | — | — | — | 395.271 |
| `v858-gm2x` | 1 | 667.980 | +28.408（+4.44%） | **28.4 µs** | +10.384 | 382.284（−3.29%） |
| `v859-gm8x` | 7 | 841.490 | +201.918（+31.6%） | **28.85 µs** ✓ | +76.135（10.88/遍） | 387.188（−2.04%） |

⇒ **一次逐查询压实 = 28.6 µs**；c4 每核 650 查询 ⇒ **88 cycle/查询**（`al ≈ 256` lane ⇒ **≈0.34 cycle/lane ≈ 2.9 lane/cycle**，
与 `docs/research/vector_api.md` 的「5 lane/cyc」同量级、与 `AGENTS §0.1` 的 0.62 相差 4.7×）。

**两发 c6 都变快（−2~3%）**，而 c6 是全仓唯一 <1% 重复性窗口 ⇒ 8× 的增量不是窗口漂移，是真机制。这一条是本结论的对照。

#### 被否掉的三条（都是**残余法**反解的产物，本仓纪律明文禁止据此下注）

| 说法 | 出处 | 实测 | 怎么错的 |
|---|---|---|---|
| 压实 ≈ **420 cycle/查询** | `build/xmask/REPORT.md` §0（`F=1445` 减去引擎/屏障/GetValue/命中段） | **88** | 把没量到的 480 cycle/查询 全倒进了"压实"这个桶 |
| 「删 5 道屏障值 **36~63 µs**」 | 同上 §5 | **≈1.7 µs** | 屏障单价 §12.21 已直测 **1.04 cycle**；5 道 × 650 查询 = 3250 cycle |
| 「压实地板 175 µs / `Scatter` 能白赚 460 cycle」 | §12.23 初版（我写的） | **无此项** | 同上，且 `al` 是 256 lane 不是 2048（§12.23(2) 已改） |

**⇒ 教训写进纪律（比结论重要）：凡"总量 − 已测项"的份额，一律先做一次**放大器**（把该操作多跑 N 遍）把它单独定价，N ≥ 7 时单价必须落在噪声之上。**
本仓今晚两组放大器（`v836` 屏障 8 道、`v859` 压实 8 遍）都只花了 1 发，且都把残余法推翻了一个数量级。

#### 那么 c4 的 1445 cycle/查询花在哪

直测/可信项（cycle/查询，c4）：压实 **88** + `GetValue` ~34 + 屏障 2 道 ~2 + 命中段（标量逐命中 `GetValue`+`SetValue`）~350~450
⇒ 合计 ~500~570，**与 1445 还差 ~880 cycle**。
这 880 最可能落在**"窄向量固定税"**：`al=256` lane 的每条向量指令（`Adds/Mul/Add/CompareScalar`，D=2 共 5 条）
都有 ~60 cycle 的**固定启停开销**（256/2048 只填 12.5% 宽度）⇒ 5 × 60 ≈ 300，再加 5 道 `PipeBarrier<PIPE_V>`。

**⇒ 这就是 query-tile 的着力点：把 8 个查询（8 × 256 = 2048 lane）拼进同一批指令，固定税摊 8 倍。**
预期（子代理 xmask §4 的独立估算，与本账一致）：**c4 639 → ~473 µs（5.5× tbest）、+0.73 均分**。
**`7.6×` 能被 query-tile 破到 `5.5×`；再往下被"每查询一次压实的 88 cycle + 命中段 350"挡住，结构地板 ≈ 3.6×。**
"""
f = pathlib.Path("FACTS.md")
ft = f.read_text(encoding="utf-8")
assert "### 12.24" not in ft
if not ft.endswith("\n"):
    ft += "\n"
f.write_text(ft + ADD, encoding="utf-8", newline="\n")
print("FACTS", len(f.read_text(encoding="utf-8").encode("utf-8")))
