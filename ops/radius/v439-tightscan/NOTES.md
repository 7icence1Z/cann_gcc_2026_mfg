# v439-tightscan —— 同一条 d2 链，少付「同步 + 标量账 + 死写」

- **sid：未发**（本包尚未上判题机；不要引用任何别的炮的 sid）
- **血统包**：`ops/radius/v431-pairnb`，`op_kernel/radius.cpp` md5 `B2ED181809CB6FFA6BFA5B7D41289903`（101 649 B）
- 本包 `op_kernel/radius.cpp` md5 `8A666E12A018C94AF7FB0790CA85CE96`（104 006 B，+2 357 B 全是注释）
- 除 `RadiusGridScan`（fp32 `!seg` 稠密臂，c4 走的就是它）外，**一个字节没动**：
  `RadiusScanQuery`、`RadiusVecGateScan`、`RadiusVecGateScanHalf`、写端 `RadiusPut`、host、tiling、路由门全同基线。

## 1. 唯一变量（四处，同一件事：把每 (查询, 块) 的固定开销压掉）

| # | 位置（本包 `op_kernel/radius.cpp`） | 基线 | 本包 |
|---|---|---|---|
| A | L1228–L1231 | `PipeBarrier<PIPE_ALL>()`（V 写完 `sel` → 标量读） | `SetFlag/WaitFlag<HardEvent::V_S>(2)` |
| B | L1201/L1211/L1223 | d2 链 / `CompareScalar` / `GatherMask` 之间夹 **3 条** `PipeBarrier<PIPE_V>()` | 全删（V 流水硬件顺序执行） |
| C | L1178–L1183 / L1241 | 每 (查询, 块) 6 次 UB 标量访问：`qfl.GetValue` + `qy0/qy1` + `qct.GetValue` + `qct.SetValue` + `qfl.SetValue` | 4 次：**`qfl` 整块删除**，完成标记由 `qct` 自己承担（`cntq >= kk`），`qct.GetValue` 兼作守门与计数 |
| D | L1155–L1165 | 每块无条件 `Duplicate(c0/c1[/c2], GRID_FAR, NB)` = **24 KB 死写** | 只在末块（`al > nvu`）投毒，整块时**零长度** |

D 的语义论证：整块时 `al == nvu`，`[0, al)` 紧接着被 `Gather` 全段覆写 ⇒ 被毒的那段根本没人读；
非整块时仍按 `al` 投毒（与基线同），且 `GatherMask` 的 `maskCount = nvu` 本来就截断补位。

## 2. 为什么不是已封方向

- 没碰 **fp16 扫描**（`B/A = 1.056`，已闭）、**写端攒批**（`v381/382/383/384` 三负一 WA）、
  **造表向量化**（`oIX` 那个位置 4 读数 0 成）、**块 AABB 预筛**（跳过率 0.000）。
- 没碰 **`MulAddDst`/FMA**：`d2` 换一次舍入就改末位 ⇒ 必 WA。这条是 AGENTS 里判死的，本包一行 FMA 都没有。
- 没碰 `NB`、没碰路由门、没碰 `CompareScalar` 的 `maskCount` 与 `GatherMask` 的入参形态（逐字与基线同）。
- 不属于「再造一层逻辑」：全部改动都是**删**——删屏障、删一个标志位、删一段死写。

## 3. 预期增益与判据（`[UNVERIFIED]`，无判题机读数）

- 逐项预期（真机常量：每次 UB 标量 `GetValue/SetValue` ≈ 9.4 cyc；`PipeBarrier<PIPE_V>` 值一次流水排空；
  `PIPE_ALL` 值 V/S/MTE 三条流水互等）：C 省 **~18.8 cyc/(查询,块)**，A+B 省一次全屏障 + 三次 V 排空。
- 判据：c4（`m≈25750, K≥64, D=2, !seg, fp32`）的 µs。基线 `v431-pairnb` 均分 22.09。
  **若 c4 降幅 < 10% ⇒ 本方向关闭**（说明 c4 的 1 560 µs 不在这些固定项里，而在 d2 链的 UB 带宽上）。
- 反证条件：`_suite_vec` 29/29 与真机 OUTBIN 逐字节相同 ⇒ 语义零漂移；若判题机 WA ⇒ 立刻停机复查 A/D。

## 4. 本包**没有**做的事（写给下一个接手的人，省得重走）

- **128/256 lane 分组融合**：在 UB 是 load-store 架构上**不省任何字节**（每条向量指令都要读 UB 写 UB），
  而指令数 ×16。带宽账见 `build/devlab/notes/TIGHTLOOP.md` §3：`d2` 五趟 = 43 B/点 是**逐指令流量**，
  不是"整块写回再读"，分组也搬 43 B/点。
- **按列 `DataCopyPad` 去交织**（`NRC_GM_PLANE=1`）：代码路径在本包里保留但**默认仍走 0**（contiguous + `Gather`）。
  理由：真实 c4 每块被 `QM=512` 条驻留查询共用 ⇒ `Gather` 的 48 KB 摊到每 (查询,块) 只剩 0.09 KB；
  换成分块 4 B 的跨步 DMA（2 048 个 4 B 事务/块）风险大于收益，且该路径**从未在真机验证过**。
- **双缓冲 prefetch**：c4 每核每块要算 512 条查询，`DataCopy` 的 ~71 cyc 已经在查询循环后面完全隐藏
  ⇒ 收益 < 0.1%，不值得引入一份新 UB 槽和第二个 MTE2 事件（多一处数据竞争面）。
