# v838b-sabotage —— **反向验证包，绝不许发炮**

**血统**：同 `ops/radius/v838-nodry`（同一生成器 `--sabotage`），内核 md5 `630E6B43ED5E1313AD344F2B955F64D6`、165378 B。
**唯一差别**：`op_kernel/radius.cpp` L2094 的 `Duplicate(u.i32,(int32_t)i,nacc)` ⇒ `(int32_t)(i+1000000)`
⇒ fast path 写出的 row0 全错。

**用途**：证明 `build/_suite_cells.py` 真能抓到 v838 新增/保留的这条 fast path。
- 本包 FAIL 且 `v838-nodry` PASS ⇒ 新路径确实被执行。
- 本包也 PASS ⇒ 该路径没进本地门禁 ⇒ `v838-nodry` 整包作废。

**状态：未发炮**（也不许发）。期望判读：`_suite_cells.py` = FAIL。
