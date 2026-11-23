# 平台兼容性门槛（TopK / radix-select）

这一页是上机前的硬门槛，不把 CANN 文档兼容性当作 910B 实测结果。

## 必填环境字段

- `product`: 精确 Ascend 产品与芯片型号
- `cann_version`: 完整 CANN 版本
- `api_family`: 使用的 TopK/radix-select API 家族与头文件版本
- `sort32_support`: `supported` / `unsupported` / `unknown`
- `mrgsort_support`: `supported` / `unsupported` / `unknown`
- `padding_policy`: 32 对齐、尾块填充值、无效槽过滤规则
- `workspace_bytes`: 实际 workspace 需求与分配上限
- `tie_break_policy`: `(distance,index)` 确定性规则，含 NaN、`-0`、重复值
- `outbin_match`: 与 baseline 的逐字节结果

## Go / no-go

1. 先确认精确产品和 CANN 版本，再判断 Sort32/MrgSort 是否可用；不能因“TopK 兼容”就推断这些底层 primitive 在目标 AI Core 可用。
2. `sort32` 或 `mrgsort` 为 `unsupported`/`unknown` 时，radix-select 只保留为离线参考路线，不进入硬件 A/B；改用 exact fallback。
3. padding、workspace、tie-break、OUTBIN 任一项不满足，立即回退 baseline，不记录性能收益。
4. 只有同 host declaration、同 fixture、同 binary discipline 下的配对中位数，才可作为候选收益证据。

## 首个窄实验

优先做单变量 `CreateVecIndex` A/B 隔离，避免把索引构建、TopK 选择和距离计算的收益混在一起。实验结果必须同时保存上述字段、编译日志、OUTBIN 校验和以及 c3/c4/c5/c6 的冷/热分位数。

所有本包 CPU 结果仍然只是语义回归，绝不代表 910B 编译或计时通过。
