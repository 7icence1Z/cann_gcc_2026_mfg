# v878-entryfloor —— 入口地板探针（⚠️ 输出必定不正确）

## 血统

* 父包：`v870-slim-mech`（当前血统基线）
* 父包内核 `op_kernel/radius.cpp` md5 = `04D9720CD00CDCC59E1D0FC2E75D74BB`（131316 B）
* 父包 host `op_host/radius.cpp` md5 = `0EF3BB2B99F536484B11AAAA63611DA5`（12394 B）
* 本包 4 文件 + 本 NOTES：`op_kernel/radius.cpp`（探针）、`op_kernel/radius_tiling.h`（逐字）、
  `op_kernel/tiling_key_radius.h`（逐字）、`op_host/radius.cpp`（逐字节 = 父包）

## ⚠️ 探针声明（先看这一条）

**这是探针，输出必定不正确，判题会 WA，这是预期。**
它不是候选包、不参与选优，唯一目的是把 `c2 = 7.430 µs` / `c8 = 7.683 µs` 里那层
**与数据无关的固定开销**量出来（历史 `v623-entryfloor` 读 5.090 µs，旧口径）。

## 本包唯一变量

`op_kernel/radius.cpp`：`KernelRadius<DT_X>::Process` **第一行** `return;`。
host **一个字节都不动**（含 blockDim 的 wide_axis 分档：窄轴格仍是 20）。

保留的骨架（逐字）：`radius()` 入口 + `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)` +
`REGISTER_TILING_DEFAULT` + `GET_TILING_DATA_WITH_STRUCT`（⇒ tiling DMA 照常）+ `Init` + `SetTiling`。
⇒ 计时 = **host tiling + tiling 搬运 + launch + 同步**。

## 预期读数（**全部 `[UNVERIFIED]`**：本机没有 NPU / CANN，一条都没测）

| 量 | 预期 | 依据 |
|---|---|---|
| 用例 1（唯一能回传耗时的格） | **4.5 ~ 6.0 µs** | 历史 `v623-entryfloor` 5.090（旧内核 141 KB，回来得比本包晚、代码体积税 ≈0.6 µs） |
| 与 `v870-slim-mech` 的 c2 7.430 比 | 低 **1.4~2.9 µs** | 那 1.4~2.9 µs 就是"该扫的点"之外的一切 |

⚠️ 判题**只在首个 WA 之前回传耗时**（本仓多次读数如此：`v623` 只有用例 1 有数，2–8 全 `S`）
⇒ 本包实际只买到一个读数，**用例 1**。而用例 1 的 blockDim = 20，与 c2/c8 同档（它们的 m = 20
⇒ `min(40,20) = 20`）⇒ **用例 1 的固定开销对 c2/c8 是可比的口径**，对 c3–c6（wide_axis，40 块）不是。

## 判读判据（预登记）

1. 与 `v878-entryfloor-slimhost`（同内核、host 砍到最小）相减 ⇒ **host tiling CPU 成本**。
   若 ≥ 1.5 µs ⇒ 用户假设成立（host 侧是杠杆）；若 ≈ 0 ⇒ host 侧无油水，钱在 launch 形态上。
2. 与 `v878-entryfloor-bigblock`（同内核、blockDim 钉 40）相减 ⇒ **块数**的固定开销。
3. 反证：三发都 ≈5 µs 而 `tbest` 仍 4.5 ⇒ 结论是"对手的调用形态更轻"，那就去
   `build/floorc3/REPORT.md` §1.4 那张 host 成本清单里逐行找，不要再发同形探针。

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

未发（本机无判题额度操作权；由 lead 决定发炮）。

