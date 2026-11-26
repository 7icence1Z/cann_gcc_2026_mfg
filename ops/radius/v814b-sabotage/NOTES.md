# v814b-sabotage（**不发炮**，只用于证明 v814 的分支被执行）

`v814-rowfull` 的 `Duplicate(u.i32,(int32_t)i,kk)` → `Duplicate(u.i32,(int32_t)7,kk)`。
预期：`build/_suite_cells.py v814b-sabotage` **必须 FAIL**；若 PASS ⇒ v814 的整行镜像分支在本地门禁里根本没被跑到，它 10/10 的 PASS 不能当等价性证据。
