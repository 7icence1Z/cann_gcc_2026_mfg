# v777-probe-adds

- 血统：`v735-qcells-ncby-n`（md5 `DEDA94B5A45279914314F687E144A922`）
- 唯一变量：在 `RadiusCellExact` 的命中取出前插入**单个** int32 向量运算 `adds`（探针），随后立刻用 `GatherMask` 重建真值 ⇒ 语义与基线逐字节相同。
- 目的：分离 v774 的 rc=507015 到底来自哪个运算（那一发把 `Adds<int32>` 与 `Gather` 放在同一段，且索引越界）。
- 索引/长度全部封顶 64 槽，界内。
- `Pass` ⇒ 该运算真机可用；`RE/507015` ⇒ 不可用。
- md5 `98BE7D5DA1609E396A0CC23A79D9AE69`，161180 B（+444）。
