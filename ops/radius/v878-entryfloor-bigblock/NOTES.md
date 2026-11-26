# v878-entryfloor-bigblock —— 入口地板探针（⚠️ 输出必定不正确）

## 血统

* 父包：`v870-slim-mech`（当前血统基线）
* 父包内核 `op_kernel/radius.cpp` md5 = `04D9720CD00CDCC59E1D0FC2E75D74BB`（131316 B）
* 父包 host `op_host/radius.cpp` md5 = `0EF3BB2B99F536484B11AAAA63611DA5`（12394 B）
* 本包 4 文件 + 本 NOTES：`op_kernel/radius.cpp`（探针）、`op_kernel/radius_tiling.h`（逐字）、
  `op_kernel/tiling_key_radius.h`（逐字）、`op_host/radius.cpp`（见下「唯一变量」）

## ⚠️ 探针声明（先看这一条）

**这是探针，输出必定不正确，判题会 WA，这是预期。**
它不是候选包、不参与选优，唯一目的是把 `c2 = 7.430 µs` / `c8 = 7.683 µs` 里那层
**与数据无关的固定开销**量出来（历史 `v623-entryfloor` 读 5.090 µs，旧口径）。

## 本包唯一变量（在 host）

`op_host/radius.cpp`：把 v870 的「`blockDim = min(AIV核数, m)` 再被 `wide_axis` 钳到 20」
（原 L111-152 整段）删掉，改成一个字面量 `context->SetBlockDim(40);`。
内核与 `v878-entryfloor` 逐字节相同。

⚠️ 与 `v880-block40` 的区别：`v880` 是**真内核 + cap 改 40**（候选）；本包是**探针内核 + 钉死 40**
（只量地板）。两个包是同一旋钮的"地板"和"地板＋实活"两端。

## 预期读数（`[UNVERIFIED]`）

| 量 | 预期 | 依据（判题机读数，v578/v579 两个**空核**探针） |
|---|---|---|
| c1（用例 1）| **8.3 ~ 9.0 µs** | 派发税 `t(B) = 3.55 + 0.121·B`（B=1 ⇒ 3.547、B=48 ⇒ 9.250）⇒ B=40 ⇒ 3.55+4.84 = **8.39** |
| 与 `v878-entryfloor`（B=20）的差 | **+2.2 ~ +2.5 µs** | `0.121 × 20 = 2.42` |

⚠️ 这里有一个**必须先说清的陷阱**：只有**窄轴**格被钳 20（`wide_axis = n >= 8192 || m*k >= 65536`）。
c3–c6 的 `wide_axis` 全为真 ⇒ 它们**本来就用满 40 块**，本包与 `v880-block40` 对它们**一个字节都不变**；
c2/c8 的 `m = 20` ⇒ `min(40,20) = 20`，钳 20 是**空操作**。⇒ 这一刀实际只动 **c1 与 c7**（m = 75，两个 TP1 格）。

## 判读判据（预登记）

* 若 c1 读数 ≈ 8.4（比 5.09 高 2.4 以上）⇒ **块数税是真的**，同时证明"再给 µs 格加核会更慢"
  ⇒ `v880-block40` 若在 c1/c7 上掉分，是同一个原因（应先看本包这条）。
* 若 c1 读数 ≈ 5.0（与 B=20 几乎无差）⇒ 派发税模型在 20→40 之间**饱和**，
  则 `v880-block40` 的 c1/c7 也不会掉 ⇒ 那一发的读数干净可用。

## 门禁（本包为什么不能跑 `_suite_vec` / `_suite_cells`）

`build/_suite_vec.py` 与 `_suite_cells.py` 编译的是内核文件里 `[CORE-BEGIN]..[CORE-END]` 那一段
（用 `ab2dt.py` 的 `extract_core`），本包**没有那段**（向量实现整段删掉）⇒ 两个脚本对本包
**N/A，不是 PASS 也不是 FAIL**。且探针不写输出 ⇒ 就算强行跑，"两列逐字节相同"也只是"两边都没写"，零信息。

本包的编译面由 `build/_mk878.py` 用两把独立的尺子验：

1. **kernel 全文编译**（`C:/mingw64/bin/g++.exe -std=c++17 -fsyntax-only`，自写 shim 提供
   `__gm__/__aicore__/__global__/GM_ADDR/LocalTensor/GetBlockNum/GetBlockIdx/SyncAll/
   KERNEL_TASK_TYPE_DEFAULT/REGISTER_TILING_DEFAULT/GET_TILING_DATA_WITH_STRUCT`），
   并且**显式实例化** `radius<float>` 与 `radius<half>`（模板体真的被类型检查，不是只过词法）。
   ⚠️ 这是本仓**第一次**把 `Process()` 与 `radius()` 入口一起编译（`_suite_vec` 从不碰它们）。
2. **host 语法**：`build/hostwin/stub` 那套形状桩 + `-fsyntax-only`（桩 ≠ 真头文件 ⇒ 只抓硬错）。

两者都不证真机编译通过、不证性能（AGENTS 仪器表）。

## sid

未发。

