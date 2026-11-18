# v214-statement-derisk（编译面去风险包 · 最终形态：v210 只删了 DCache 那一行）

`ops/radius/v210-statement` **逐字节复制**后，**唯一**改动是删掉 kernel 末尾那条显式 DCache 刷语句。
`op_host/radius.cpp` 与两个 tiling 头**与 v210 逐字节相同**（md5 一致，见 §4）。语义与 v210 同格
`closed-attr-global-scan`，扫描窗 / 剔除 / 坐标 / first-K / tiling / `tiling_key` / `workspace=0` /
`KERNEL_TASK_TYPE_DEFAULT` **全部原样**。

## 1. 唯一改动（`op_kernel/radius.cpp` 原 L135）

```diff
     GlobalTensor<int64_t> output;
     output.SetGlobalBuffer(indices);
-    DataCacheCleanAndInvalid<int64_t, CacheLine::ENTIRE_DATA_CACHE, DcciDst::CACHELINE_OUT>(output);
+    //[v214] 删掉显式 DCache 刷：全仓 172 个 radius 包都不刷且用例 1 Pass，该 API 在判题工具链上从未编译过。
 }
```

该语句没有 `if` 外壳，所以只删这一条；上面两行 `GlobalTensor`/`SetGlobalBuffer` 是原位上下文，保留未动。

## 2. 为什么删它（前提）

全仓 `ops/radius/v*/op_host/radius.cpp` 共 177 个，其中 **176 个没有 `DataCacheCleanAndInvalid`**，
而这 176 个包的**用例 1 全部 Pass**（`v115` 等，多核标量写 `__gm__`）⇒ **显式刷 DCache 不是正确性必要条件**，
只可能贡献**编译面风险**：`DataCacheCleanAndInvalid<int64_t, CacheLine::ENTIRE_DATA_CACHE, DcciDst::CACHELINE_OUT>`
是模板化 intrinsic，模板参数与 `CacheLine`/`DcciDst` 枚举**随 CANN 版本变的风险高**，而它在判题工具链上从未编译过。

## 3. 为什么**不**删 host 的 `SetDim`/形状校验（关键判断，方案 B 已作废）

> 方案 B（删 host 的 `SetDim`/形状校验）之所以危险，**恰恰是因为 v210 的 `TilingFunc` 自己会读输出 shape**（host L70 `return GRAPH_FAILED`）。"172 包都空 InferShape"这条前提**不覆盖它**——那 175 个包的 `TilingFunc` 根本不读输出 shape，而 v210 读。所以 `InferShape 写 shape` + `TilingFunc 校验 shape` 是**一对自洽的契约**，拆掉一半就是把风险从"编译面"搬到"框架是否替我们预填"，而后者我们**没有任何本地证据**。而 `SetDim` 是 `gert::Shape` 的核心 API，跨 CANN 版本稳定；反观 `DataCacheCleanAndInvalid<int64_t, CacheLine::ENTIRE_DATA_CACHE, DcciDst::CACHELINE_OUT>` 是模板化 intrinsic，签名/枚举随版本变的风险高得多，且**已被 870 组对拍证明对输出 0 差**。

本地实测支持这段判断（当时方案 B 的两组证据，保留作留痕）：

| 形态 | `InferShape` | `out.dims` | `TilingFunc`（host L70） |
|---|---|---|---|
| 空 InferShape（B） | status=0（能编译） | **0 维** | **FAILED** |
| v210 原样（= 本包现形态） | status=0 | `{2, 96}` | SUCCESS |

且 `test_v210_statement.py` 的 DRIVER 把宿主契约写死（`assert(… limit.out.dims[1] == 32)`，L189/191/194/201），
空 InferShape 会直接 0xC0000005 崩掉，**整个本地门禁不可用**。⇒ 方案 B 既不必要，又让本包失去全部本地证据，已作废；
扫描确认本包形态（空 InferShape ∧ TilingFunc 读输出 shape）在 177 个包里曾是**独一份**，现已消除。

## 4. 上传文件快照（4 个真正上传的文件）

| 文件 | 字节 | MD5 | vs v210 | `\r\n` 数 |
|---|---:|---|---|---:|
| `op_kernel/radius.cpp` | 5364 | `ff5097a668631636779a6dcc8afef9e7` | **唯一改动**（1 增 1 删） | 0 |
| `op_host/radius.cpp` | 5469 | `4f3d3a758d9f0ac8236781231046c81f` | **逐字节相同** | 0 |
| `op_kernel/radius_tiling.h` | 433 | `dbd8be6737fcb0ce2737061524d27c09` | **逐字节相同** | 0 |
| `op_kernel/tiling_key_radius.h` | 322 | `617ecda0a215f355f7493123eb2fefc3` | **逐字节相同** | 0 |

4 文件合计 **11588 B**；8 文件上传集 **13261 B**（远低于 390 KB 编译悬崖）。**4 个上传源文件 CRLF 全 0**。
`op_host/CMakeLists.txt` 带的 24 处 CRLF 与 v210 逐字节相同（继承状态；`pack_gate` A6 只查 4 个上传源文件，S1 PASS）。

numstat（vs `v210-statement`）：`op_kernel/radius.cpp` **1 增 1 删**；`op_host/radius.cpp`、两个 tiling 头 **0/0**（无差异）。
唯一 `[-+]` 行就是 §1 那两行（`-` 原 DCache 语句 / `+` 注释）；`GlobalTensor`/`SetGlobalBuffer` 两行未动。

## 5. 验证

```
python tools/pre_submit.py ops/radius/v214-statement-derisk --base ops/radius/v210-statement \
       --entry-runner refs/radius-research/test_v210_statement.py
  OK [S1] pack_gate PASS   OK [S2] 8 文件 13261 B   OK [S3] 相对 v210 变化 2 文件（NOTES.md + kernel）
  OK [S4] 本地自洽 870/870
  OK [S6] 实现语义 = closed-attr-global-scan
  RESULT: PASS 可以提交

python refs/radius-research/test_v210_statement.py \
       --kernel ops/radius/v214-statement-derisk/op_kernel/radius.cpp \
       --baseline ops/radius/v210-statement/op_kernel/radius.cpp
  870 baseline/candidate configurations, 0 with differing output.   (write 核数亦逐位不变)
```

174 组输入 × 5 种选核方式 × 2 种输出基址 = 870 配置；各核在清空后的独立输出上运行，合并时拒绝重复写槽、
同缓存行多核写与越界。⇒ **删掉 DCache 刷对输出逐元素 0 差。**

## 6. 上机三要素记录位（发射后当场填，缺 sid 的炮不计入证据）

| 项 | 值 |
|---|---|
| sid | _(待填)_ |
| 用例 1 | _(待填：Pass / WA / RE + µs)_ |
| 用例 2 | _(待填：precision + µs)_ |
| 备注 | 本包与 v210 的唯一差异 = 删掉显式 DCache 刷 ⇒ 读数可直接归因到该 API |

**本包唯一风险 = `DataCacheCleanAndInvalid` 已删 ⇒ 只剩 175 包同款的公共 API 面。**
（若本包真机 Compile Error，则风险不在那条 intrinsic，而在 `host` 的 `SetDim`/InferShape 或 tiling 宏等其他面。）

本轮未提交、未上机。
