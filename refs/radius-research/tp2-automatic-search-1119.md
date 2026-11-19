# TP2 自动搜索

以 TP1 已通过的 v273 为基线。测试用合成点云，分别构造坐标张量维数、ptr 逻辑边界、物理存储和输出。检查完整双行、首个错槽、哨兵、tiling，以及常规样本与基线的逐元素一致性。

| 路径 | 本地判别 | 平台状态 |
| --- | --- | --- |
| K 缺失 | 外部 `[2,12]`、`M=4` 时，v273 写入 tiling 的 K 是 32，v299 恢复 K=3 | v299 TP1 Pass、TP2 WA。分支是否触发未知 |
| `Bx=1,By>1` 的批开关 | v301 的 1,512 次入口执行全部对拍通过，其中修复 v273 的 176 次分歧 | TP1 Pass，TP2 WA `0.18125`，分支是否触发未知 |
| 批边界逻辑长度 | 物理 ptr 尾部置零后，旧二分可能越过合法批；v300 的 1,200 次填充构造全部逐元素通过 | TP1 Pass，TP2 WA `0.18125`，分支是否触发未知 |
| 查询落在 ptr 首尾之外 | 192 次独立计数对拍。合法两端 48 次均一致，三类部分覆盖的 144 次旧包全错，临时检查 `py[b] <= i < py[b+1]` 后全过 | 仅本地。题目要求尾项等于 M，尚无平台违反的证据 |
| 多批 DMA 写回 | v302 600 次多批与 v301 逐元素一致，80 次单批仍用标量 | TP1 Pass、TP2 WA `0.0375`。也更换了多批遍历，分差无法单独归因 |
| 逐点批标签输入 | v303 480 次标签构造全过，316 次为旧解析的失配；496 次 CSR 与基线相同 | 见提交留档 |

第一轮复现时发现通用装置 `cpp_arrays` 原本由 ptr 的末项推出坐标张量的 `N/M`。若直接在末尾添加 0，会同时把测试里的点数改成 0。这轮增加独立坐标计数模式，默认调用保留原行为；Host 搜索明确用坐标数组长度。上一轮 K 和批开关回归已重跑。

典型反例为逻辑 `px=[0,12], py=[0,6]`，两侧存储增加三个 0。旧 Host 报 `Bx=By=4`，查询落错批，36 个输出元素全为 -1。逻辑视图仍为单批，期望原有 6 个查询各命中两个点。v300 取得逻辑长度后恢复批归属。候选只处理连续 int64 向量尾部填充，不校正坐标步长或真实非单调逻辑 ptr。 [自动搜索脚本](search_tp2_ptr_storage.py) · [v300 包](../../ops/radius/v300-logical-ptr-length/NOTES.md) · [CANN StorageShape](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/910/maintenref/basicdataapi/atlasopapi_07_00174.html)

继续刷缓存指令降为低优先。CANN 9.1 的编译约束写明单算子编译通常会在末尾刷新 DCache，SuperKernel 的机制不同。没有比赛编译产物时，显式再次刷新与平台默认行为是否不同仍未知。 [CANN 编译约束](https://www.hiascend.com/document/detail/zh/CANNCommunityEdition/910/programug/Ascendcopdevg/docs/guide/%E7%BC%96%E7%A8%8B%E6%8C%87%E5%8D%97/%E7%BC%96%E8%AF%91%E4%B8%8E%E8%BF%90%E8%A1%8C/%E7%AE%97%E5%AD%90%E7%BC%96%E8%AF%91/%E7%BA%A6%E6%9D%9F%E8%AF%B4%E6%98%8E.md)

PyG 公开 CPU 实现按 x 批数循环，并处理同号 y 批的范围。因此当 y 有额外批时，该实现不会遍历那些查询。该行为支持优先单独验证 v301 的批配对。PyG 返回紧凑边表，赛题以定槽输出作为自己的契约。 [PyG Radius CPU 源码](https://raw.githubusercontent.com/pyg-team/pyg-lib/main/pyg_lib/csrc/ops/cpu/radius_kernel.cpp)

```text
python -B refs/radius-research/search_tp2_host_chain.py --batch-gate
python -B refs/radius-research/search_tp2_host_chain.py --query-bounds
python -B refs/radius-research/search_tp2_ptr_storage.py
python -B refs/radius-research/verify_v299_output_k.py
```
