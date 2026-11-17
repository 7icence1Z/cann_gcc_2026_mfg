# refs/others/ —— 别人的提交与代码（原样归档，只读）

**来源**：CANNJudge 平台上另一支队伍的 `linalg_pinv`（矩阵求逆）提交包，从平台 `custom_template` /
提交记录里整包取回，**原样保存不改一个字节**。它跟 04 Radius 不是同一道题，价值在"别人的算子怎么组织"：

| 目录 | 说明 |
|---|---|
| `1_submission_1060506pinv/code/` | 一份提交包（27 文件，~900 KB） |
| `code/` | **与上面字节完全相同**的副本（md5 校验过）。留着是因为另一路镜像是按 `code/` 这个名字取的；去重没有收益，故不删。 |

## 可以看什么

- `op_kernel/pinv_dsl_*.h` 系列（17 个变体头，合计 ~700 KB）：同一个算子的**多策略实现 + tiling_key 分派**，
  是"一个包覆盖多种 shape，而不是一份硬编码"的实例（对照 `AGENTS.md` §5.7）。
- `op_kernel/tiling_key_linalg_pinv.h`：`ASCENDC_TPL` 的声明方式。
- `op_host/linalg_pinv.cpp`（22 KB）：`OpDef` / `InferShape` / `Tiling` 三段式，含 workspace=0 的写法。
- ⚠️ **注意它的包是 8 个文件以外的形式**：它自带一堆 `pinv_*.h` 头文件，靠 `#include "x"` 相对引用。
  我们的提交面**只上传 8 个文件**（见 `tools/README.md`），所以**不能照抄这种多头文件组织**——
  这正是 `pack_gate.py` A1i 要拦的东西。

逐文件的可抄清单见 [`../../docs/research/refs_others.md`](../../docs/research/refs_others.md)。

> 归档纪律：`refs/` 下的东西**不要改**，也不要按里面的绝对路径去找文件（那是别人机器上的路径）。
