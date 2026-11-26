v799-clean —— 整行命中写回向量化（**可证明等价**版）：先压掉 `-1`，再两次 DMA。

## 为什么不再靠"位置"猜

`v799-rowfill`（只加 `ids[k-1] >= 0` 挡板）在真人箱子稠密 fixture 上仍是 7 个坏槽，落盘对拍
（`build\_diag799.py`，`OUTBIN` + python3 逐位比）给出的真实形态：

```
o1 第 3560 行 slot 60,61 got=-1        want=2082,2248
                 slot 62,63 got=2082,2248  want=2249,2273
```

⇒ `-1` 补齐项 **夹在真实命中中间**（不是尾部），所以"看第 k-1 个是不是负"挡不住。
`v799o0`（只铺 `o0`）`mismatches=0`，`v799o1`（只铺 `o1`）恰好 7 ⇒ 只有 `o1` 的值来源（`u.hits`）不可信。

## 可证明等价的做法

标量循环接受的集合 = `ids[0..nh)` 里 `id >= 0` 的那些（`ignSame` 已在门里排掉）。所以：

1. 只扫前 `min(nh, k+64)` 个候选（再多也没用，负项实际是极少数）；
2. `CompareScalar(u.pmask, ids, 0.0f, CMPMODE::GE, an)` + `GatherMask(u.hits2, u.hits, pmask, ...)`
   ⇒ 得到与标量**同一顺序、同一集合**的干净 int32 id 列表（顺带省掉 float→int32 的 `Cast`）；
3. `nh2 >= k` 才走快路径：`o0` 行 = `Duplicate(i)`+`Cast`，`o1` 行 = `Cast(hits2)`，两次 `DataCopyPad`；
   否则**原标量循环原封不动**（fail-closed）。

## 唯一变量（相对 v735）

- `RadiusCellUB` 尾部 +5 个张量：`i32`(1 KiB) / `o0row`(2 KiB) / `o1row`(2 KiB) / `hits2`(2 KiB) / `pmask`(64 B)，
  上界 189 504 B ≤ 192 512 B；
- `RadiusCellExact` 的整行填满快路径（条件：`!ignSame && count==0 && nh>=k && k<=256 && k%4==0 && nh2>=k`）；
- `#if defined(FPGATE_LAND)` 下 1 份 `Cast(int64<-int32)` shim 补丁（抄 v580 L1216-1223，真机不编）。

## 预登记判据

`ab24_c4_*_2`（判题代理）`mismatches=0` 且 ≥25% 快 ⇒ 发炮；c5 稠密同判据；
稀疏 `r=0.126` 不慢 >2%；`c6b` 不慢 >3%。若判题机上仍不动 ⇒ 「整行在一个 packet 内填满」在判题形状不成立，写进 FACTS 作废。


## 落盘指纹

- 血统：`v735-qcells-ncby-n`（内核 md5 `DEDA94B5A45279914314F687E144A922`，160 736 B）
- 本包内核 md5 `D72644A1CB4D89C42525E1C215ACF733`，163666 B（+2930 B）
- 生成：`build/cloud24_mk799d.py`；**未发**。
