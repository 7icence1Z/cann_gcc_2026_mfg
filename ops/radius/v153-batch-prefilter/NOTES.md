# 04 Radius: v153-batch-prefilter

以 v115 为基线，四个上传文件里只改 kernel。查询按 `ptr_y` 定批，扫描同批 `[px[b], px[b+1])`；没有对应 x 批则填空。剔除按全局 `j == i`，每条查询保留自己的输出槽。正半径平方下溢到零时仍执行比较。

每核在批边界读取扫描起止，同批查询复用。第一坐标的差平方已大于 `r²` 时，跳过其余坐标加载及乘加。first-K、fp16 转 fp32、输出布局、核数和 workspace 不变。

```powershell
python tools/pre_submit.py ops/radius/v153-batch-prefilter --base ops/radius/v115-suffixlocal
python tools/contract_oracle.py --strict --kernel ops/radius/v153-batch-prefilter/op_kernel/radius.cpp --workdir build/check-v153
```

本地：core 对拍 519/519；完整内核入口 37/37（每组分别跑 1/3/7/40 核）。同一入口测试下，v115 在中间空 x 批、正半径平方下溢、不同批起点下的全局剔除三组失败。入口测试替代了设备运行时，不能验证 CANN 编译或 µs。

2026-11-17 10:09（北京）：kernel MD5 `202b85c154788d4fe3cd061f07c9968a`。提交 `6afbb7796bd0f9be378ec8f2` 由旧 CLI 的 `--dry` 产生：它实际发出 POST，平台创建了真实判题。CLI 已改为本地预检，不再发请求。

真机复核：返回的四份源码与本地逐字相同，`judge_revision=0`。用例 1 **WA，precision=0.9360416666666667**，用例 2–8 Skipped。WA 耗时不计为速度数据，v115 仍是已过用例 1 的基线。v153 与 v115 同时有语义和扫描实现差异，此结果不能单独证实 golden 跨批。
## §5 提交读数（补记 2026-11-18 05:47）

| 项 | 值 |
|---|---|
| sid | `6afbb7796bd0f9be378ec8f2` |
| 提交时间 | `2026-11-17 10:10:01` |
| 用例 1 | `WA 0.93604 36.661 µs` |
| 用例 2 | `Skipped prec=0` |
| 用例 3–8 | `Skipped`（台账 note：`Wrong Answer`） |

> 本条为 2026-11-18 收口时从 `build/shotlog.tsv` 机械补记（原始读数见台账与 `build/overnight/FIRE_1118.md`），
> 未重新判题、未做任何换算。
