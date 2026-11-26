# v835-probe-nostore

**仪器探针，故意 WA**：要的是 c4 的逐格 µs，不是 Pass。

## 唯一变量（`op_kernel/radius.cpp`，`RadiusCellExact` 的逐命中标量循环）

删掉两行标量 GM 存：
```
a.o0[i*a.k+count] = i;
a.o1[i*a.k+count] = id;
```
其余（`ids.GetValue(j)` 标量读、`id<0`/`ignSame` 过滤、`++count`、`counts.SetValue`、返回值）**一字未改**。

## 为什么（v819 的读数不可用）

`v819` 删的是 `v817` 的 `count==0 && nh>=k` **前缀 DMA 分支**，而 c4 平均命中约 37 < `k=64`
⇒ 那条分支很可能**一次都没进** ⇒ `v819` 的 −2.3% 是"没删到热路径"，**不能**用来推翻
`DECOMP_1124.md` 的「标量写回 56%」。

## 判读

| 若 c4 = | 结论 |
|---|---|
| ~280 µs（−56%） | DECOMP 口径成立 ⇒ 写回段是 c4 的主项，需要重开"整段向量预填 + 批量 DMA"，而不是改精确复核内层 |
| ~630~660 µs（噪声内） | 写回在判题机上不值钱 ⇒ DECOMP 的 56% 是千域云 40 reps 的局部口径，主攻 `RadiusCellExact` 的每行结构开销 |
| 中间（−15%~−35%） | 按比例拆账 |

## 指纹

- 血统：`v810-rowdma2-nof2`（内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`，131 379 B）
- 本包内核 md5 `865D03814C6EA738FA8A1A45D3F86809`，131554 B（+175 B）
- 生成：`build/cloud24_mk835.py`；**未发**。
- 基准：同窗口 `v810` c4 = 659.090 µs。
