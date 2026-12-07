# v2330-q1probe —— c6 `k=17` 档 Stage 6 真实 op 计数（**探针包，不许发炮**）

- **血统包**：`ops/radius/v2325-us4-slim`
  - 血统 kernel：`op_kernel/radius.cpp`，**258 254 B**，md5 **`DF7DB4AA221CCE2B6FB341D1BA30F3DD`**，`\r\n = 0`
  - 本包 kernel：**259 080 B**，md5 **`9E94C8154E90E52213EFC999D297679D`**，`\r\n = 0`（LF 5 431 行，+33 行）
- **唯一变量**：在 Stage 6 内插 13 个 `RADIUS_PROBE` 计数点；**包内不定义宏**（只有 29 处 `#ifdef RADIUS_PROBE`），
  门禁/提交编译时这 13 块整体消失 ⇒ 与血统包语义等价（只剩 33 行死码体积）。
  | id | 位置（本包行号） | 计什么 |
  |---|---|---|
  | 80 | `radius.cpp:4882` | Stage 6 第 1 个 `syncAll` 前 |
  | 83 | `radius.cpp:4886` | `DataCopyPad(u.dd, gCN[q0])` 的字节数 `nq*4` |
  | 81 | `radius.cpp:4891` | 第 2 个 `syncAll` 前 |
  | 78 / 79 | `4898` / `4899` | `kW` / `kScal`（分支判定） |
  | 90 | `4900` | 本核 `nq` |
  | 89 | `4905` | 进 `else if (kW)` 压实分支 |
  | 84 / 88 | `4927` / `4928` | 每批 `nb` / `gST` 回读字节 `nb*rst*4` |
  | 85 | `4935` | `GatherMask` lane 数 `nb*rst` |
  | 86 | `4941` | `Cast(int64←int32)` lane 数 `nb*kk` |
  | 87 | `4949` | `gO1` 落盘字节 `nb*kk*8` |
  | 82 | `4959` | 第 3 个 `syncAll` 前 |
- **为什么不是已封方向**：不是性能改动，也不动任何计价路径；只回答审计 §8 第 5 项「Stage 6 真实 op 数」。
  Stage 6 此前只有审计模型账（§2.3 ⑥ = 50 c/q，且把 50 归因于「7 道 SyncAll」），**从未数过**。
- **期望值 + 预登记判据**（写在这里，事后按它判）：
  - 期望：`kW=1, kScal=0`，每核 17 批（`rowB=64`），3 个 `syncAll`，`GatherMask` 17 次 × 1536 lane，
    `Cast` 17 次 × 1088 lane，`gST`/`gO1` 各 17 次 DMA；⑥ ≈ **37.5 c/q**（`GatherMask` 1.19 cycle/lane）。
  - 反证：若 `csrok < 40` 或 `Σnq ≠ m` ⇒ 本包读数无效；若 `GatherMask` 次数 ≠ `ceil(nq/64)` 的核数 ⇒ 分支理解错。
- **`bn=40` 实测（判题拓扑，AGENTS #⑳）**：8 个用例全部 `csrok=40`、`Σnq = m`（43264/43008/20480/12288/8192/4320 逐一核对）；
  `k=16` 对照 `csrok=0`（见报告）。**`k=17` 时 40/40 核全部进 Stage 6**。
- **门禁**：`python -B build/v2202_suite/run_suite.py v2330-q1probe` ⇒ **34/34 PASS，RESULT: PASS**。
- **sid**：**未发**（本包只用于本机计数，不进判题台账）。
