# v834-probe-nogroup

**仪器探针，故意 WA**：要的是逐格 µs，不是 Pass。平台在 c4 WA 之后会把 c5-c8 全 `Skipped`（v819 已证）。

唯一变量：`RadiusQueryCells` 里对 `RadiusCellGroup` 的那次调用整段跳过
⇒ 保留：查询→格分类（`RadiusCellRows`）；去掉：建候选 + 精确复核 + 写回。
⇒ `建候选 = P1 − 本包 c4`。

## 落盘指纹

- 血统：`v810-rowdma2-nof2`（当前纪录，内核 md5 `90E5445CA0792DA1BBB4E034989BDB11`）
- 本包内核 md5 `7DCF173686CE89705A9E548A788A1B61`，131395 B（+16 B）
- 生成：`build/cloud24_mk833.py`；**未发**。
- 基准读数：`v810` 的 c4 = **659.090 µs**（同窗口），`v819`（去掉整段落盘）= **643.767 µs**。
- 判据：读数只当"被删段的实价"，不与纪录比分。
