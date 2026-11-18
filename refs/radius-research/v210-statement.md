# 04 Radius v210-statement

语义来源是[公开题面](../../data/statements.md#L470)。Host、tiling 数据和 kernel 从头实现。沿用平台空模板的 CMake、README、算子注册约定和 dtype tiling key。提交目录为 [v210-statement](../../ops/radius/v210-statement/)。

## 契约与边界

- 通过 `ptr_y` 的真实边界定位查询批。对查询批 `b`，只按升序扫描 `[ptr_x[b], ptr_x[b+1])`，收满 `K` 个就停止。重复边界表示空批。题面分别定义了 `Bx` 与 `By`，这里按同号批配对，多出的查询批全填空，多出的参考批不参与匹配。
- 写 `int64[2,M*K]`，每个查询用自己的固定区间。命中写全局 `(i,j)`，剩余槽两行均写 `-1`。`ignore_same_index=true` 按属性表启用全局 `j==i` 剔除，由调用方在同一点集时启用。GM 地址相等或点坐标相同都无法表示这一契约。
- 使用输入规格表和平台模板注册的 FP32/FP16。距离用 FP32 分步平方和累加，比较 `d² <= r²`。用原始 `r` 判断零半径，正半径平方下溢不等于零半径。Host 的形状推导和 tiling 共享同一 `K` 默认值，并在上线入口检查输出 storage shape 是否确实为 `[2,M*K]`。
- 每条 64 字节 DCache 行容纳 8 个输出元素。以最小的 `g` 满足 `g*K` 是 8 的倍数，按 `g` 个查询为一组划核。只有输出基址 64 字节对齐且每行宽度 `M*K` 是 8 的倍数时启用多核。此时任一核的切点 `q*K` 和 `M*K+q*K` 都在缓存行边界上。其余情况单核写回。写完每个写核显式刷新 DCache。输出走标量路径，workspace 为 0。 [华为 DataCacheCleanAndInvalid 文档及多核覆盖示例](https://www.hiascend.com/document/detail/en/canncommercial/850/API/ascendcopapi/atlasascendc_api_07_0177.html)

## 本地复核

2026-11-17 20:39（北京时间），在仓库根目录运行：

```text
python refs/radius-research/test_v210_statement.py
python tools/pack_gate.py ops/radius/v210-statement --strict-warn
```

第一条命令用 CPU 桩编译 host 回调和实际 kernel 入口，与独立 NumPy 题面参考比较。163 例 × 4 种核数 × 2 种输出基址对齐情况，共 1,304 次逐元素通过。逐核检查 64 字节输出缓存行只有一个写者，检查输出前后哨兵，覆盖空批、批数不同、跨批干扰、first-K 饱和、全局剔除、FP16 次正规输入和 FP32 临界距离。第二条命令通过上传四文件、11.2 KB 源码、零 workspace、固定命名、LF 和头文件检查。

| 源文件 | MD5 |
| --- | --- |
| `op_host/radius.cpp` | `4f3d3a758d9f0ac8236781231046c81f` |
| `op_kernel/radius.cpp` | `d414027bd01b65870718f66e995e76a3` |
| `op_kernel/radius_tiling.h` | `dbd8be6737fcb0ce2737061524d27c09` |
| `op_kernel/tiling_key_radius.h` | `617ecda0a215f355f7493123eb2fefc3` |

当前证据限于 CPU 仿真和静态门禁。Ascend 编译、设备数值与 DCache 行为、线上 golden 一致性和性能仍待验证。稀疏大批最坏需扫描 `Σ M_b*N_b` 个候选。

## CHECK.md 复核

`build/check_v210/CHECK.md` 中的 S4/S6 双失败可复现。默认工具通过源码标记抽取旧版 core，找不到标记就退出，S6 未获得 kernel 输出。门禁现可显式选择完整入口驱动，使用以下命令：

```text
python tools/pre_submit.py ops/radius/v210-statement --base ops/radius/template --entry-runner refs/radius-research/test_v210_statement.py
```

S4 通过 652 组检查，每组分别运行对齐和非对齐的输出基址。S6 使用原有 12 组输入、4 种核数、2 种基址对齐，在整个参考矩阵中只有 `closed-attr-global-scan` 零差。指定 `suffix-attrlocal-global-scan` 的反向检查报告 292 个元素不一致，退出码 1。四个上传源文件的哈希均同上。

台账中 v173 的 TP1 为 `0.95854`，TP2 跳过。若该次分母确为 4800，则有 199 个**元素**不一致。这个精度无法定位错在哪一行、哪些查询或哪个批次，也无法证明 TP1 的批数。对 v173 重跑 `contract_oracle.py --strict` 得 36/37，唯一失败是正半径平方下溢的 `ex_r_underflow`。因此 v173 的在线结果提示同类扫描窗有风险，v202 的本地验证也只支持题面语义，当前仍缺 v210 的直接线上证据。

R1 至 R4 属于平台兼容性待测项。缓存刷新与所有权检查处理标量写回，形状校验可阻止属性槽宽与输出存储不符时继续写。CPU 桩不能验证线上框架在形状推导时的属性可见性，也不能验证 CANN 编译和设备缓存行为。

## 首次优化后的源码

上面的核对记录对应初版。当前 kernel 把 first-K 停止检查从每个候选移到命中分支，保持候选顺序以及所有输出写回。当前四文件 MD5、验证结果和判题登记位见[包内记录](../../ops/radius/v210-statement/NOTES.md)。

进一步解除部分行宽的单核限制见 [v213-cacheline-split](../../ops/radius/v213-cacheline-split/NOTES.md)，以当前 v210 为逐元素对照。
