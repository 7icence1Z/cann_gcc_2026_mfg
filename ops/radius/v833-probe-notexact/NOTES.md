# v833-probe-notexact

**仪器探针，故意 WA**：要的是逐格 µs，不是 Pass。平台在 c4 WA 之后会把 c5-c8 全 `Skipped`（v819 已证）。

唯一变量：`RadiusCellExact` 函数体第一行直接 `return 1`
⇒ 保留：查询→格分类（`RadiusCellRows` 全部）、建候选（`RadiusCellGroup` 的 slab 循环 + 3 次 `GatherMask` + 哨兵填充 + 尾槽 `-1`）；去掉：每查询的向量复核 + 压实 + 写回。
⇒ `精确复核 = 644 − 本包 c4`。

## 落盘指纹

- 血统：`v810-rowdma2-nof2`（当前纪录，内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`）
- 本包内核 md5 `E5749D8568797994D0C52EAC1868570C`，131578 B（+199 B）
- 生成：`build/cloud24_mk833.py`；**未发**。
- 基准读数：`v810` 的 c4 = **659.090 µs**（同窗口），`v819`（去掉整段落盘）= **643.767 µs**。
- 判据：读数只当"被删段的实价"，不与纪录比分。
