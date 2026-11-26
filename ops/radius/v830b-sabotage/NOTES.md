# v830b-sabotage —— **反向验证包，绝不许发炮**

**血统**：同 `ops/radius/v830-bseg`（同一生成器 `--sabotage`），内核 md5 `3FCB3E13427E3880CA878CD3CD3EDEEF`、133351 B。
**唯一差别**：`op_kernel/radius.cpp` **L1634** 把「下标 → 坐标」的 lane 映射故意写坏 ——
`Adds(u.term,u.packed(3)[sel0],-(float)st,nsel)` ⇒ `... -(float)st + 8.0f ...`，
即每个候选的坐标都取自 **lane+8** 那个点（其余一个字不动）。

**用途**：证明 `build/_suite_cells.py` 真能抓到 `v830-bseg` 新增的那条分支。
- 若 `_suite_cells.py` 在**这个包上 FAIL**、在 `v830-bseg` 上 PASS ⇒ 新分支确实被执行，`v830-bseg` 的 PASS 不是空转。
- 若这个包也 PASS ⇒ 新分支没进本地门禁（`v814` 那类假读数，§12.5）⇒ `v830-bseg` 整包作废。
- 顺带可证 `_suite_vec.py`（29 用例，`m≤97` ⇒ 不进 cells 臂）**对本机制完全无感**：它在本包上应当仍然 PASS。

**状态：未发炮**（也不许发）。期望判读：`_suite_cells.py` = FAIL，`_suite_vec.py` = PASS。
