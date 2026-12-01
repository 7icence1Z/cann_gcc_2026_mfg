# v2012-cells-il8 — Stage-Major 行组装（cells 臂 `RadiusCellExactFast` 的 IL 化）

## 血统
- 整目录复制自 **`v2010-all8-unblock`**（37.81 分，`[REAL]`）。
- 3 个文件与 v2010 **逐字节相同**：
  - `op_host/radius.cpp` `13 440 B` md5 `c281f275527b9b83538cd82513bfc720`
  - `op_kernel/radius_tiling.h` `1 562 B` md5 `1036a15004028cf2b3069319c56a7618`
  - `op_kernel/tiling_key_radius.h` `1 146 B` md5 `c34c69a6ddb6e9922249c51e8a2a1e88`
- `op_kernel/radius.cpp` `302 678 B`（父包 `298 915 B`，+3 763 B 全是注释 + 4 行代码），
  4 文件合计 `319 026 B < 390 KB`，**LF-only（`\r\n == 0`）**，`workspace = 0`（host 未动）。

## 唯一机制变量（一处，`op_kernel/radius.cpp` 的 `RadiusCellExactFast`）
**把"行组装"从"逐查询 5 条 op"升成"每批 6 条 op"（Stage-Major）。**

父包里同一个组装链有**两份实现**：
| 路 | 谁走 | 形态 | 价 |
|---|---|---|---|
| ④ 宽收尾 | `canB == true` 的 `cov` 条查询 | 6 条 `cov*kk`-lane op，**每批一次** | ≈46 cyc/查询 |
| ⑤ 尾路 | `canB == false`，或 `rem % Tb != 0` 的余数 | `Cast`+`Mins`+`Adds`+`Muls`+`Adds` 共 **5 条 `kk`-lane op + 5 道屏障，逐查询** | **≈365 cyc/查询**（`kk<=64` ⇒ 每条都落在 `p=max(73,0.036·lanes)=73` 的固定价区，见 `OPLAW 律2′`） |

`canB = (DD==2||DD==3) && used>0 && al>0 && (Tb>=2) && (nq>=Tb)`，`Tb = 4096/al`。
⇒ **`al > 2048`（即 `used > 2048`）时整批全部落进 ⑤**，而判题 c5 的 `used` 中位 **2 056** ⇒ `al = 2 112` ⇒ `Tb = 1`（`[REPO]` `census_REPORT.md`/`TMAX.md`）。
**所以 c5 这一格 100% 走 ⑤**，白付 5×73 ≈ 365 cycle/查询（`[MODEL]`，按 `F`=1 803 cyc/µs 折 c5 的 3 075 cyc/查询 = 12%）。

本包的动作：
1. **`iT1B`（`(i+1)` 逐 lane 乘数）无条件为全部 `rem` 条查询铺好**（父包只在 `canB` 里铺，`if` 去掉，`Duplicate` 循环与 `PipeBarrier` 一字未改）。
2. **删掉 ⑤ 的 5 条组装 op**，改由批级 `Stage-Major 组装` 覆盖 **`tot = rem*kk`**（父包的 ④ 只覆盖 `cov*kk`）。
3. ⑤ 里的 `Duplicate(-1)` / `GatherMask` 落点从 `u.work[0]` 换成 **`u.work[qq*kk]`**（与批级组装的槽位一致，省掉父包那次 `Cast(u.i32tie[qq*kk], u.work, kk)` 搬运）。
4. **显式 `V_MTE3` 单次握手**：`SetFlag<HardEvent::V_MTE3>(0)+WaitFlag` 替掉落盘前的 `PipeBarrier<PIPE_ALL>()`（真正的依赖只有 "V 写 `o0tie/o1tie` → MTE3 读"，`PIPE_ALL` 是它的超集）。批级一次，`MTE3_V` 收尾握手原样保留。

### 逐位等价性（三段，都可逐字核）
1. 两路的组装链本来就是**同一个式子** `(min(work,0)+1)*(i+1) − 1`：命中 `work=j>=0 ⇒ 1*(i+1)−1 = i`；空槽 `work=−1 ⇒ 0−1 = −1`。
2. ④ 用 `Mul(idtie, idtie, iT1B, tot)`、⑤ 用 `Muls(idtie, idtie, (float)(i+1), kk)`；`iT1B[qq*kk+j] = (float)(i+1)` 逐 lane 相同 ⇒ 同一次 IEEE 乘法。
3. ⑤ 的 `ignSame` 暂存 **`u.work` → `u.term`**：父包靠"每查询立刻 `Cast` 进 `u.i32tie"免疫冲掉早期槽位；本包把 `Cast` 推后到批级，所以暂存必须离开 `u.work`。选 `u.term` 的依据与 ④ 段逐字相同 —— `d` 循环最后一个 `Add` 之后 `tB` 即死（父包的 `ignSame` 本来就在那里借 `tB`）⇒ **零新增 UB、零 UB 布局位移、两条 `static_assert` 一字未动**。
- 不碰：`d2` 浮点累加序、`CompareScalar` 的掩码 bit 序、候选集与顺序、`GatherMask` 的溢出语义、`SyncAll`、`workspace`。

### ⚠️ 明确**不**做（父包内已有反证）
**"批级一次 `Duplicate(-1)` 覆盖 `bq*kk`"** —— `RadiusCellExactFast` 的空槽预填**必须逐查询**：`GatherMask` 把读到的**全部**置位写出，命中数 `nh > kk` 时会溢出到下一槽，批级只填一次会被上一条的溢出污染（v2010 包内注释记载 **2026-11-29 对拍抓到**）。本包因此保留了 `Duplicate`+`GatherMask` 的**逐查询流水**，只改落点。
**`GatherMask` 合并成一次宽调用**同样不做（跨查询合并会丢"命中属于哪条查询"，且溢出语义不等价）。

## 🔴 对 `arch-c4c5-10x` PLAN §0-F2（`c5 nc 40 → 48`）的**否决**（重要，别照发）
PLAN 提议 c5 的 `nc` 40→48，让每格 `used ≈ 1 720` ⇒ `al = 1 728` ⇒ `Tb = 2`，净 −225 cyc/查询（−9%）。**账错了：它把 48 格均匀摊给了 40 个核，而实际是取 `max` 而不是取平均。**
- `RadiusQueryCells` 的格归属是 `ticket = cell*a.m/nc` 落在 `[qs0, qs1)` 的块里 ⇒ **每核的格数 = ⌈nc/blockDim⌉ 的分片**。host `wide_axis`（host L64：`n>=8192` ⇒ true）让 c5 拿到 `cap = block_dim` 全核（判题 AIV=40，`AGENTS §4(b)`）。
- `nc = 40` 时**每核恰好 1 格**（这是设计意图，v735 注释逐字写着"每核全点扫描 = ceil(nc/40) 遍"）。
- `nc = 48` ⇒ 40 个块里 **8 个块各拿 2 格** ⇒ 这 8 个核的工作量 = **2×(n 点扫描 + m/48 条查询)**。核间无同步 ⇒ 机身时间 = **最慢核**：
  - 父包（nc=40，1 格/核）≈ `n·s + 128.7·p` = 395 7xx cycle = 219.5 µs ✓（与实测对上）
  - nc=48 ⇒ 慢核 = `2·n·s + 214.5·p` ≈ 676 5xx cycle ⇒ **≈ 375 µs = c5 +71%**
- 用实测反解的数代入（`n·s/128.7 = 396`、`p = 3 075 − 396 = 2 679`）：
  `2×50 965 + 214.5×2 679 = 676 576 cycle = 375 µs` vs 现在的 `395 752 = 219.5 µs`。**结论：nc=48 是灾难，不是 −9%。**
- 若要走"更小格"的路，唯一**负载均衡**的选法是 `nc = 80`（每核 2 格，2 的整数倍），但点扫描翻倍 = `+518 cyc/查询`，把几何链省下的 ~304 全吃掉（这与 v1991 实测 nc=80 的 c5 `371.1` vs `317.1` 方向一致）。**⇒ 本包不动 `nc`。**

## `[UNVERIFIED]` 预期增益
- **c5**：`219.494 µs → ~197 µs`（−10%，`+2.6` 单格分 ⇒ 均分 `+0.33`）。依据：每查询省 `≈319` cycle（365−46）÷ 3 075 = 10.4%。**假设：实际触发 ⑤ 的查询占 c5 的绝大多数**（`al>2048` 是格内中位情形，但若判题 c5 有一部分 `al<=2048` 则收益按比例缩）。
- **c4**：**预期 ≈0 或略正**。c4 `al ≈ 512`、`Tb = 4`、`qb = 16`（`kk<=32`）⇒ `rem % Tb == 0`，父包本来就整批走 ④、尾路一次不跑 ⇒ 本包只是把 ④ 的覆盖从 `cov` 扩到 `rem`（同一个 `tot`）。**c4 的 `PipeBarrier<PIPE_ALL>`→`V_MTE3` 只值个位数 cycle。**
- **c1/c2/c3/c6/c7/c8**：路径不进 `RadiusCellExactFast`（或 `!fastOk`）⇒ 逐字节等价，**预期 0**。
- 反证条件（预登记）：若 c5 未降到 `< 210 µs`，则"⑤ 的逐查询组装值 365 cycle"这一条不成立 ⇒ 不调参、直接回滚。

## 门禁（全部本地，只证语义；`[REAL]` 只留给判题机）
```
python -B build\_prefire_check.py ops/radius/v2012-cells-il8   → RESULT: PASS  (0 err / 0 warn)
python -B build\_suite_vec.py    v2012-cells-il8               → RESULT: PASS  (0 不一致 / 29)
python -B build\_suite_cells.py  v2012-cells-il8               → RESULT: PASS  (0 不一致 / 8)
python -B build\_suite_seg.py    v2012-cells-il8               → RESULT: PASS  (0 不一致 / 13)
python -B build\v1032_pc.py     v2012-cells-il8 40            → RESULT: PASS  (0 不一致 / 8)   ← bn=40 判题拓扑
```
### 覆盖度**自报**（`AGENTS §9-⑳` 要求，不做假）
- 五道门全部 `A==B`，**但它们只证"新旧输出一致"，不证"新分支真跑了"**。
- 本包的改动落在 `RadiusCellExactFast` 的 ⑤ 尾路；该路**只在 `fastOk && cleanSinglePass && used>2048`** 时被批内触发。
  `build/v1032_pc.py` 的 `cells-c4like-dense64` 按 `AGENTS §4(d-2)` 是 `h ≫ k` 超稠密档 ⇒ `used+need > capacity` ⇒ 走 `cleanSinglePass=false` 的慢路 `RadiusCellExact`，**不覆盖本包**。
  ⇒ **"⑤ 尾路在本地用例里被触发了多少次"= 未插桩、未验证**（10 分钟窗口内没排上插桩）。若判题 c5 未降，第一件事是插桩数 ⑤ 的进入次数。
- 概率性分支 / 每核工作量分支：本包**不新增任何依赖 `blockDim`/`nOwn`/`cap` 的分支**，`bn=40` 与 `bn=1` 走同一条代码，8/8 一致。

## 未发
- sid：**未发**（本包没上过判题机，`[UNVERIFIED]` 一切性能数字）。
