# v842b-sabotage —— **反证包，不是候选**

只做一件事：把 `v842-chunkfill` 分块路里的每块窗口**收窄 1 lane**（`len -= 1;`，本包 L1540）。
旧路（`used <= 512` 或 `k > 256`）**一个字节都不动** ⇒ 本包在套件里 FAIL，就等价于证明
「分块路真的被执行过、且它的输出与标量链逐字节对齐是**有信息量**的」。
若它反而 PASS ⇒ 分块路在本套件里**一次都没进入**（覆盖为零）⇒ 正包的 PASS 也就没有证据力。

## 为什么是「收窄」而不是「放宽」

本仓已实测的陷阱：**放宽**型的破坏（例如把候选盒放宽）会让候选集变成**超集**，
而 first-K 只写前 k 个 ⇒ 输出仍可能逐字节相同 ⇒ 套件查不出来。收窄/错位才会真的漏掉
本该写进槽位的命中 ⇒ 空槽留 `-1` ⇒ 必 DIFF。

## 本机实测（`python -X utf8 -B build/_suite_cells.py v842b-sabotage`）

    末行原文：RESULT: FAIL   (5 个用例不一致 / 共 8)

被抓到的 5 条 + 首个差异的字节偏移（A 列 = 标量链，B 列 = 本包）：

| 用例 | 首个差异 offset |
|---|---|
| cells-c4like-k64 | 2013 |
| cells-c4like-k128 | 93204 |
| cells-c5like-f16-k64 | 141479 |
| cells-c5like-f16-d2 | 6784 |
| cells-ign-k16 | 4922 |

没抓到的那 3 条，恰好是正包 `v842-chunkfill/NOTES.md` §8.1 覆盖表里「覆盖不到裂纹」的 3 条：
`cells-c4like-k8` 根本没进 cells 臂（`armWorth` 没过）、`cells-c4like-d3-k32` 的 `used` 最大只有 440（闸门没开）、
`cells-c4like-dense64` 每行在首块前半段就填满 `k`，而裂纹落在每块第 512 个候选上 ⇒ 被 first-K 截断吞掉。
**这三条的 PASS 不代表裂纹无害，只代表那条用例覆盖不到。**

## 指纹

- 血统：`v810-rowdma2-nof2`（md5 `90E5445CA0792DA1BBB4E034989BDB11`，131379 B）→ `v842-chunkfill`（md5 `30295F046E284FD41083D7C5667A6526`）→ 本包
- 本包内核 md5 `1F8B1637A973CA4E516317A043F5D16F`，134321 B（+2942 B）；`sid` = 未发；**未发炮**，无任何真机读数
- 生成：`python -X utf8 -B build/cloud24_mk842.py --sabotage`
