# v1989-gmask-all8 —— 解交错 `Gather` → `GatherMask` ＋ 常量用户掩码（八格全覆盖）

**sid = 未发**（常设六门 ＋ 两道专项全绿；**无判题机读数**，本文件出现的任何时间/收益一律 `[UNVERIFIED]`）

---

## 1. 血统与 md5

从 `ops/radius/v1987-all8-newrecord`（36.28 分、判题 8/8 Pass 的记录包）**整目录复制**再改。

| 文件 | md5 | 与父包 |
|---|---|---|
| `op_host/radius.cpp` | `C281F275527B9B83538CD82513BFC720` | **逐字节相同** |
| `op_kernel/radius_tiling.h` | `1036A15004028CF2B3069319C56A7618` | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | `C34C69A6DDB6E9922249C51E8A2A1E88` | **逐字节相同** |
| `op_kernel/radius.cpp` | 父 `B7BEE2BDBB76774AA89B61FA8684D6B6` → 本 `380D1A66EF10C209C4A44ECA9CC34D8F` | **唯一变量**（3501 → 3682 行，LF-only、CRLF=0、CR=0） |

复核：`python -B build\v1989_final_checks.py v1989-gmask-all8` ⇒ `RESULT: PASS`（换行 / md5 / 无符号浮点强转 / UB 预算 / 残留 `Gather` 五项）。

## 2. 唯一变量：解交错的 `Gather` 全部换成 `GatherMask` ＋ 常量位流掩码

**理由（机制层面，不靠测）**：点集是按 `[x0,y0,(z0),x1,y1,(z1),…]` 交错存放的，每个臂都要把它拆成
`DD` 个平面。旧做法是给 `Gather` 喂一张**逐 lane 的 4 B 字节偏移表**（`0,DD*4,2*DD*4,…`，用 8 个 `SetValue`
＋ 倍长 `Adds` 造出来）：`Gather` 每输出一个 lane 就要从 UB **读一个下标**。而"第 `w` 个字第 `b` 位该不该要"
其实只取决于 `(32w+b) % DD == p` —— 这是**常量位流**，可以一次性造好、跨块复用，`GatherMask` 直接吃它
（位序 LSB-first —— `v653-bitscan` 已在判题机确认同一约定）。

掩码算式（`DD=2`）：字 `w` 的偶/奇位 ⇒ `0x55555555` / `0xAAAAAAAA`。
掩码算式（`DD=3`）：`CONST[0]=0x49249249`、`CONST[1]=0x92492492`、`CONST[2]=0x24924924`，
平面 `p` 的第 `w` 个字取 `CONST[(p+w)%3]`。**与 `ops/radius/v1460-gmask/op_kernel/radius.cpp` L1112–1156 的
真机形态逐位一致**（那包唯一过过判题的同族变体；本包只是把它的手法摊到另外三个臂上）。

### 落点（四个臂、八格）

| 臂 | 判题格 | 改动位置 | 掩码槽 |
|---|---|---|---|
| `RadiusSmallDirect` | c1 / c7 | L2317 起；造表段 L2440-2460、解交错 L2487-2500 | `oMSK = oTT + 8192`，**槽距 `(NB+64)*4 = 8448 B`**（`oIX` 8 KB 槽不够放 `DD=3` 的三张表） |
| `RadiusGridScan` | c2 / c3 / c8 | 掩码 L1180、解交错 L1308-1330 | 复用原 `oIX`（`NB*4` B = 8 KB）⇒ **布局零位移**；`DD=3` 要 `32+nwtot` 字 |
| `RadiusCellLoad` | c4 / c5 | `RadiusCellUB::dmsk` L1588（`184*1024`）、`RadiusCellLoad` L1597-1650 | 4 KB 落在查询格 UB 之后的空尾 |
| `RadiusUbDirect` | c6 | `uDSK = 180480` L2774、解交错 L2830-2850 | 2 KB 紧跟 `uYI`（179456+256 float）之后 |

公共算子 `RadiusBuildDeintMask<DD>(pm, nwtot)` L926：`DD=2` 只要 2 条 `Duplicate`；
`DD=3` 是 3 张常量 + 24 个 `SetValue` 种子 + `Adds` 倍长 + ≤7 字标量尾（`s0=0, s1=16, s2=32`，
`T = 32 + nwtot` 字）。每核一次，块循环里反复用。

## 3. 写序（本包最容易被 32 B 粒度咬的地方，写进注释并单独验）

`GatherMask` 落盘按 **32 B = 8 lane** 取整，所以：

1. `GatherMask` 写 `[0, nvu)`（`nvu` = 有效 lane 数） →
2. `PipeBarrier<PIPE_ALL>()` →（标量写 → 向量写必须换域）
3. 若 `nvu < al`：先标量补 `[nvu, (nvu+7)&~7)` 的 `GRID_FAR`（≤7 点，`DD=2` 时每平面各补），
   再 `Duplicate(c_d[nvu8], GRID_FAR, al - nvu8)` 铺满 `[nvu8, al)` →
4. `PipeBarrier<PIPE_V>()`。

**顺序不可换**：先投毒再 `GatherMask`，那 32 B 取整会把 `[nvu, nvu8)` 这段毒写覆掉 —— 父包
`RadiusUbDirect` 原本就是"先投毒后 `Gather`"（`pf=(n>>6)<<6`），换成 `GatherMask` 后必须整段倒过来。
四个臂里 **`SmallDirect` / `GridScan` / `UbDirect` 三臂按上式重排**；`RadiusCellLoad`（c4/c5）是例外，**不需要投毒**：
它的 `bulk` 恒为 8 的倍数（fp32）或 16 的倍数（fp16）⇒ `bulk*DD` 位正好占满整数个 32 位字
⇒ `GatherMask` 落盘恰好 `bulk` 个 lane（`⌈bulk/8⌉·8 == bulk`），一格垃圾都不写，而 `[bulk, len)`
本来由父包同形的标量循环补齐 ⇒ 只保留平面间的 `PIPE_V` 与收尾 `PIPE_ALL`。

`RadiusUbDirect` 另外把末块拆成 `bulk = cnt & ~7`，避免"`n % 512 == 0` 时 `alN == n`、末块 32 B 取整写穿进 `c1`"。

## 4. 刻意**没**改的东西（每条都写了理由，防止"复合改动"）

- **`ix` 压缩下标表照旧**：`GatherMask(sel, ix, mk8, true, nvu, …)`（L1397 命中压实）**仍然读它** ⇒
  表还得造，"造表 0.798 µs 结构性地删不掉"（AGENTS §0.1）这条结论对本包**不变**。本包**不**声称省造表。
  唯一例外是 `RadiusSmallDirect`：它原本有两张表（`ixs` 字节偏移表 + `ixf` 浮点恒等表），
  解交错不再需要 `ixs` ⇒ **只删 `ixs`**，`ixf`（喂 8 条向量算术，省一次 int→float `Cast`）保留。
- **`u.stride` 不挪用**：它在 `RadiusCellRows` 的 `GatherMask(u.hits, u.stride, …)`（L1674）里**还有消费者**
  ⇒ `RadiusCellLoad` 的掩码另起 `dmsk`（4 KB 空尾），不动 `u.stride`。
- **两个兜底 `Gather` 原样保留**：`RadiusRunRangeBlocked`（L574-576）、`RadiusVecGateScanHalf`（L762-764）。
  它们不是八格主路（主路 `GridScan`/cells/`UbDirect` 一旦接住就不会走到），本包不碰 ⇒ 少两个变数。
- 路由（`RadiusRunRange` L3099-3190）、容量/窗口闸、`NB`/`QM`/`blockDim`、host 侧全部**零改动**。

## 5. 验证（全部本地，**只证语义**）

| 门禁 | 结果 |
|---|---|
| `build\_suite_vec.py`（29 用例） | **29/29 PASS** |
| `build\_suite_cells.py`（8 用例） | **8/8 PASS** |
| `build\_suite_seg.py`（13 用例） | **13/13 PASS** |
| `build\v1032_pc.py`（`bn=40`，8 用例） | **8/8 PASS** |
| `build\v1983_c6\test_nonvac.py` | **PASS（0/6 failed）** |
| `build\_prefire_check.py --parent=ops/radius/v1987-all8-newrecord` | **PASS（0 err / 0 warn）** |
| `build\v1989_gmask_tail.py`（四臂 × 尾部投毒，15 格 × `bn∈{1,40}`） | **PASS（0 异常）** |

`v1989_gmask_tail.py` 的 A 列 = 无 `RADIUS_HAVE_VEC`（标量链）、B 列 = 向量臂，逐字节 `A==B`；
每格都取 `n ∉ 8ℕ`：`777 / 2100 / 4099 / 8191 / 600 / 1023 / 1031 / 4097 / 32768`。
**尾部投毒只有这条脚本会跑到**（屏掉它，`[nvu, al)` 的 1e30 就没人验）。

## 6. 插桩执行计数（AGENTS §9 ⑳：报"真跑了几次"，不报"全绿"）

本地 `build/research/2dtile/shim2dt.h` 有全局计数（`ST2 gath=` = `Gather` 次数、
`ST3 gmsk=` = `GatherMask` 次数），`ab2dt` 的 stderr 里原样带出。

**先把两条门禁盲点说清楚（本包新发现，两条都是结构性的）**：

1. 冻结的 `drv.cpp` 写死 `RadiusRunRange<DD, FP16>(a)` ⇒ 第三模板参 `SMALL_US` 恒 `false`
   ⇒ **常设五门一次都进不了 `RadiusSmallDirect`（c1/c7 主路）**。
2. 同一驱动**不注入** `a.bn / a.bid`（`RadiusCoreArgs` 默认 0/0）⇒ `RadiusUbDirect` 的分区闸
   `if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) return false;`（L2734）恒不过
   ⇒ **常设五门一次都进不了 `RadiusUbDirect`（c6 主路）**。

⇒ 新建 `build/v1989_gmask_lib.py`：在 `build/v1989_arms/` 生成一份带 `mode` 开关的驱动副本
（bit0 强制 `SMALL_US=true`、bit1 注入 `a.bn=bn; a.bid=bid`，后者与 `Process()` L3367-3368 的
`GetBlockNum()/GetBlockIdx()` 是**忠实映射**），冻结文件一个字节没动。

读数（`build\v1989_gmask_tail.py` 与 `build\v1989_gmask_counts.py`）：

| 臂 | 用例 | 父包 `gath` | 本包 `gath` | 本包 `gmsk` | `Δgmsk` |
|---|---|---|---|---|---|
| `RadiusGridScan` | `n=777 d2 k8` bn=1 / bn=40 | 4 / 160 | **0 / 0** | 84 / 240 | +4 / +160 |
| `RadiusGridScan` | `n=2100 d3` bn=1 / bn=40 | 6 / 240 | **0 / 0** | 86 / 320 | +6 / +240 |
| `RadiusGridScan` | `n=1031 d2 fp16` bn=1 | 2 | **0** | 42 | +2 |
| `RadiusGridScan` | `n=4099 d2` bn=1 / bn=40 | 18 / 720 | **0 / 0** | 378 / 1080 | +18 / +720 |
| `RadiusUbDirect` | `n=4099 k10` bn=1 / bn=40 | 18 / 720 | **0 / 0** | 378 / 1080 | +18 / +720 |
| `RadiusUbDirect` | `n=8191 k10` bn=1 / bn=40 | 32 / 1280 | **0 / 0** | 672 / 1920 | +32 / +1280 |
| `RadiusUbDirect` | `n=600 k20`、`n=1023 k7` bn=40 | 160 / 160 | **0 / 0** | 240 / 240 | +160 / +160 |
| `RadiusSmallDirect` | `n=777 d2/d3`、`n=4097 d3 k16` bn=40 | 26 / 39 / 117 | **0 / 0 / 0** | 39 / 52 / 156 | +26 / +39 / +117 |
| `RadiusCellLoad` | `n=32768 d2`（m=4000） | 962 | **0** | 32673 | +962 |
| `RadiusCellLoad` | `n=32768 d3`（m=4000） | 384 | **0** | 2181 | +384 |

**读法**：每一行 `Δgmsk ≡ Δgath`（逐次成对）⇒ 删掉的每一次解交错 `Gather` 都**换成了**一次
`GatherMask`，**没有任何一格回退到标量链**（回退会让 `Δgmsk < Δgath`）。`gath` 全部归零
⇒ 四个臂体内已无 `Gather(`（`v1989_final_checks.py` §5 也只列出两个兜底臂的 6 行）。
`n=8191` 那格 `gath=32 = 8 块 × 2 平面`、`n=4099` `18 = 9 × 2`、`n=1023` 单块 ⇒ 与 `NB/CH` 推导一致。

**两条读数纪律（照 AGENTS §8 第 3 条）**：

- `RadiusUbDirect` 是**被调用**的，不是"被跳过所以全绿"：`build/v1989_diag_ubcall.py` 把它的首行闸改成
  `if (true) { return true; }`（宣称命中、什么都不写）⇒ 输出**必然不同**、`gmsk` 归 0；再改回恒 `false`
  （`v1989_diag_ubarm.py`）⇒ 退回 `GridScan`。两次剪臂都改变了读数 ⇒ 该臂确实在跑。
- ⚠️ **`gmsk` 的绝对值在个别格上跨 exe 不可复现**（同一个 `n=777` 格见过 `84 / 126 / 128` 三种读数，
  同一个 exe 连跑 3 遍却稳定同值，见 `build/v1989_diag_reprod.py`）⇒ 判定只用三样东西：
  ① `gath` 是否归零、② `A==B` 是否逐字节相同、③ `Δgath` 与 `Δgmsk` 是否成对。**绝对量级不进结论**。
  怀疑是本地 shim 的 UB 未初始化残留造成的布局差（shim 不是真机模型，本就不该当证据）。

## 7. 预期增益（`[UNVERIFIED]`，只给方向与依据，不给"实测"）

依据：省掉的是"每输出 lane 读一个 4 B 下标"的 `Gather`，换成"每 32 lane 读一个掩码字"的 `GatherMask`；
省下的 lane 数与 `n` 成正比，**与命中率无关**（稠密/稀疏都省）。

| 格 | 臂 | 预期 | 依据 |
|---|---|---|---|
| c1 / c7 | `SmallDirect` | **−0.3% ~ −1.5%** | `n` 小（c1 每核只 ~4 条查询）；但顺带整段删掉 `ixs` 造表（`2×NB` 次 `SetValue` + 倍长 `Adds`），每核一次性开销占比在这两格最大 |
| c2 / c8 | `GridScan` | **−0.5% ~ −2%** | `seg` 多批、每核点集分块多；表**没删**（仍被压实读）⇒ 只省 `Gather` 本体 |
| c3 | `GridScan` fp16 | **−0.5% ~ −2%** | 同上，fp16 走 `RadiusGridScan<,true>` |
| c4 / c5 | `CellLoad` | **−1% ~ −4%** | ms 格 `n ∈ [16k,65k]`（`v534-nruler`）；本地 `n=32768, m=4000` 父包跑了 **962 次**解交错 `Gather`（DD=2）/ **384 次**（DD=3），lane 数最多的地方；且每格要重跑 10 个 slab |
| c6 | `UbDirect` | **−1% ~ −3%** | `n < 8192`、`k % 8 != 0`，`n=8191` 时父包 **32 次** `Gather`（8 块 × 2 平面 × …），单格次数最多 |

**预登记判据（判题机读数回来按这个判，不许事后改口）**：

1. **发炮判据**：`c4 / c5 / c6` 中**至少一格** µs 改善 ≥ **2%** ⇒ 值得发；三格全部 < 2% 且 µs 四格也没有
   ≥ 1.5% 的格 ⇒ 当**负结果**留档，不作为性能炮（回滚到 `v1987-all8-newrecord`）。
2. **反证条件**：任何一格 µs **变慢 > 2%**（`c4 > 584.99×1.02`、`c5 > 266.64×1.02`、`c6 > 423.50×1.02`，
   基准取 `v1987` 那发的判题读数）⇒ 直接判负，不再为它花额度。
3. **8/8 Pass 是前置条件**，不是收益证据（本地 `A==B` 逐字节相同已经排除语义问题，但
   **真机 32 B 落盘粒度 / AICore 无符号浮点禁令 / `GatherMask` 掩码位序三条本地都查不出**，
   见 §8）。

## 8. 本地查不出、必须在判题机上兜的三条（盲点，逐条列证据要求）

1. **32 B 写粒度**（AGENTS §4 第 1 条）：`D=2` 时 `nvu` 常不是 8 的倍数，落盘上界是 `⌈nvu/8⌉·8`
   ⇒ 尾段既可能**写到毒值的范围外**、也可能**没被毒到**。本包用"先 `GatherMask` → 屏障 → 标量补 ≤7 点
   → `Duplicate` 铺满"对付；但 `GatherMask` 在真机是否按 `maskCount` 截断而**不**按 32 B 取整，
   本地 shim 不建模 ⇒ 只能靠判题机首格（c1，`n` 最小）扫出来。
2. **AICore 禁 `unsigned ↔ 浮点` 强转**（AGENTS §4 第 7 条 / ⑱）：本包新增代码全部走 `int32_t`
   （`GatherMask` 的 `dst/src` 必须 `int32_t`），`v1989_final_checks.py` §3 两种形态各 0 处；
   但**兜底臂里旧的 `(float)(…)` 一个字节没动**，风险与父包相同。
3. **掩码位序 LSB-first**：`v653-bitscan` 在判题机上验过 `CompareScalar` 的位序是 LSB-first，
   本包 `RadiusBuildDeintMask` 沿用同一约定（第 `w` 字第 `b` 位 = lane `32w+b`）。
   若 `GatherMask` 与 `CompareScalar` 的位序约定不同，**四个臂会同时错**（都错在"要谁不要谁"上，
   症状是输出整体错位而非个别越界）⇒ 首格就能看出来；`DD=3` 的 `(p+w)%3` 相位尤其只有一个 bit 的容错。

## 9. 复现命令

```powershell
cd D:\cann_gcc_2026_mfg
python -B build\_suite_vec.py      v1989-gmask-all8                      # 29/29
python -B build\_suite_cells.py    v1989-gmask-all8                      # 8/8
python -B build\_suite_seg.py      v1989-gmask-all8                      # 13/13
python -B build\v1032_pc.py        v1989-gmask-all8                      # bn=40, 8/8
python -B build\v1983_c6\test_nonvac.py                                  # PASS
python -B build\_prefire_check.py  ops/radius/v1989-gmask-all8 --parent=ops/radius/v1987-all8-newrecord
python -B build\v1989_gmask_tail.py   v1989-gmask-all8 --parent=v1987-all8-newrecord   # 四臂 × 尾毒
python -B build\v1989_gmask_counts.py v1989-gmask-all8 --parent=v1987-all8-newrecord   # 进臂计数表
python -B build\v1989_final_checks.py v1989-gmask-all8                                 # 换行/md5/强转/UB
```

新增脚本（都不是常设门禁，未写进台账）：`build/v1989_gmask_lib.py`（底盘）、`v1989_gmask_tail.py`、
`v1989_gmask_counts.py`、`v1989_final_checks.py`、`v1989_diag_ubarm.py`、`v1989_diag_ubcall.py`、
`v1989_diag_reprod.py`（后三个只用于"这条臂到底跑没跑"的取证，见 §6）。
`build/` 里的既有脚本**一个字节都没改**。
