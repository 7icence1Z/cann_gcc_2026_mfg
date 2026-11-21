# v443-probe2 —— v441 探针的第二次尝试：去自旋 + 放大 workspace

> 血统：`ops/radius/v441-mixprobe`（v441 第 2 发在平台上 **Runtime Error**，见其 NOTES §5）。
> 本包 sid：**未发**（发完回填）。

## 1. 变量（两条，都是「消嫌疑」而不是「换机制」）

1. `AivGate` 里 **删掉 4e7 次 `volatile __gm__ int32_t*` 自旋**，改成 `GlobalTensor<int32_t>::GetValue` 直读。
   理由：`Process()` 在最快的 c1 上也要 ~19.5 µs，AIC 探针只要几 µs ⇒ 走到 `AivGate` 时 AIC 必然已写完，
   自旋是多余的；而「裸 `__gm__` 指针 + volatile」是 v441 RE 的头号嫌疑（本仓从来没有在 AIV 上这么读过 GM）。
2. `currentWorkspace` 45056 → **1 MiB**。理由：MIX 内核的生成代码会注入 `matmul::clearWorkspace(workspace)`，
   我们把桩做成了空函数；但框架仍可能按 workspace 首地址去布局 AIC 侧缓冲 ⇒ **45 KB 可能太小**。
   放大不改变语义（我们只用前 40 KB），是纯嫌疑消除。

其余与 v441 逐字节相同：MIX 形态、A/B 全 1.0（C 恒 16.0）、`Mmad` 64×64×16、
`Fixpipe<int8_t,float,CFG_ROW_MAJOR>` + `QF322B8_PRE` + `deqScalar = 1.0f`、数 16 KB 窗口里的 `0x10`、
判定写 `{verdict, magic, cnt16}`、判负写 `out[0] = -2`。

## 2. 判读

| 台面 | 结论 |
|---|---|
| **8/8 Pass** | **int8 通路在平台上真的执行** ⇒ cube 三态方案开工（`build/research/cube3/DESIGN.md`） |
| **Runtime Error** | 自旋/workspace 两条嫌疑排除 ⇒ 嫌疑落到 AIC 侧的 Mmad/Fixpipe/L1-L0 布局本身；下一发把探针砍到只留 `Mmad` + `Fixpipe<float>`（不碰 int8） |
| **Wrong Answer** | 探针跑完了但数不到 `0x10` ⇒ int8 转换真的没发生（比 RE 更强的否定结论） |

## 3. 预期增益

判定包，不做优化。

## 4. 验证

无真机（真机 13:45 已关）。与 v441 的差异全是删除/放大，不含新语义；编译形态与 v442 相同（MIX，已验证 8/8 Pass）。

## 5. 台面结果

sid `6b0130c185ad43bbe03a0661`：**Runtime Error**。去自旋 + workspace 提到 1 MiB 两刀都切了仍然 RE
⇒ 自旋与 workspace 大小**不是**病灶（两条嫌疑同时排除）。
