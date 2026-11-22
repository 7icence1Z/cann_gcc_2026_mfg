# v552-entry-ret —— entry-split 探针（d4（取 tiling 前 return，天花板））

> 零判题额度实验包，**不发炮**。唯一用途 = 在 devlab 真机上把「µs 级固定入口成本」拆开。
> 包内 sid：**未发**。

## 1. 血统

整目录复制自 [`ops/radius/v551-segwide`](../v551-segwide/)，只改 `op_kernel/radius.cpp` 末尾的
`radius()` 函数体（`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);` 之后到文件末尾）。

| 文件 | 源 md5（CRLF→LF 归一） |
|---|---|
| `CMakeLists.txt` | `4b962bf68579a72538511404c5ee7ebf` |
| `op_host/CMakeLists.txt` | `156a767197b79d52b68aaaed30bce2d7` |
| `op_host/radius.cpp` | `8c80f94c845fdd5418c2f08b4bf946e2` |
| `op_kernel/CMakeLists.txt` | `a24f638f4d4a7bcc75a0c6b287d9dc67` |
| `op_kernel/radius.cpp` | `ff5774b6abf4eb3689da3ded1d16dea2` |
| `op_kernel/radius_tiling.h` | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | `617ecda0a215f355f7493123eb2fefc3` |

## 2. 唯一变量

在 `GET_TILING_DATA_WITH_STRUCT` **之前** `return`（不取 tiling；只留 `KERNEL_TASK_TYPE_DEFAULT` / `REGISTER_TILING_DEFAULT`），尾段用常量 `w[i]=0xA5A5A5A5^i` 走同一段指纹+落盘。

**未改**：`op_host/`、`radius_tiling.h`、`tiling_key_radius.h`、`CMakeLists.txt` 全部逐字节。
**三臂共用尾段**：把 12 个 tiling 字段折成 4×int64 写进 `out[0..4)`（三臂同一段代码）
⇒ ① 计时差只反映 tiling 取得方式；② A 与 B 的 OUTBIN 必须逐字节相同（证明 UB 解码正确）。

## 3. 判据

- 语义：本包**故意不写正确输出**（`verify=FAIL` 是预期，不是 bug）。A/B 的 `OUTBIN` 必须
  逐字节相同；不同 ⇒ UB 解码错，B 臂无效。
- 计时：同一 fixture（`n=4096 m=20 K=32 D=2 bx=by=2 fp32`），配对中位数，每臂 ≥10 轮 × 30 reps。
  - `v553 − v552` = 现状 tiling 取得（`memcpy` from `__gm__`）的价格；
  - `v554 − v552` = 一次 `DataCopy` 64 B 的价格；
  - `v554 < v553` 且差 ≥ 1 µs ⇒ H1 命中，第一刀成立。
- 反证条件：`|v553 − v552| < 1 µs` ⇒ 15 µs 里 tiling 读不是主项，H1 死，转 H3。

## 4. 复现

```
$env:WR_PKG='D:\cann_gcc_2026_mfg\ops\radius\v552-entry-ret'
python -X utf8 -B build\devlab\wr\wr511_stage.py up
python -X utf8 -B build\devlab\wr\wr511_stage.py build
python -X utf8 -B build\_entrysplit\ship.py compile4
python -X utf8 -B build\_entrysplit\ship.py run4 <pk> c2n4096 30 2
```
