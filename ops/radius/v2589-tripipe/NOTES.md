# v2589-tripipe —— `RadiusGlobalCSR` 两级预取 → 4 环槽多级预取（**预期收益下调，见 §6**）

> 状态：**语义门全绿、判题拓扑 `bn=40` 全绿、机制 100% 触发；本包未发（无 sid）**。
> 本机无 NPU / 无判题额度 ⇒ 本文所有 µs 一律 `[UNVERIFIED]`（预期值 + 依据 + 反证条件），
> 只有 `_suite`/`c4sel_count` 的**计数与逐字节 golden** 是本地实测。

---

## 1. 血统与文件清单

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2571-yub` |
| 血统 kernel md5 | `c362617b95b74b3378008a34332fb4f86`（366 099 B / 6 417 行） |
| 血统 4 文件合计 | 394 711 B（余量 4 649 B） |
| 本包 kernel md5 | `9c854de4d284ff2d8d7e26a87b92d9c5`（367 453 B / **6 432 行**，+1 354 B / +15 行） |
| 本包 4 文件合计 | **396 065 B**（< 399 360 B，余量 **3 295 B**） |

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 367 453 | `9c854de4d284ff2d8d7e26a87b92d9c5` |
| `op_host/radius.cpp` | 23 620 | `b1388428c26c362b432e9d82a2a81a3f` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` |

- host / tiling / tiling_key 三件与血统**逐字节相同**（md5 一致）；只有 kernel 改。
- 血统包 4 件复核：md5 与本表一致，**一个字节没动**。
- 编码：`CRLF=0`、`CR=0`、`LF=6 432`、`U+FFFD=0`、控制字符（除 `\n\t`）=0。

---

## 2. 唯一变量（具体到文件与行）

**唯一变量：`op_kernel/radius.cpp` 的 `RadiusGlobalCSR<DD,FP16,SyncFn>` 里，把"工作槽 `[0,halfP)` + 单预取槽 `[halfP,pcap)` 的两半轮转"换成"独立工作槽 + 4 个固定环槽，按 `cell & 3` 选槽，预取提前 `NP-1` 格"（`NP = clamp(floor(pcap/al64), 2, 4)`）。**

| 行 | 内容 |
|---|---|
| L5097–L5099 | 环槽账本：`pfOff`（父包路径槽基址）、`pfCell[4]`（槽 → 承载格号）、`pfBase[4]`（槽 → 槽基址） |
| L5167–L5178 | `RING_S = (pcap/5) & ~63`、`RING0 = RING_S`、`triOn` 门、`npRing = pcap/al64`、`ringAhead = clamp(npRing,4)-1`、`pfHit`/`pfSrc` 二选一、消费后清槽 |
| L5318–L5323 | 消费端：`Adds(u.ppx, u.ppx[pfSrc], 0.0f, al)`（父包此位置是常量 `halfP`） |
| L5346–L5405 | 发射端：`nc = c + (triOn ? ringAhead : 1)`；写槽 `RING0 + (nc&3)*RING_S`；槽宽 `slCap = triOn ? RING_S : halfP`；成功后 `pfCell[nc&3]=nc / pfBase[nc&3]=slN` |

槽布局（`DD=2`：`pcap=4096`，`RING_S=768`；`DD=3`：`pcap=2048`，`RING_S=384`）：

```
[0, RING_S)              工作槽（消费端恒从 pfSrc 拷到 0）
[RING_S + r*RING_S, +RING_S)  r = 0..3   环槽；槽号 = 目标格 & 3
```

**门（逐字）**：

```cpp
const bool triOn = (!useHalo) && (!f16s) && (al64 * 3 <= pcap) && (al64 <= RING_S);
```

- `triOn` 为假 ⇒ 用 `pfC`/`pfOff` 走父包路径：`slN = halfP`、`pfOff = halfP`、消费 `u.ppx[pfOff]` ⇒ **输出与父包逐字节一致**（`pfOff` 只是把父包的常量 `halfP` 记成变量，值恒等）。
- `NP = floor(pcap/al64) == 2` ⇒ `al64*3 > pcap` ⇒ `triOn == false` ⇒ **必走父包路径**（规格要求的 NP==2 退化由这条门自然满足）。
- `NP >= 3` 且 `al64 <= RING_S` 时启用 4 环槽；`c4` 的 `al64` 上限实测 **320**（§5），`RING_S=768` 足够。

**安全性（不变量，逐条）**：

1. 槽位映射与 `al64` 无关（`cell & 3`），写槽与读槽由同一个 `(nc&3)` 决定 ⇒ 不存在"写一处读另一处"。
2. 任一时刻在飞的只有 `c+1..c+3` 三格（`ringAhead<=3`），当前格 `c` 占 `c&3`，而发射目标是 `(c+ahead)&3 ∈ {(c+1)&3,(c+2)&3,(c+3)&3}`，**永不等于 `c&3`** ⇒ 不会覆盖正在消费的槽。
3. `pfCell[slot] == c` 是唯一消费凭据；清空发生在消费格起始（L5178），发射格成功后才写入（L5403）⇒ 过期 `pfCell` 只会导致"不命中改直填"，不会读到别人的数据。
4. 每条槽的内核对齐：`RING_S % 64 == 0`、`RING0 = RING_S` ⇒ 槽基址 64 lane 对齐；`5*RING_S = 3840/1920 <= pcap`（4096/2048）⇒ 工作槽与 4 环槽**不相交**，`ubEnd` 一个字没动。
5. 预取与父包同式：`pal = (pused+63)&~63` 与消费端 `al64` 用同一邻域公式（L5133–L5155 vs L5360–L5377）⇒ 长度恒等；仍保留 `pal <= slCap` 门与 4 面 `Duplicate` 投毒（L5386–L5390）。

**没有改的东西**：`RadiusSortCalib`、`RadiusSortPoolG`、`RadiusSort256`、扫描序、候选顺序、输出 `(-1,-1)` 语义、`workspace`（仍 0）、`PRINTF`/`getenv`（无）、`AIV_ONLY`/kernel type、host/tiling 三件。

---

## 3. 为什么不是已封方向（引用 negative list）

| 已闭方向 | 判题读数（出处） | 本包为何不是它 |
|---|---|---|
| `PIPE_ALL` → 细粒度 flags | `v836` 0.08 分（AGENTS §0.5 第 3 条） | 本包**一道屏障都没删/换**，只改预取槽地址与提前格数 |
| 纯向量写回、去标量回读 | `v838` +8.4 µs（§0.5 第 5 条 / §0.7(d)） | 没碰写回；`Adds` 搬移与父包同数量级 |
| 多查询打包进向量 lane | `v1730` 916.343 µs（§0.5 第 5 条） | 查询维批处理原样 |
| `GatherMask` 合并 | `v2088` +13.4 µs | 没碰 |
| `blockDim` 非 20 / 抬核 | `v2567-cap15` 37.53；`v1702-bd20all` 在 c6 RE | host 逐字节未动 |
| `AIV_ONLY` kernel type | `v983`/`v982` ≈0（§0.5 第 2 条） | `tiling_key_radius.h` 未动 |
| 描述符摊销 | `v2486-c4qtile` −0.32 % | 没碰 |
| 写端攒批/预填 | `v381/382/383/604/606/608`（§0.5 第 4 条） | 没碰 |
| 空间索引三实现 | `v511-f2cast` / `v576-qgrid-csr` / 块级 AABB（§0.2） | 没碰 |
| "机制真跑 0 次却七门全绿" | `v1290-qtile8`、`v1231-idrow`（§0.5 / §20） | 本包**插桩实测**：`tri=1058/1058`、`fire=938`、`hit=938`（§5） |

> 反过来说：**本包不是"再换个写法"，而是"多级预取"这一族在 c4 上的第一次真执行**。
> 之所以选它，是因为父包的预取深度只有 1 格，而 `PIPE_ALL` 结构（§6）让深度 1 已经够用 ——
> 本包的价值首先是把这件事**证死**（预登记判据见 §7），其次才是 µs。

---

## 4. `pfhit` 语义判定（必须先答的问题）

**判定：`pfhit` 是"上一格**已成功发射**了本格的预取"（覆盖率），**不是"到货/延迟被隐藏"的测量**。**

依据（逐字 + 行号，均为血统包 `v2571-yub/op_kernel/radius.cpp`）：

```cpp
// L5164
const bool    pfHit = (pfC == c);
// L5165
pfC = -1;      // 一次性消费；后面的格必须重新命中才会再为真
// L5192（门）
const bool dblOn = (!useHalo) && (!f16s) && (al64 <= halfP);
// L5385–L5389（发射成功后）
if (preal > 0 && pal <= halfP) { ... DataCopyPad(...); ... pfC = nc; }
```

`pfC` **只在 `DataCopyPad` 发出去之后**被写成 `nc`（L5389）；`pfHit` 只是"`pfC == c`"。
没有任何 `WaitFlag`/完成位参与判定；DMA 真正落地只由下一格开头的 `PipeBarrier<PIPE_ALL>()`（血统 L5301）保证。

探针 `build/copack/probe_dbl.py` 的计数点（L28–L37）：

```python
HIT_OLD = 'const bool dblOn = (!useHalo) && (!f16s) && (al64 <= halfP);'
# 在 dblOn 之后注入：
'if (pfHit) { __atomic_fetch_add(&g_db_phit, 1LL, __ATOMIC_RELAXED); }'
```

⇒ `pfhit=1017/1058 ≈ 96 %` 读作："96 % 的格，其上一格成功把它的池面 DMA 发出去了"。
剩余 4 % 是"上一格没发"（尾格 / 下一格无查询 / `pal` 超槽），**不是"预取没来得及"**。
所以：

- **不能**用 96 % 论证"延迟已经隐藏、无需加深"；
- 也**不能**用它论证"加深一定有用"——它对这个维度**零信息**。

真正决定深度是否有用的，是 §6 的屏障结构。**因为 §6 结论是"深度 1 已有一整格的飞行窗口"，所以本包的预期收益下调**（即使 `pfhit` 不是到货含义，结论也不变）。

---

## 5. 门禁读数（本地实测；判题拓扑 `bn=40`）

### 5.1 语义门

| 门 | 结果 |
|---|---|
| `python -X utf8 -B build\v2202_suite\run_suite.py v2589-tripipe` | **`用例 34/34 PASS` · `RESULT: PASS`**；编译 10.45 s + 运行 2.11 s；`csr-*` 组 `csr=40/40`、`calib/spOK/poolG` 全非零；排序链覆盖 `Sort32>0` 11 例、`MrgSort>0` 11 例 |
| `python -X utf8 -B build\_suite_vec.py v2589-tripipe` | **B 列编译失败，且血统包 `v2571-yub` 在同一处逐字失败** ⇒ 环境性缺口，不是本包回归（见 §5.4） |

### 5.2 `bn=40` 判题拓扑（`build/c4sel_count.py`，c4：n=24025 / m=7585 / k=64 / D=2 / f32）

| 量 | 本包 `v2589-tripipe` | 血统 `v2571-yub` | 判定 |
|---|---|---|---|
| golden | **PASS** | PASS | 一致 |
| `csrok / csrno` | **40 / 0** | 40 / 0 | **无核回退** |
| `spok = poolg` | **1047 = 1047** | 1047 = 1047 | 一致 |
| `gmsk` | **7585** | 7585 | 一致 |
| `cmp` | **1064** | 1064 | 一致 |
| `bar`（合计） | 60 308 | 60 387 | −79（= 79 次"少一次命中搬移"的 `PIPE_V`） |
| `fam:Adds` | 31 143 | 31 459 | −316 = −79×4（搬移 4 条 `Adds`） |
| 其余族（`Add/Mul/Muls/Sub/Maxs/Mins/Duplicate/gath/mrg/s32/castf`） | 全部相同 | 全部相同 | 一致 |

### 5.3 机制插桩（`build/tripipe/probe_ring.py`，只读包本体，计数器在 TU 内注入）

```
RING cell=1058 tri=1058 hit=938 direct=120 fire=938 fail=0 pfire=0 maxpal=320 maxal=320 nq=7585
```

| 量 | 读数 | 含义 |
|---|---|---|
| `cell` | **1058** | 本核集合中 `qn>0` 的格总数（40 核合计） |
| `tri` | **1058 / 1058 = 100 %** | `triOn` 每格都真、环槽分支**一次没退** |
| `fire` | **938** | 环预取发射成功次数 |
| `hit` | **938** | 环预取到货并被消费的次数（稳态 **100 %** 命中） |
| `direct` | **120 = 3 格 × 40 核** | 每核前 3 格必须直填（`ringAhead=3` 的暖机）；**没有第 4 个 miss** |
| `fail` | **0** | 没有"`pal` 超 `RING_S`"的发射失败 |
| `pfire` | **0** | 父包 `halfP` 发射路径在 c4 一次没走（纯环） |
| `maxal / maxpal` | **320 / 320** | 远小于 `RING_S=768` ⇒ 槽宽不是瓶颈 |
| `nq` | **7585 == m** | **Σnq == m**，无查询漏算 |

⇒ `triOn` 的分支覆盖、发射、消费、暖机**全部对得上账**（`cell - direct = 938 = fire = hit`）。

### 5.4 两条环境性红门（均非本包引入，附证据）

1. **`build\_suite_vec.py` B 列编译失败**：报 `MTE2_S is not a member of AscendC::HardEvent`、
   `MrgSortSrcList/MrgSort/Sort32 was not declared`。同一命令对**血统包** `v2571-yub` 逐字同样失败
   （`_tu_v2571-yub_B.cpp` 同三组符号）。根因：该套件复用 `build/research/2dtile/shim2dt.h`
   （20226 字符），其中 `MrgSortSrcList / MrgSort / Sort32 / MTE2_S` 出现次数均为 **0**，
   而 `v2571` 起的 kernel 用到这些符号 ⇒ 该 B 列对任何近期包都编不过。
   现行等价门是 `build/v2202_suite/run_suite.py`（34 用例，自带 `shim_sort.h`，见 §5.1），血统 NOTES 用的也是它。
   ⇒ 本包以 **34/34 PASS** 作为语义门；`_suite_vec` 需要修 shim 才能恢复，修复点在冻结区，本包不动。
2. **`handoff/gpt/tools/check_scope.py --check` 红**：不是写越界，是**基线过期**。
   脚本自带基线记在 `overnight/radius-overnight-1121` 分支的 `4295e9e224`；当前 `HEAD = cc2792ecab` 在 `main`，
   比基线**前进 1 个提交、改动 3 319 个文件**，另报 `受控文件被改 21 254` 条（全部是基线之后的历史改动）。
   谓词是"HEAD/分支不变 + 每文件 md5 不变"，因此在本仓当前状态下**任何包都不可能绿**。
   本包的独立边界证据：
   - `ops/radius/v2571-yub` 四件 md5 与 §1 表**逐字节相同**（`c362…/b138…/1036…/afad…`）；
   - 新增文件只在 `ops/radius/v2589-tripipe/**` 与 `build/**`（`build/tripipe/`、`build/tripipe_*.txt`、`build/v2202_suite/_out/_*v2589*`）；
   - 以 2026-12-06 00:00 为界的全仓 mtime 扫描：`build/`、`ops/`、`handoff/` 之外被改文件 **0 个**。
   ⇒ 需由仓库主人重拍基线（`--record`）后再跑 `--check`；本包不自行改写基线。

### 5.5 红线自检

`workspace_bytes` 仍 0（host 未动）；无 `PRINTF`/`getenv`；无 `unsigned ↔ float` 新强转（本包只加了 `int32_t` 标量）；
`RadiusSortCalib` 未动；源码 4 件 **396 065 B < 399 360 B**；`CRLF=0`、`U+FFFD=0`、控制字符 0。

---

## 6. 预期增益（**下调**）与结构依据

### 6.1 结论

- **c4 预期 Δ = 0 ± 1 µs（预期帧 ≈ 418–420 µs）**，`[UNVERIFIED]`。
- 方向甚至可能**略负**：环的暖机从父包每核 1 格变成 **3 格**（本包 `direct = 120/1058 = 11.3 %`；父包单槽在 `bn=1` 的
  `pfhit = 1017/1058 = 96.1 %`，其中暖机只有首格 1 格，其余 3.9 % 是发射失败/尾格，不是深度代价），
  每核多 2 次直填；同时每核少 79/40≈2 次命中搬移（`Adds`）。两笔都在 1 µs 量级、互相抵消。
- ⇒ 按 §7 的冻结判据，**预期落在"负（< 12 µs）"一端 ⇒ 多级预取族应关闭**。
  本包仍交付，是为了让这条判据有**可发的一发**去判死，而不是再靠推理。

### 6.2 依据（为什么深度 ≥2 吃不到收益）

1. **每格开头一道全屏障把 MTE2 完全排空**：血统 L5301 = `PipeBarrier<PIPE_ALL>();`（"全部 MTE2 落地 → V 可以读池"），
   本包同位置 L5314 逐字未动。预取 DMA 在**上一格**的 `qp==0` 发出（L5346），到本格 L5314 之间隔着
   上一格的整条距离链 + 掩码 + 压实 + 写回 ⇒ **飞行窗口本来就是一整格**。
2. **每格结尾还有一道**：`PipeBarrier<PIPE_ALL>()` 在 `qp` 循环体内的批尾（血统 L5652；本包同段），
   即"本格内发出的预取也不允许跨格堆积"。深度 1 与深度 3 的差别被这两道屏障抹平。
3. **DMA 体积/时间比**：c4 每格池面 ≤ `maxpal=320` lane × 4 面 ≈ 5 KB，而每格计算 ≈ 16 µs（418 µs / 26.4 格/核）
   ⇒ 带宽/延迟都不是瓶颈，增加提前量没有可隐藏的 stall。
4. **要吃到深度收益，必须去掉每格的全屏障**——那正是已闭的 `PIPE_ALL → flags`（`v836`，0.08 分），
   且会破坏池面覆写/消费的依赖保证。本包不做，也不建议下一包做。

### 6.3 反证条件（本包发出去后怎么判死/判活）

- 若 c4 实测 **≥ 40 µs** 收益（≥9.5 %）⇒ 上述结构判断错，`PIPE_ALL` 并非每格真排空（或存在未被计入的
  `WaitFlag` 串行化），**多级预取族继续**，下一步是把 `ringAhead` 从 3 抬到 `NP-1` 的可变档并测 c5。
- 若 c4 实测 **< 12 µs**（预期）⇒ 判据命中"负"，**关闭多级预取族**，把"深度"从待办里划掉；
  后续 µs 四格只走 query-tile / V→S 两条线。

---

## 7. 预登记判据（冻结，先写后测）

```
c4 省 ≥ 40 µs（相对父包 418.653 µs，即 ≥ 9.5 %）⇒ 判中：机制成立，多级预取族继续；
c4 省 < 12 µs                                        ⇒ 判负：关闭多级预取族，记入 NOTES。
```

- 基准帧：父包 c4 = **418.653 µs**（判题机读数，非本地）。
- 12 µs ≈ 2.9 %；40 µs = 9.55 %。落在这两条之间 ⇒ 记录为"灰色，不判死也不续投"。
- 判据**不看分数**、不看均分，只看同一发里 c4 的逐格 µs（避免跑步机）。

---

## 8. 复现命令

```bat
python -X utf8 -B build\v2202_suite\run_suite.py v2589-tripipe      :: 34/34 PASS
python -X utf8 -B build\c4sel_count.py v2589-tripipe                :: bn=40 c4/c6 计数
python -X utf8 -B build\tripipe\probe_ring.py                       :: 环槽机制计数（§5.3）
python -X utf8 -B build\_suite_vec.py v2589-tripipe                 :: B 列环境性失败（§5.4-1）
python -X utf8 -B handoff\gpt\tools\check_scope.py --check          :: 基线过期红（§5.4-2）
```

产物全部落在 `build/`（`build/tripipe/`、`build/tripipe_*.txt`、`build/v2202_suite/_out/`），包目录只有 4 件 + 本 NOTES。

---

## 9. 台账

- 本包：**未发**（无 sid；不借他人 sid）。
- 若发：唯一变量 = 环槽预取；判据 = §7；对照包 = `v2571-yub`（同夜同形状）。
