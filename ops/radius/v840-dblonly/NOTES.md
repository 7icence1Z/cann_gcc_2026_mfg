# v840-rowbatch —— cells 臂 `RadiusCellExact` 内层从「逐查询串行」改成「按行批（row-batch）向量化」

血统：`v810-rowdma2-nof2`（当前纪录，内核 md5 90E5445CA0792DA1BBB4E034989BDB11，131379 B）。
**整目录复制后只改 `RadiusCellExact` 一个函数**（外加删掉它里面一道背靠背重复的 `PIPE_ALL`）。

## 唯一变量

`RadiusCellExact<DD>`（v810 的 L1520-1594）里那个 `for (int q=0; q<nq; ++q)` 逐行循环：
把 `RB` 行**批起来**共用一份距离算术与屏障。

改造前（每行）：
  6 × `PipeBarrier<PIPE_V>` + 3 × `PipeBarrier<PIPE_ALL>` + 1 × `CompareScalar`（al lane）
  + 1 × `GatherMask` + 最多 k 次标量 `GetValue` + 最多 2k 次标量 GM 存 + 标量行循环控制

改造后（每批 RB 行）：
  `3*DD-1` 组向量算术（每组内 RB 条指令、1 道 `PIPE_V`）：DD=2 ⇒ 5 道 PIPE_V
  + 1 道 `PIPE_V`（CompareScalar 之后）+ RB 次 `GatherMask` + 1 道 `PIPE_ALL`
  + RB ×（标量写回，原样）+ 1 道 `PIPE_ALL`（批尾）
  ⇒ 每行 PIPE_V 6→6/RB、PIPE_ALL 3→2/RB、CompareScalar 1→1/RB、GatherMask 1→1（**故意不减**，
    每行必须单独拿命中计数，混成一个总数会破坏题面按行的 first-K 截断）。

## 开关

  python -X utf8 -B build\\cloud24_mk840.py                       # 默认：只做行批，**写回路径逐字保留 v810**
  python -X utf8 -B build\\cloud24_mk840.py --no-dma-writeback     # 行批行内只留标量逐槽写（摘掉 v809 快路）
                                                                  #   ⇒ 包名 v840-rowbatch-nodma（多一个变量，
                                                                  #     只留给后续 A/B 归因，不是候选）
  python -X utf8 -B build\\cloud24_mk840.py --dbl-only             # 只删那道重复 `PIPE_ALL`（零机制），
                                                                  #   给行批做 A/B 归因 ⇒ 包名 v840-dblonly
  python -X utf8 -B build\\cloud24_mk840.py --sabotage             # 反证包 v840b-sabotage：把行批第 2 行的
                                                                  #   查询坐标 +1e6 ⇒ 只污染新路径，用来证明
                                                                  #   `_suite_cells.py` 真的跑到了新分支

为什么默认**带着** v809 快路：v810 基线本来就在写回段里有那条"整行 DMA"快路。要"唯一变量"，
行批的行内就必须把它**逐字**保留（写回段一个字节不动）；摘掉它反而变成两个变量。
`--no-dma-writeback` 才是"行批行内只标量逐槽写"的那一版，留给要单独量写回价的时候用。

用法（默认那一发就是本包）：
  python -X utf8 -B build/cloud24_mk840.py


## 落盘指纹

- 血统：`v810-rowdma2-nof2`（内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`，131379 B）
- 本包内核 md5 `588410CEBEA864AABFAED1C0DE0C5FEB`，131346 B（基线 131379 B，**-33 B**；UB 末端 **182272 不变**）
- 生成：`build/cloud24_mk840.py` `--dbl-only`（只删那道重复 `PIPE_ALL`，**没有行批**，用来给行批做 A/B 归因）；**未发**（`[UNVERIFIED]`：本机无 NPU/CANN，一切 µs 都是预期值）
