# v110-vec —— Tier A 向量路径（fp32 且 256 ≤ n ≤ 8192）

## 一句话

把 x 整块搬进 UB 并用 `Gather` 解交错成三列常驻，每条查询用向量单元**一遍算完全部 n 个点**的 d²，
用 `WholeReduceMax` 压成"每 64 点一个 gate"，只有 gate > 0 的 64 点块才退回标量逐点收尾 ——
所以 **first-K 按扫描序截断**这条契约的语义与 v102 逐字节等价
（本地 645 用例 0 处不一致，其中 126 个是专门逼向量路径的大 shape；把指示向量故意改成恒 0 后 256 处不一致 ⇒ 路径确实被走到）。

## 预期与读法

**预期**：用例 1（fp32）的 `time_us` 从 v102 的 42.510 显著下降，目标 13~16 µs。
扫描预算：每查询约 13 条向量指令（每条 repeat = np/64 ≤ 128）+ 2 次跨流水线同步。

**读法**（按可能性排）：

| 平台读数 | 结论 |
|---|---|
| 用例 1 Pass 且 `time_us` ≈ 13~17 µs | 向量路径生效，扫描从 31.6 µs 压到 1~3 µs。下一步攻固定开销（10.893 µs） |
| 用例 1 Pass 且 `time_us` 仍 ≈ 42.5 µs | **Tier A 没触发**：真实 N > 8192 或不是 fp32。此时本包与 v102 等价，需改成"按查询分块解交错"取消 n 上限 |
| 用例 1 Pass 且 `time_us` 在 20~40 µs | 向量路径触发了但 Gather/同步比预算贵，看差多少再决定加宽块还是换 Plan A |
| Compile Error | API 形态问题（`Gather` / `WholeReduceMax` / `TPosition` 构造 / `HardEvent::V_S` 之一），按报错逐个改 |
| Runtime Error | UB 越界或 32 B 对齐：先查 UB 总量（本包峰值 ≈ 149 KB @ n=8192）与列视图基址 |
| WA | 语义侧问题，与 v102 同级，看 precision 是否 < 1 |

## UB 预算（n = 8192 时）

| 段 | 字节 |
|---|---|
| c0 / c1 / c2（各 np 个 float） | 3 × 32 768 = 98 304 |
| d2 / tt（与解交错阶段的 raw/idx 复用同一块 work 区） | 2 × 32 768 = 65 536 |
| 索引表 1 份（4 KB）+ gate（rep×8）+ tmp | ≈ 4.7 KB |
| **合计** | **≈ 166 KB**（可用 ~176 KB ✅） |

## 同步预算

- 解交错：整段 1 次 `PIPE_ALL`（三列填哨兵后）+ 每块 1 次 `MTE2_V`
- 每查询：`S_V`（上一查询标量读 → 本查询向量写）+ `V_S`（规约出 gate 后读标量）**共 2 次**
  —— 上届实测每次排空约 0.3 µs，所以刻意压到最小。

## 关键实现细节（都是本地查不出来、只能靠文档/实证核死的地方）

1. **必须用 `Gather` 取列**：x 是 `[N,3]` 连续，点的三个分量间隔 12 B，而搬运算子最小粒度 32 B
   ⇒ `DataCopy` / `DataCopyPad` 都取不出列（`docs/research/vector_api.md` §2.8）。

2. **`Gather` 的 `srcOffset` 与 `srcBaseAddr` 都是字节域，不是元素域。**
   依据：`refs/others/code/op_kernel/linalg_pinv.cpp:63` 写 `indices.SetValue(i, i * pitch * sizeof(float))`、
   `:67` 写 `Gather(norms, matrix, indices, column * sizeof(float), n)` —— 两处都显式乘 4。
   所以索引表存 `e * DD * 4`（3 维 ⇒ 12 字节步长），另两列靠 `srcBaseAddr = 4 / 8` 取，三列共用一份索引表。
   （`docs/research/vector_api.md` §2.6 记的"元素偏移"是**错的**，已按实证推翻。）

3. **`DataCopy` 的 count 会静默向下取整到 32 B**（8 个 fp32）⇒ 尾部残块按 `nf8 = (nf + 7) & ~7`
   向上取整，否则最后几个分量搬不进来（本地桩全绿、真机必 WA）。

4. **哨兵只能整段写**：`Duplicate(c0, FAR, np)` 的基址是列首（32 B 对齐）；若只写 `[n, np)` 那段，
   基址 `n` 不是 32 B 对齐，向量写会触发 ACL 507035。

5. **补齐区不用 0 填**：0 会在原点附近假命中；用 1e30 ⇒ d2 = inf ⇒ 指示恒 0。

6. `SetGlobalBuffer` 用**单参数**形态（本仓 `refs/ascendc-example-celu/.../celu.h:85` 实证）。

7. 规约用 **`WholeReduceMax(dst, src, mask, repeatTimes, dstRepStride, srcBlkStride, srcRepStride)`**，
   `mask` 是 `uint64_t[2]` 车道位掩码（全 1 = fp32 一个 repeat 的 64 个元素全选）、`srcRepStride = 8`（32 B 块）、
   `dstRepStride = 1` ⇒ 结果落在 `gg[r*8]`。依据：`linalg_pinv.cpp:70` `WholeReduceMax(red, prod, mask, 1, 1, 1, 8)`
   与 `:69` 的 `uint64_t mask[2] = {available, 0}`。
   （原定的 7 参 `ReduceMax(…, mask, repeat, srcRepStride, calIndex)` 只有文档依据、无仓内实证，已放弃。）

## 兜底

`n < 256`、`n > 8192`、fp16 三种形状继续走 v102 的标量路径 ⇒ 这些形状的读数应与 v102 相同。

## 自检

- `tools/radius_hostsim_vec.py`（带 AscendC 向量桩的对照台，桩里 Gather 按**字节域**实现）645 用例 **0 处不一致**
- 覆盖性反证：把指示向量故意改成恒 0 后 **256 处不一致** ⇒ 向量路径确实被走到
- `tools/pre_submit.py` 5 段全 PASS（S2：8 文件 31 351 B；`workspace_bytes = 0`）
