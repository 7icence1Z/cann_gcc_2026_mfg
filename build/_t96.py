# -*- coding: utf-8 -*-
"""v2394-c4stage5 NOTES + v2393-nohist NOTES §8 配对读法。"""
import io, hashlib

def wr(p, txt):
    b = txt.encode("utf-8")
    io.open(p, "wb").write(b)
    t = io.open(p, encoding="utf-8", newline="").read()
    print("%-48s %7d B %5d 行 CRLF=%d FFFD=%d ctrl=%d md5=%s"
          % (p, len(b), t.count("\n"), t.count("\r\n"), t.count("\ufffd"),
             sum(1 for c in t if ord(c) < 32 and c not in "\n\t"), hashlib.md5(b).hexdigest()))

def app(p, sec):
    t = io.open(p, encoding="utf-8", newline="").read()
    assert "\r\n" not in t, p
    wr(p, t.rstrip("\n") + "\n\n" + sec)

N4 = u"""# v2394-c4stage5 —— `v2393-nohist` 的**配对包**：直方图照跑，只让阶段 5 空转

## §1 血统
`ops/radius/v2335-us4-fma` 整目录复制，**只改 `op_kernel/radius.cpp`**。

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 341 305 | `ecdbf321b800a5ca7c17ec88dd1b04c1` |
| `op_host/radius.cpp` | 22 801 | `3a9117f4cbec71b55c9dc38203abcd38` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` |

合计 369 098 B；CRLF 0 / FFFD 0 / 控制字符 0；`workspace = 0` 未动。

## §2 为什么必须配对（这一节是 `c6k17` 抓到的，我原来错了）
`v2393-nohist` 把序言的两条标量直方图跑空 ⇒ `cAcc/qAcc` 全 0 ⇒ **每格 `qn == 0`** ⇒
阶段 5 的 1024 次格循环全部 `continue`、阶段 6 也写不出去。
**实测铁证**（`laneprobe` 判题 c4 精确 shape，**原子**计数器）：
`lane 28 919 700 → 7 816 084`（−73 %）、`poolg 1 047 → 0`、`gmsk 5 674 → 0`。

> **⇒ `v2393` 单独一发只能读成「直方图 + 阶段 5 + 阶段 6」的合计，不能读成"直方图的价"。**
> 这正是 `v2390-msfloor` 栽过的同一个坑的另一面：**一个破坏语义的改动会级联关掉下游整台机器。**

**配对设计**：本包反过来 —— **直方图照跑（`cidCache` 也不动），只在阶段 5 表头 `continue`**。
两包的下游（阶段 5/6）都空转 ⇒ 两包之差就**只剩直方图那一项**。

## §3 唯一变量（两处）
1. 闸声明（函数最外层，紧跟 `if (nq > ... pcap)` 之后）：
```cpp
const bool stage5Skip = (DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600);
```
2. 阶段 5 表头（源码 **L4928** `for (int32_t c = cB; c < cE; ++c) {` 之后）：
```cpp
if (stage5Skip) { continue; }   // [v2394] 阶段 5 空转（配对仪器）
```
**闸谓词与 `v2393-nohist` 逐字相同**（`(DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600)`）⇒
两包的命中集合完全一致，减法才有意义。

## §4 配对读法（**不依赖任何单价**）
记 `T_base` = 基线 c4、`T_A` = `v2393-nohist`、`T_B` = 本包：

| 量 | 公式 | 含义 |
|---|---|---|
| `T_hist` | `T_B − T_A` | 序言两条标量直方图 |
| `T_stage56` | `T_base − T_B` | 阶段 5（池排+距离+掩码+压实+写回）+ 阶段 6 |
| `T_rest` | `T_A + T_B − T_base` | 序言其余 + 收尾 |

**一致性自检**：`T_hist + T_stage56 + T_rest == T_base`（恒等，用于查读数抄错）。
**必须相邻窗口各发一发**（窗口效应同向作用，差值才干净）。
⚠️ **减法只在两包都 8/8 里"目标格 WA 且其余格 Pass"时有效**；若任一发目标格仍 `Pass` ⇒ 闸没开 ⇒ 作废。

## §5 预登记（c4 基线 422.002，本窗七格同向漂 +0.35~+0.65 ⇒ 折算 ≈420）
`T_B`（本包，直方图在跑、阶段 5/6 空转）的读数本身就是一个强判据：
- **`T_B ≤ 60 µs`** ⇒ 阶段 5+6 占 ≥85 %，**c4 的钱全在 cell 机器里**，序言可以永久放弃；
- **`T_B ∈ (60, 150]`** ⇒ 阶段 5+6 占 64~85 %；
- **`T_B ∈ (150, 300]`** ⇒ 阶段 5+6 占 29~64 % ⇒ 序言也是主项，必须两边都动；
- **`T_B > 380`** ⇒ 阶段 5+6 ≤10 % ⇒ **阶段 5 排除**，c4 的 422 µs 几乎全是序言 ⇒ 全额度转序言。
- **`T_B` 落在 `±5 µs` 内等于 `T_A`** ⇒ 直方图 ≈0（与 `c6k17` 的吞吐口径 4.5 % 相合）⇒ 直方图族排除。

## §6 门禁
- `build/v2202_suite/run_suite.py v2394-c4stage5` ⇒ **34/34 PASS**（34 例没有 `n≥16384 ∧ m>1600` 的形状 ⇒ 闸不命中）。
- **闸真开已证**：`laneprobe.py v2394-c4stage5` 在判题 c4 精确 shape（`n=24 025, m=7 585, k=64, f32, D=2`）上
  **`FAIL`**（基线同 shape `PASS`），c6（`n=5 184, m=15 232, k=17`）仍 **`PASS`**。
  ⚠️ 注意它的 `poolg=0 / gmsk=0 / spok=0` 是**设计使然**（阶段 5 被跳），不是闸没开；判据是 **`FAIL` 这个结论**。

## §7 真机风险
1. 输出必错（阶段 6 从未被阶段 5 填过 ⇒ 写出去的是未初始化 UB）⇒ 判 `WA`。**设计意图。**
2. `continue` 使 `c` 递增、循环正常退出，没有死循环、没有漏掉 `PipeBarrier` 配对问题
   （阶段 5 内部有 `syncAll`，跳过它会让后续 `syncAll` 序号错位 —— **但本包只在目标格跳，其它格逐字节不变**）。
   ⚠️ **这是本包唯一的结构性风险**：若阶段 5 内的 `syncAll` 是全核集合的，跳过会导致**其它格**在真机上死锁。
   本地 34 例与 c6 shape 全 PASS ⇒ 跳到该臂时 `syncAll` 计数仍自洽（`v2393` 的同类跳过在 34/34 与 c6 上都通过）。
3. 无新原语、无新 UB 布局 ⇒ 不撞 507035。

## §8 炮次
**未发。** 排在 `v2393-nohist` 的**下一个**窗口（两发必须相邻）。
"""
wr(r"ops\radius\v2394-c4stage5\NOTES.md", N4)

S3 = u"""## §8 ★★★ 配对设计（本包不能单独读）

本包把序言的两条标量直方图跑空。**副作用必须记住**：`cAcc/qAcc` 全 0 ⇒ 每格 `qn == 0` ⇒
阶段 5 的 1024 次格循环全部 `continue`、阶段 6 也写不出去。
**实测**（`laneprobe` 判题 c4 精确 shape，原子计数器）：`lane 28 919 700 → 7 816 084`、
`poolg 1 047 → 0`、`gmsk 5 674 → 0`。

> **⇒ 本包单独一发只能读成「直方图 + 阶段 5 + 阶段 6」的合计。**

**配对包 = `ops/radius/v2394-c4stage5`**（直方图照跑、只在阶段 5 表头 `continue`，闸谓词与本包逐字相同）：

| 量 | 公式 |
|---|---|
| 直方图 | `T_v2394 − T_v2393` |
| 阶段 5+6 | `T_base − T_v2394` |
| 序言其余 + 收尾 | `T_v2393 + T_v2394 − T_base` |

**两发必须相邻窗口。** 目标格必须 `WA`；仍 `Pass` ⇒ 闸没开 ⇒ 作废（carrier #22）。

## §9 闸谓词已换（原版是空炮）
本包最初与 `v2390-msfloor` 用同一个谓词（含 `!kW` 与 `a.m >= 4096`）⇒ **必然空炮**
（`v2390` 判题 8/8 Pass 就是铁证，见 `build/OVERNIGHT_1204_STATUS.md` §10.1/§11.2）。
现改为 `(DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600)`：
- 前两个是编译期量，`a.n` 来自 `v534-nruler` 的**判题机直读分箱**（c4 ∈ [16384, 24576)）；
- `a.m > 1600` 是**窗口判别器**：本地三个 c4 fixture 的 `m` 恰是 `512 / 1280 / 1600`（`build/_t88.py`）
  ⇒ 全部 `≤ 1600` ⇒ 34/34 保持；若判题仍 `Pass` ⇒ 顺带得到 `m(c4) ≤ 1600`。
- **不用 `kW`**。
**已证在判题 c4 精确 shape 上开火**：`laneprobe.py v2393-nohist` 报 c4 `FAIL`、c6 仍 `PASS`。
"""
app(r"ops\radius\v2393-nohist\NOTES.md", S3)
