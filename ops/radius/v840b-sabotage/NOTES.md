# v840b-sabotage —— **反证包，不是候选**

把 `v840-rowbatch` 行批内层里**第 2 行的查询坐标 `yv[0][1]` 加 1e6**。
只污染新分支（v810 的逐行路径一行未动）⇒ `_suite_cells.py` FAIL 就证明新分支真的被执行；
若仍 PASS ⇒ 新路径在本地套件里没跑到 ⇒ 行批方案作废。


## 落盘指纹

- 血统：`v810-rowdma2-nof2`（内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`，131379 B）
- 本包内核 md5 `ED2E296B5931FFAAA354EB26AB2ACD69`，138353 B（基线 131379 B，**+6974 B**；UB 末端 **182272 不变**）
- 生成：`build/cloud24_mk840.py`（行批行内**逐字保留** v810/v809 的写回路径） `--sabotage`；**未发**（`[UNVERIFIED]`：本机无 NPU/CANN，一切 µs 都是预期值）
