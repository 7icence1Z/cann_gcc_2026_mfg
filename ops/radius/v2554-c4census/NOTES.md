# v2554-c4census —— **报告型目录，不是候选包**

- **不建包、不发炮、不跑门禁**：本目录只有这一份 `NOTES.md`，没有 `op_kernel/`、没有 `op_host/`、没有 `CMakeLists.txt`。
  平台提交面不会看到它；请勿把它当 vNNNN 变体记台账。
- 交付正文：`build/c4census/REPORT.md`（c4 静态指令普查 + 单价裁决 + 分母判决）。
- 读数源：`v2552-us4all`（c4 = 424.223 µs）；本机同码 lane 计数 `build/c4pool/LANE_v2502.txt`（c4 421.185 µs）。
- 三条主结论（详见正文）：
  1. **c4 不走 cells 链**：`USE_CSR=1` ⇒ `RadiusGlobalCSR` 先跑且入场门通过（L5987–6006 / L4426–4452），
     `RadiusCellRows/Exact/ExactFast` 执行 0 次；`FORGE_SPEC_1205.md` L80 的 c4 行作废。
  2. **实际臂**：3 813 lane/查询、9.68 vector op/查询、55 757 次标量 get+set/核（294/查询 = 54% 时间）；
     向量只占 9.4~14.8%，**73 与 0.156 两档都不闭合**。
  3. **分母判决**：冠军 tbest 的“157.9 µs 不可能”是 brute-force 假设；实际 lane 只占 tbest 预算 8.1%，
     `m=7 585 / n=24 025 / k=64` 与 tbest 不矛盾，缺口是 85% 非向量体。
- 唯一变量：无（无代码改动）。预期增益：无（报告）。
- 未发；无 sid。
