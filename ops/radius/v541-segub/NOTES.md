# v541-segub —— 多批（seg）格：把 x 一次性搬进 UB，标量点读从 GM 换 UB

> **状态：未发。** 而且按下面的读数，**现在不该发**（UB 标量读在配对计时里是慢的，反序对照未取到）。
> 本包的价值目前是**仪器与语义**：seg 路（判题 c2/c8 唯一走的那条）第一次拿到逐字节对拍。

## 血统

| 项 | 值 |
|---|---|
| 基线包 | [`v511-f2cast`](../v511-f2cast/)（判题机真跑过的那一版） |
| 基线内核 md5 | `6F3411CD4322865051C8058DFD018831`（= `radius.cpp` 原文，见 `build/_mk_v541.py` 首行打印） |
| 本包内核 md5 | `31B13EA38A27D7D6F5E672440E5411D3` |
| HOST md5 | `95b4f570e607b1ed822cd2cb4d058012`（**未变** ⇒ 只动内核） |
| 生成脚本 | `build/_mk_v541.py`（一次成型，可重放） |

## §1 唯一变量

**`RadiusScanQuery` 的读地址空间：GM → UB。** 具体三处（`op_kernel/radius.cpp`）：

1. 新增 `RadiusDist2Ub<DD>(const LocalTensor<float>&, j, y0,y1,y2)` —— 与 `RadiusDist2` 的 **fp32 支逐项同形**
   （同一串 `a0*a0 + a1*a1`、`DD==3` 时 `d2 = d2 + a2*a2`）⇒ 解码/运算顺序/舍入完全一致。
2. 新增 `RadiusScanQueryUb<DD>` —— **`RadiusScanQuery` 的逐字复制**（脚本机械替换 8 处 `RadiusDist2(...)`），
   循环层次、4 路展开、`j` 升序、攒满 `k` 即停、空槽 `(-1,-1)` 收尾**全部不动**。
3. 查询循环前（`RadiusRunRange` 的 seg 段）：`n*DD*4 <= 24576` 且 `!FP16` 时，一次 `DataCopyPad` 把 `x`
   搬进 `VECCALC` 偏移 0 的 24 KB 张量，然后逐查询走 `RadiusScanQueryUb`；否则原路不动。

`diag` 不参与真包（`_pkg541A` 孪生包才用 bit2 加回旧路，见 `build/devlab/wr/wr541_ab.py`）。

## §2 为什么做它（8 格里唯一没被仪器碰过的路）

判题 c2/c8 是 `bx=2, by=2`（v538 权重解码）⇒ `args_.seg = true` ⇒ **8 格里只有这两格走逐查询标量 `RadiusScanQuery`**。
而 `driver.cpp` 原来只会造 `px=[0,n]`、`py=[0,m]` 的单批输入 ⇒ **这条路在真机上从来没被逐字节看过**（`_suite_vec` 的
29 个用例也全是单批）。本包顺手把仪器补上了：`Cell` 加 `bx/by/d`，新增 4 格
`fp32/fp16 × n=512/1024 × m=20 × K=16 × bx=2 × by=2 × D=2`。

## §3 读数（真机，`_pkg541A` = 本包 + diag 臂）

日志 `build/devlab/wr/wr511_segub_1209.txt`：

| 格 | 臂0(UB) | 臂4(旧 GM) | 配对 Δ 中位 | 方向 |
|---|---|---|---|---|
| fp32 n=512 | 24.20 | 11.88 | +17.66 | 50/50 |
| fp32 n=1024 | 49.94 | 6.70 | +43.04 | 50/50 |
| **fp16 n=512** | 30.58 | 12.48 | +24.38 | 50/50 |
| **fp16 n=1024** | 55.68 | 6.90 | +48.74 | 50/50 |

**`HASH` 行 4/4 `=d0` ⇒ 输出逐字节相同**（这是本包最硬的正面结论：UB 读孪生体语义等价）。

🔴 但 **fp16 两行是决定性反证**：`segub = (!FP16) && …` ⇒ fp16 两臂代码完全相同，却差 24~49 µs
⇒ 这个差**不是代码差**，而是"臂 0 位置"的冷启动代价（该格第一次进来的 TLB/缓存冷启）。
⇒ **本表的 Δ 不能当"UB 慢"的证据**；同理先前单臂测出的 seg 绝对耗时（25.66/43.48/31.60/55.62）也偏大。
⇒ 反序 `run 10 "4,0"` + 每格预热 2 发（已加进 `driver.cpp`）是唯一判据，**远端 12:15 起断连，未取到**。

## §4 预登记（恢复后照此判）

- 先跑 `run 10 "0,4"` 与 `run 10 "4,0"` 两列（每格已预热）：**fp16 两行的 Δ 必须回到 ±1 µs 以内**，否则仪器仍不可信，本包结案不发。
- 若 fp32 两行在**两个顺序**里都是 UB 更快，且中位 Δ ≤ −2 µs ⇒ 才谈发炮（预期判题 c2 20.5→? / c8 12.6→?，判据 = 均分 > +0.5）。
- 若 UB 不更快 ⇒ 本包**不发**，但 seg 仪器保留（后续 seg 改动都靠它）。

## §5 复现

```
python -X utf8 -B build\_mk_v541.py                     # 生成 ops/radius/v541-segub
python -X utf8 -B build\devlab\wr\wr511_mk.py build\devlab\wr\_pkg541 v541-segub
python -X utf8 -B build\devlab\wr\wr541_ab.py            # -> _pkg541A（带 diag bit2 旧路）
$env:WR_PKG='_pkg541A'; python -X utf8 -B build\devlab\wr\wr511_stage.py up|build|run 10 "0,4"
```
