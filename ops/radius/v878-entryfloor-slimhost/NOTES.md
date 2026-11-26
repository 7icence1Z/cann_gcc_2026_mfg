# v878-entryfloor-slimhost —— 入口地板探针（⚠️ 输出必定不正确）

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

## 本包唯一变量（在 host，不在内核）

`op_host/radius.cpp`：`TilingFunc` 砍到最小（只留 tiling key / 填结构体 / `SetBlockDim(20)` / `workspace=0`）。
**内核与 `v878-entryfloor` 逐字节相同**（同 md5）⇒ 两包的差 = **host CPU 时间**这一项，块数已对齐（都是 20）。

三层结构全部保留（`namespace optiling` 的 TilingFunc、`namespace ge` 的 InferShape/InferDataType、
`namespace ops` 的 `Radius : public OpDef` 注册），只改 tiling 函数体。

## 预期读数（`[UNVERIFIED]`）

| 量 | 预期 | 依据 |
|---|---|---|
| 与 `v878-entryfloor` 的差 | **≈ 0（< 0.3 µs）** | 见下：父包 host 里**根本没有循环**，也没有 per-element 读 |

**代码事实（不是猜）**：`v870` host 全文 204 行，
`GetInputShape` **4 次**（L24-27）、`GetStorageShape().GetDim()` **5 次**（L33-37）、
`GetInputDesc(0)` 1 次（L42）、`GetAttrs` 1 次 + 3 次取值（L47-50）、`GetTilingData` 1 次（L56）、
tiling 结构体写 **12 次**（L57-68 + L109，全是常量大小）、`GetCoreNumAiv` 1 次（L19）、
`SetBlockDim` 1 次、`GetWorkspaceSizes(1)` 1 次。
**循环 0 个、per-element 读 0 个、动态分配 0 个** ⇒ 全都是几百 ns 量级的指针解引用。
⇒ 本发大概率**读不出差**。**这个"读不出差"本身就是最有价值的结论**：它把 5.090 里
"host tiling CPU 时间"这一项划掉，剩下的只能落在 launch 形态（blockDim / 多次 launch / 同步）。

## 判读判据（预登记）

* 若真的读出 ≥1.5 µs 的差 ⇒ 与上面的代码事实矛盾 ⇒ 先怀疑读数（窗口/噪声），再怀疑桩，
  最后才怀疑"框架侧对 tiling 函数有隐藏成本"（如 context 首次触碰的 cache miss）。
* 若 ≈0 ⇒ **host 侧关线**，精力全投 `v878-entryfloor-bigblock` 的块数差与 `v880-block40`。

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

