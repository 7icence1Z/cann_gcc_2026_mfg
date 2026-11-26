# v875-lay3072 —— 纯布局发（两发拆分的第一发）

## 血统

- 父包：`v870-slim-mech`（`op_kernel/radius.cpp` 131 316 B，md5 `04D9720CD00CDCC59E1D0FC2E75D74BB`，判题 **32.497**）
- 本包：133 229 B，md5 `1BE95597AA323D4A9B4D25BDF929A555`，CRLF **0 处**
- 相对 v848 基线（134 104 B）：**净 −875 B** ⇒ 满足「ms 机制必须净减字节」的税律
- 生成器：`build/_mk875.py`（可重放；三处锚点均带 `assert count == 1`）

## 唯一变量（具体到行）

`op_kernel/radius.cpp` **L1414**（`RadiusCellUB` 内）：

```cpp
- static constexpr int slab = 2048, packet = 2048, capacity = packet + slab;   // capacity 4096
+ static constexpr int slab = 1024, packet = 1024, capacity = packet + slab;   // capacity 2048
```

外加 **L1447/L1448** 两条**只声明、不读写**的缓冲占位（`dist2@24K`、`term2@32K`），以及
**L1454 起** 四条 `static_assert`（把容量上限的推导钉成编译期条件，见下）。占位与断言都不产生任何 UB 读写。

## 容量为什么是 2048（**算出来的，不是挑的**）

第二发要在同一个精确复核循环里同时跑两条查询链，需要 `dist/term/dist2/term2` 四块 capacity 大小
加 `hits`（`capacity` 个 int32）与掩码，全部只能落在 `104K..152K` 那条 48 KiB 窗口里：

```
5 * capacity * 4 + capacity / 8 <= 48 KiB   =>   capacity <= 2442   =>   capacity = 2048
capacity = packet + slab                    =>   packet = slab = 1024
```

两条死区刚好装下第二组缓冲：`plane(1)+plane(2)` 跨步恒为 8 KiB（**与 `slab` 无关**，因为地址是
`(16+8*d)*1024`）⇒ `24K..40K` 在精确复核期间无人使用，恰好 `2 × 8 KiB`。

> 上一版草稿取 `capacity = 3072`，被 L1454 的 `static_assert` 在**编译期**拦下
> （`170*1024+6144+2048 = 182272` ⇒ 顶端只有 10 240 B，装不下 12 288 B）⇒ 未流出本机。

## 为什么不是已封方向

- **不是** `packet` 旋钮炮：v871（`packet=512`）已判死（c4 +1.8%、c5 **+58.6%**，fast-path 悬崖）。
  本发把 `packet` 减半是**容量的必要条件**，不是机制主张。
- **不是** 屏障/写端/候选缩减/空间重排/Cube/host-tiling：§0.5 已闭。
- 本发**不主张提速**。它是一次**硬件闸门**：`capacity` 与两块新缓冲的地址布局是第二发的全部风险来源，
  而 shim 没有 UB 越界与对齐模型（「本地绿 ≠ 真机不炸」，§4.6）⇒ 必须让真机先跑一次纯布局。

## 本地已证（三套，全部本轮实跑）

| 仪器 | 读数 | 它证什么 |
|---|---|---|
| `build/_golden_cmp.py v870-slim-mech v875-lay3072` | **PASS 8/8，逐字节相同**（约 18 MB 输出） | 换布局后输出张量**一字节不差**：first-K 扫描序、`-1` 尾槽、`ignore_same_index` 剔除全保 |
| `build/_suite_cells.py v875-lay3072` | **PASS 8/8** | cells 臂内「向量臂 == 标量链」 |
| `build/_suite_vec.py v875-lay3072` | **PASS 29/29** | 全臂回归 |

`_golden_cmp.py`（本轮新造）是**跨包**对拍：两个包的 `radius.cpp` 各自与 `shim2dt.h` 拼 TU、
用 mingw g++ **真编译**、跑同一份 case、逐 token 比输出。它补上了 `_suite_cells` 的盲区
（后者只证「各自与自己的标量链一致」，不证「与父包相同」）。

## 预登记判据（**先写死，再看读数**）

- **不是性能炮**：预期 ms 三格**略降**（每格扫掠遍数 ×2、精确复核调用 ≈ `n·ρ/packet` ×2，
  但总点数与总命中数不变）⇒ 预期 **+3~10%**。
- **判它成功的唯一条件 = 8/8 Pass 且 precision 全 1**，即布局在真机上不炸。
  - 若 **RE / WA** ⇒ `capacity = 2048` 或死区复用这条路**在真机上不成立**，第二发改为在 `capacity = 4096`
    下把四条查询链降为「两条 + 复用 `hits` 归一化」或直接放弃 ILP 交叠。
  - 若 c4/c5/c6 降幅 **< 3%** ⇒ 布局税可忽略，第二发的 2× 净收益成立。
  - 若降幅 **> 25%** ⇒ 布局税吃掉了第二发的一半上限，需先解决「精确复核调用次数」这一项。
- 已发：**未发**。
