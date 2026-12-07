# v2236-c6-newfam-fix —— c6 专用新算法族（全 UB 细网格 / 零 SyncAll / 零 GM scratch）

> ## 🟢 状态：本地验收全绿（2026-12-03 01:1x）
> 主控审计的 **4 条真机硬伤全部修完** + 自发现第 5 条（`GatherMask` int32 落点）+ **第 6 条**（UB 128 B 别名，
> 本轮实测定位并修复）。读数：**34/34 PASS**、**arm 覆盖矩阵 18/18 PASS**、`bn=40` 拓扑 **40/40 核全部真跑新臂**。
> ⚠️ 无设备 ⇒ 一切时间 `[UNVERIFIED]`；**未提交平台**。

## 血统与唯一变量

- 血统：`ops/radius/v2236-c6-newfam-fix/` = `ops/radius/v2228-c6-newfam/`（**已作废，见其 NOTES 红头**）逐目录复制后改
  `op_kernel/radius.cpp`；`v2228` 的血统是 `ops/radius/v2221-s4pack-c4dma/`（md5 `17eafcaff0625e77a16e9996beed97f9`、338 009 B）。
- 本包 `op_kernel/radius.cpp`：**md5 `f1535968ec0c8171f8f3216605a0b53a`**、6369 行、**CRLF = 0**；
  三份上传文件合计 **380 194 B**（红线 390 000，余 9 806 B）。
- `op_host/radius.cpp` / `op_kernel/*_tiling.h` / `tiling_key_radius.h` **逐字节未改**。
- 唯一变量：`RadiusC6XWin<DD, FP16>` 新臂的**正确性修复**（6 条），**不改算法结构**。

## 1. 逐条修复（文件 : 行）

| 编号 | 位置 | 内容 |
|---|---|---|
| F1a | `:3754`（约） | 查询指针 `reinterpret_cast<__gm__ float *>(a.x) + g * 2` ⇒ **`a.y`**（`a.x`=点集、`a.y`=查询集；原写法把点集当查询读） |
| F1b | 函数入口 | 新增 `if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0u) { return false; }` |
| F2 | `:3755–3761` | `MTE2_V` 之后立刻做**标量**消费（`qbf.GetValue`）⇒ 改 `SetFlag/WaitFlag<HardEvent::MTE2_S>(0)` |
| F3 | 池构建入口 | `Duplicate(s0j, (int32_t)0, capP)`（`s0x` 侧已有 `1e30` 铺底）⇒ 消 `ACL 507035` 越界读；`p1j` 同样铺 0 |
| F4a | 写回前 | `gt8 = (gtot + 7) & ~7` 供向量侧使用，`DataCopyPad` 写回长度**仍用精确 `gtot * 8` 字节** |
| F4b/c | `:3777` / `:3789` / `:3792` | 内循环 `PipeBarrier<PIPE_ALL>` ⇒ `PipeBarrier<PIPE_V>()`；V→S 满排空 ⇒ `SetFlag/WaitFlag<V_S>(0)` |
| F5 | `:3598` 门禁 | 去掉 `n & 7`（`n` 不必是 8 的倍数，尾部按 `n8` 投毒） |
| F5b | `:3605` | `qa & 3 == 0` / `(qb-qa) & 3 == 0` **保留**：`m = 4320` 是 160 倍数，`bn = 40 ⇒ 108` 查询/核，两条恒成立 |
| **F7** | `:3633–3634` 等 | **`GatherMask` 落点/索引张量必须是 `int32_t`**（桩 `[146]`，真机同规）⇒ `s0xi` / `p1xi` 按位重解释；`Gather` 偏移表仍保持 `uint32_t`（两表用途不同，不统一） |
| **F8** | `:3614–3616`（预算） | **UB 128 B 别名**：`capP*4 = 33 024 B` 而旧偏移只隔 **32 896 B** ⇒ 每个张量尾 32 lane 与下一个张量头 32 lane 重叠。实测后果：`L3719 Duplicate(s0j, 0, capP)` 把 **`p1x[0..32)` 清成 0.0** ⇒ level-1 把这 32 条误分进高桶。现改为**逐块紧贴、零重叠**：`uSY=0 / uS0X=32768 / uS0J=65792 / uP1X=98816 / uP1J=131840 / uRAW=164864 / uIXC=173056 / uMK=177152 / uEnd=178176 ≤ 188928` |

### F8 的定位证据链（内核 dump，不是模型）

1. `LOADX`（装载后 `s0x[0..8192)`）与真点集 `x` **逐位一致率 1.000000**（8 个 `0.0` 是真实坐标）⇒ 装载段无罪。
2. `P1X`（level-0 后）`(x, j)` 配对相干 **8192/8192**、`j` 是 `{0..8191}` 的置换、两半各自按 `j` 升序 ⇒ level-0 无罪。
3. 最终池从 **`of[1] = 1312` 起连续 32 条** `x = 0.0` 而 `j` 正确 ⇒ 32 = `capP - 8192` = 别名 lane 数。
4. 修 F8 后同一用例 **PASS**，且 `C6DBG true>0` ⇒ 因果闭环。
5. **反证条件（已验）**：若把 32 条换成别的数就说明不是别名 —— 实测恰好 32，且修偏移即愈。

## 2. 验收读数（全部可复现；脚本在 `build/v2236_fix/`）

| 项 | 命令 | 结果 |
|---|---|---|
| 常设 34 用例门禁 | `python -B build\v2202_suite\run_suite.py v2236-c6-newfam-fix` | **34/34 PASS**（`RESULT: PASS`，编译 9.53 s + 运行 1.95 s） |
| 新臂覆盖证明（reach 金丝雀） | `python -B build\v2236_fix\run_fix.py reach` | `C6DBG call=1 true=1 canary=1` ⇒ 新臂是**唯一写者**（哨兵落盘 ⇒ 必须 FAIL，实测 `PASS=0 FAIL=2` ✓） |
| 10 个 c6 形态 × `bn∈{1,3}` | `... run_fix.py fix` | **PASS=20 FAIL=0 / 20**，每条 `C6DBG true>0` |
| 覆盖矩阵（`bn∈{1,3,40}`） | `... run_fix.py cover` | **PASS=18 FAIL=0 / 18**，见下表 |

| 覆盖项 | 用例 | 读数 |
|---|---|---|
| `y != x`（独立点云） | 10 个 c6 形态 | `true>0` ✓ 全 PASS |
| `y == x`（`same=True`, `n=m=8192`） | `same` / `same-ign` / `k31-same` | `same` `true=1` ✓；**`same-ign` `true=0` = 门禁设计**（`a.ignSame` ⇒ 回退旧路，输出仍 PASS）；`k31-same` `true=1` ✓ |
| 极密 `nh > k`（`r=40`, `k=12`） | `dense-nh_gt_k` | `bn=40`: `call=40 true=40` ✓ |
| 极稀 `nh = 0`（`r=0.1`） | `sparse-nh0` | `bn=40`: `call=40 true=40` ✓ |
| `r = 0` | `r0` | `true=0` = **门禁设计**（`!(a.r>0)` ⇒ 回退），输出 PASS ✓ |
| `k = 32`（边界） | `k32` | `true=0` = **门禁设计**（`kk∈[9,31]`），输出 PASS ✓ |
| 非 8 对齐 `n` | `n6003` / `n8off-6003` / `n8off-7001` | `bn=40`: `call=40 true=40` ✓ |
| 判题拓扑 `bn=40` | 上述 5 条 | **40/40 核 `true`** ⇒ 每核 `ok=1`，无回退；`qa = 108·bid`、`qb = 108·(bid+1)` ⇒ **`Σnq = 4320 = m`** ✓ |
| `k∈{9,12,16,31}`、`n∈{6000,6003,7001,8192}`、`nohit` | `fix` 10 条 | 全 PASS ✓ |

## 3. 覆盖漏洞（本轮方法论产出，§20/§21 纪律）

`v2228` 声称的"新臂 18/18、26/26 全绿"**零覆盖**，三层原因：

1. **`bn=40` 被抢占**：本地驱动 `if (bn == 40 && !seg)` 直接走 `RadiusGlobalCSR`；`bn=1` 又撞新臂 `bnv != 40 ⇒ false` ⇒ 绿灯是旧路写的。
2. **钩子在从不执行的位置**：调用点在 `KernelRadius::Process()`（L6029–6034），本地驱动走 `RadiusRunRange` ⇒ 把钩子搬到驱动里包一层 `C6Run`（**仅测试 TU**）。
3. **桩缓冲只有 16 B 堆对齐**：包内（**正确保留**的）`a.x & 31` / `a.y & 31` 在本地必挡 ⇒ 只在测试 TU 内注释这两行。

⇒ **判据**：任何"新臂绿"必须同时打印 `call/true` 计数 + 跑 reach 金丝雀；没有这两个数，绿灯对机制零信息。
`F7`（模板从未实例化）与 `F8`（32 lane 清零）都是**先有这两个数**才暴露的。

## 4. 性能模型（无设备 ⇒ `[UNVERIFIED]`）

- 建池（装载 8192×2 float + 3 轮二分）≈ **2.2 µs**；查询侧 ≈ **700–750 cycle/查询**；c6 单格 ≈ **59–70 µs**
  （基线 c6 真机 **179.860 µs** = 3004 cycle/查询）⇒ 省 ≈ **110–120 µs**（2.6–3.0×）。
- F4 三项（`PIPE_ALL` → `PIPE_V`/`V_S`）预期再省 **20–30 µs**。
- 已知**性能缺陷**（不影响正确性）：8 点采样的 x 覆盖只有 `[-193, 29.5]`（真区间 `[-200, 200]`）⇒ 桶不平衡
  `[1310, 1130, 1208, 4544]`，最大桶 4544 点 ⇒ 每查询最多 3 个 2048 块。修法：`n` 大时改用
  `WholeReduceMax/Min` 或采样 64 点（预期省 5–10 µs）。
- **反证条件**：真机 c6 ≥ 120 µs ⇒ "每查询一次标量写回 + ≤3 块/查询"的本构成本假设错，应改块大小或再切一层桶。

## 5. 红线自检

| 项 | 结果 |
|---|---|
| 上传文件 < 390 000 B | **380 194 B** ✓ |
| `CRLF` | **0** ✓ |
| `workspace[0] = 0` / 零 GM scratch | host 未改；池/查询/输出全在 UB 与 `o0`/`o1` ✓ |
| `SyncAll` | 新臂**零**；仅最外层旧路 ✓ |
| 禁用原语 | 无 `PRINTF`/`fprintf`/`printf`/`getenv`（实测命中 0）；无 `unsigned↔float` 强转；无 `Min/And/Or/Not/MrgSort` ✓ |
| 32 B 对齐 | `a.x`/`a.y` 各一道门（F1b 新增）+ `o0`/`o1` 63 掩码 + `DataCopyPad` 基址 4 查询对齐 = 64 B ✓ |
| 调试残留 | 包内 `C6DBG`/`g_c6` 命中 **0**（计数/探针只在测试 TU） ✓ |
| 冻结区 / git / 平台 | `ops/radius/` 既有包、`data/`、`tools/`、`docs/`、`refs/`、`handoff/ours/`、`.secret/` **一字未改**；**无 git 写操作**；**未提交平台**；sid **未发** |

## 6. 本地测试装置（`build/v2236_fix/`，均不进包）

- `make_pack.py`：从 `v2228` 生成 `v2236`，逐条 patch（断言锚点次数），打印 `CRLF` 与合计大小。
  F1–F8 八条 patch 均已同步进生成器，且生成器现在会**保留手写的 `NOTES.md`**（不被血统包覆盖）；
  ⚠️ **F8 是在落盘后手工改的，生成器的往返一致性（重新生成后 md5 是否仍为 `f1535968…`）尚未复验** —— 若要重新生成，先备份本文件再比 md5。
- `run_fix.py`：模式 `reach | smoke | fix | cover | negctl | dbg`；`C6Run` 包裹 + `C6DBG call/true` + reach 金丝雀；
  `cover` 用 `force_c6` 把驱动的 `bn==40` 直通分支改成 `false`（**仅测试 TU**），从而在判题拓扑 `bn=40` 上真跑新臂。
- `dbg3.py`–`dbg8.py`：从内核 dump（`LOADX/LOADJ/P1X/P1J/POOLX/POOLJ/OFDBG/QDBG/HDBG`）逐层定位。
- ⚠️ **并发纪律**：`build/v2202_suite/_out` 会被别的 agent 清空（本包已踩一次：`FileNotFoundError WinError 2`，重跑即过）
  ⇒ 产物一律写 `build/v2236_fix/_out`，exe 带唯一 tag（`_v36r/_v36s/_v36t/_v36v/_v36d`）。
