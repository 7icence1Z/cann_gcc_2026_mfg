# `v2281b-probe-nospok` —— **本地探针包，永不提交**

由 `v2281-c3-runsort` 整目录复制，唯一改动：在 `spOK = spCal && (al64 <= spNmax);` 之后插入一行
`spOK = false;`，把本机 hostsim 强制到**判题机世界 B**的臂上（本机 `RadiusSortCalib` 四条腿全过
⇒ c3 走 `spOK = true` 的批量臂，逐查询那一段一次都不执行 —— 交付包 c3 计数 `sort32=120 mrg=600` = 纯 calib 即证据）。

用途：让 `build/v2202_suite/run_suite.py` 的 golden 对拍覆盖到 v2281 的逐查询臂。

读数（34/34 PASS）：`csr-c3-d2k64-f16 b40 sort32=507 mrg=987 calib=40 poolG=0`
（+387 / +387 = 387 条查询各走 1 次 96-lane 排序；此时 `nh ≤ 96` 本地造不出 256 分支，见 `v2281c`）。

**不提交平台**：`spOK` 恒 false 会让 c4/c5/c6 掉出整池排序，是明确的负收益包。
