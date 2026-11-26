v816-hitsonly —— 只写命中区 `[0,nacc)`，尾槽交回 L2123-2126

唯一变量（相对 v735-qcells-ncby-n）：`RadiusCellExact` 里 cells 臂**最后一批候选**
（`st+len==a.n`）且该行 `count==0` 时，把逐槽标量 GM 存换成：

  ① 纯前缀（`ids` 里有效 id 全在失效 id 之前，且 `!ignSame` 或没有自命中）⇒ **零标量存**：
     `Duplicate(i32,i,nacc)` → `Cast<int64>` 落 `o0row`；`Cast<int64←int32>(o1row, u.hits)` 落 `o1row`；
  ② 否则退回标量，但只把命中**攒进 UB**（不写 GM），再同一对 `DataCopyPad` 出去。

两条共同的关键点：**尾槽一个字节都不写**——`RadiusCellGroup` L2123-2126 在我之后按
`counts[q]` 统一把 `[counts,k)` 填 `-1`，所以 `blockLen` 只到 `nacc*8`。

为什么不是 v814 的路子：v814 把整行 `kk` 槽都写了（含 47 个尾槽 `-1`），标量存次数没减
⇒ 判题 c4 `696.0` vs 基线 `659.1`（**慢 5.6%**）、c5 `321.0` vs `310.2`（慢 3.5%）。本包把
标量存从 `2*nacc + 2*(kk-nacc)` 降到 `0`（纯前缀行）或 `nacc`（压缩行）。

`counts[q]` / `pending` 与标量路径同值（否则调用方 `RadiusCellGroup` 会按 `pending==0` 提前 `break`）。

用法：python -B build/cloud24_mk816.py

## 落盘指纹

- 血统：`v735-qcells-ncby-n`
- 本包内核 md5 `278C1491F1E6140C67193C2E37AA17C3`，164703 B（+3967 B，**UB 末端 182272 不变**）
- 生成：`build/cloud24_mk816.py`；**未发**。
