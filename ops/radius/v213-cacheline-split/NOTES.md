# v213-cacheline-split

以 v210 为基线，解除输出基址对齐、行宽不整除 8 个 int64 时的单核限制。Host 和 kernel 用相同的分块上限，每块平均至少分到 64 槽和 4 个查询。Tiling struct 仍为 36 字节，字段、偏移和 dtype key 与 v210 一致。

## 写回划分

设每行 E 槽、余数 t = E mod 8。row0 的内部块边界取 8 槽对齐的 s；row1 在逻辑槽 s−t 切分，物理位置 E+s−t 也自然对齐。两行交界的一条缓存行归第 0 核，它已经负责 row1 开头，只需额外写 row0 末尾的 t 个槽。各核只写自己两行区间，边界查询允许重算，使扫描次序、距离判据、全局索引和 first-K 与 v210 相同。

行宽不对齐且工作量低于两核门槛，或输出基址不对齐时，沿用单核路径。整行和基址均对齐时继续使用原来按整查询分核的扫描。新分支沿用原有标量缓存写回与刷新，workspace 为 0。边界重算会增加部分工作，耗时收益需用真机验证。

## 验证

```text
python tools/pre_submit.py ops/radius/v213-cacheline-split --base ops/radius/v210-statement --entry-runner refs/radius-research/test_v210_statement.py
python refs/radius-research/test_v210_statement.py --kernel ops/radius/v213-cacheline-split/op_kernel/radius.cpp --baseline ops/radius/v210-statement/op_kernel/radius.cpp
```

2026-11-17 21:42（北京时间），完整门禁通过，S4 870/870，S6 仅 `closed-attr-global-scan` 为零差。174 组输入 × 5 种选核方式 × 2 种输出基址，共 1,740 次 CPU 模拟。各核在清空后的独立输出上运行，合并时拒绝重复写槽、同缓存行多核写和越界，排除了“不同核写了同一个值”造成的漏检。与 v210 独立编译对拍，870 组输出完全一致。

| 本地形状 | v210 写核 | 本包写核 |
|---|---:|---:|
| M=257–263，K=1（全部 7 种行余数） | 1 | 4 |
| M=43，K=3 | 1 | 2 |
| M=65，K=5，FP16 | 1 | 5 |
| M=9，K=129 | 1 | 2 |
| M=1，K=129 | 1 | 1 |

## 上传文件快照

| 文件 | 字节 | MD5 | mtime（2026-11-17 北京时间） |
|---|---:|---|---|
| `op_host/radius.cpp` | 5819 | `2fc86c6d8ced2706f4eca5ba8a751924` | 21:40:23.3032678 |
| `op_kernel/radius.cpp` | 8005 | `356323d5a865a426b317707ab403fccc` | 21:40:23.3061321 |
| `op_kernel/radius_tiling.h` | 534 | `db81782f9355c53ce3f4a9c3c74a4a69` | 21:40:23.3022114 |
| `op_kernel/tiling_key_radius.h` | 322 | `617ecda0a215f355f7493123eb2fefc3` | 20:25:08.4198614 |

本轮未提交。Ascend 编译、设备写回和逐用例耗时待验证。
