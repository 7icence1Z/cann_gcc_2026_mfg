# v2083-us4-slim —— 04 Radius µs 四格瘦身包（c1 / c2 / c7 / c8）

> 血统：**`v2072-t11-combo`**（唯一父包，4918 行 / 251 421 B / md5 `1337561687c5`）。
> 本包只改 **`op_kernel/radius.cpp`** 里的两处入口 + 一个函数；**host / tiling / tiling_key 一个字节没动**。
> 三件事：① `k % 8 != 0` 的落盘尾**并发**化；② 常数掩码 / 掩码尾巴 / 毒化点 **提前**（压 `PIPE_ALL` 为精确 flag）；
> ③ **`c2` 多批直扫准入**（`bx == 1` → `bx >= 1`）。
> 4 个上传文件合计 **278 641 B**（红线 399 360 B，余量 120 719 B），`\r\n` = 0，`workspace = 0`（host 未改）。
> 判题机 sid：**未发**（本包没有提交过，不许借别人的 sid）。

---

## 0. 文件与血统 md5（父包逐字节对照）

| 文件 | 父包 `v2072-t11-combo` | 本包 `v2083-us4-slim` | 状态 |
|---|---|---|---|
| `op_host/radius.cpp` | 19 091 B · `44e286f74326` | 19 091 B · `44e286f74326` | **逐字节相同** |
| `op_kernel/radius_tiling.h` | 1 562 B · `1036a1500402` | 1 562 B · `1036a1500402` | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | 3 430 B · `afada4ae46bf` | 3 430 B · `afada4ae46bf` | **逐字节相同**（见 §5 第 3 条：**故意不动**） |
| `op_kernel/radius.cpp` | 251 421 B · `1337561687c5` | 254 558 B · `638fabf848c0` | +3 137 B / +38 行（下 §1 逐条给行号） |
| `NOTES.md` | 11 577 B | 本文件 | 改 |

4 个上传文件（前三 + kernel）= **278 641 B**；整包 5 文件 = 290 218 B。`\r\n` 计数全 0。

---

## 1. 唯一变量（逐条 = 文件 + 行号，全部在 `op_kernel/radius.cpp`）

行号是**本包**（`v2083-us4-slim`）的 1-based 行号；括号里给父包对应行号。

### 动作 1 —— `k % 8 != 0` 落盘尾：两条 DMA 并发（L2650–2696；父 L2615–2660）

父包是 `取 o0 → DMA0 → **等 MTE3_V** → 取 o1 → DMA1`：两条 `DataCopyPad` 之间硬插一次
`MTE3_V` 死等，第二条 DMA 的启动延迟整段暴露。本包改成：

* L2661–2683：`GatherMask(o0i) → Cast → GatherMask(o1i) → Cast`（两次取数只隔一条 `PIPE_V` 的 WAR），
  然后**一次** `V_MTE3`，L2679–2680 两条 `DataCopyPad` **背靠背**（3 参 + `DataCopyExtParams dcp`，
  因为 prefire A1 会拦"花括号里带非常量 `blockLen`"的 5 参写法，先例在父包 L1208–1218）。
* L2684–2693：`gdma < gtot` 的标量尾（`gtot % 4` 个 token）改用 `V_S` flag 对（父包是 `PIPE_ALL`）。
* 语义不变：`o0l`/`o1l` 的内容、`gdma = (gtot>>2)<<2` 的截断点、标量尾读的 `o0i/o1i` 槽号全部照抄父包。

### 动作 2 —— 常数掩码 / 掩码尾巴 / 毒化点提前，`PIPE_ALL` 压成精确 flag（L2397–2413、L2572–2585、L2629）

| # | 内容 | 本包行号 | 父包行号 |
|---|---|---|---|
| 2-① | `Duplicate(pmsk, 0x55555555 / 0xAAAAAAAA, 128)`（`DD==2` 才提前：`DD==3` 的倍长 `Adds(ixs[…])` 也写 `oIX`） | L2399–2403 | 父包在解交错块里现算（L2442–2445 附近） |
| 2-② | `prow/lastb` + `Duplicate(mkpi,-1,32)` + 标量 `mkp` 尾巴循环 | L2404–2412 | 父包在落盘前现算 |
| 2-③ | 上面整块后**一道** `PipeBarrier<PIPE_ALL>()`（V/S 掩码写 → 后面 `GatherMask` 读） | L2413 | —— |
| 2-④ | `ignSame` 毒化：`V_S` flag 对替代 `PIPE_ALL`；`pp = qi`（全量窗 ⇒ lane 号 == 全局点号） | L2574–2584 | L2539/2543/2547 的 `PIPE_ALL` |
| 2-⑤ | 魔数链后那道 `PIPE_ALL` 删掉（上一行已是 `PIPE_V`，V 序足够） | L2629 | L2592 |
| 2-⑥ | `kk8 == kk` 支的落盘前 `PIPE_ALL` → `V_MTE3` flag 对 | L2634–2635 | L2597 |

**浮点魔数链（`Adds/Mul/Adds/Cast` 四步）一字未动** —— 它决定 `o0` 行"命中→qi / 空槽→-1"的逐位结果，
动它必 WA（`FACTS.md` §17 的舍入教训）。

### 动作 3 —— `c2` 多批直推进准入（L2285–2303、L4870–4879；父 L2277、L4837）

* `RadiusSmallDirect` 的守卫（L2290–2295）：
  父包 `!((!a.seg) || (a.bx == 1))`；本包 `!((!a.seg) || (a.bx == 1) || (entryFull && a.seg && (a.bx > 1)))`。
  多批只在 **`entryFull`**（入口那一次调用）放行；`RadiusRunRange` L3187 的接缝调用仍是
  `entryFull = false` ⇒ `a0/b0/a1/b1` 的批内接缝语义**一字未动**。
* 入口闸（L4874–4879）：`(tvBx == 1u)` → `(tvBx >= 1u)`，其余 8 个条件（`tvSpin/tvN/tvK/tvD/tvR/tvR2`
  + `out` 64 B 对齐 + `x` 32 B 对齐）照抄。
* 插桩（L2270–2277、L2296–2303）：`-DV2083_MPROBE` 下才有 `g_v2083_multi / g_v2083_q / g_v2083_nlo / g_v2083_nhi`，
  **不进任何提交变体的正常编译**（未定义该宏时整块被 `#ifdef` 吃掉 ⇒ 对体积零影响）。

### 为什么不是已封方向

* 动作 1/2 都**不换算法族、不改 UB 布局、不改中间张量形状**，只改**同一个函数内部的指令顺序/依赖类型**
  （`PIPE_ALL` → 精确 flag、串行 DMA → 并发 DMA）。已封的"屏障族"结论是
  「**换**原语没收益、**减**数量≈1.04 cycle/道」（AGENTS §0.5 第 3 条）；本包做的正是"减数量 + 去死等"，
  而且落在**每核每查询都走**的落盘尾上，不是 §0.5 里量过的 c4/c5 大 shape。
* 动作 3 不是 `v2030` 的 `uniWin`（那个是 `by == 1 ∧ px[0] == 0` 的**窗口**放宽，v2031 已判负并撤销）。
  这里放宽的是**批数**（`bx`），候选序列仍是**全量窗 `[0, n)` 升序**，与 `bx == 1` 时逐字相同。
* 也**没有**碰 `tiling_key_radius.h`（AGENTS §0.5 第 2 条：`ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)` 真机
  零收益，且本地门禁对该文件零校验能力）。

---

## 2. 关键判据：为什么"多批"必须是**全量窗**

判题 golden 是**朴素全量扫 `[0, N)`、不读 `ptr_x`/`ptr_y`**：

* `build/golden_hypo_156.md` §3.1 **L115**（逐字）：全量窗 `[0,N)` **Pass**；后缀窗 `[px[b],N)` **Pass**；
  **闭合窗 `[px[b], px[b+1])` 199 错（两次逐位相同）**；
* 同文 **L201**（H04 a）：闭合窗"被用例 1 否掉"；**L151/T1 H01** 同向；
* `AGENTS.md` §0.8 第 2 条：`ptr_x` 收窄点窗 = 语义错。

⇒ 本包的多批臂**扫全部 `n` 点、升序、全局 `j`**，只是把查询范围切成 `[qs0, qs1)`；
`ignore_same` 的毒化因此写成 `pp = qi`（全量窗下 lane 号 == 全局点号；批内窗才需要 `qi - rb`）。

**这是本包与工单文字的偏离，必须显式报账**：工单第 ③ 条描述的是"按 `ptr_x[b]` 的批内窗多批直扫"，
而判题证据（上面三条）把批内窗否掉了 ⇒ 本包实现为"**多批 + 全量窗**"。
若后续真机读数证明批内窗才对，那说明 `golden_hypo_156.md` 的三条读数全错，届时单独开包，不动本包。

---

## 3. 准入面与**已知的容量上限**（必须写进预登记）

| 闸 | 条件 | 效果 |
|---|---|---|
| `fastOK` | `bx >= 1 ∧ spin == 0 ∧ 64 ≤ n ≤ 2048 ∧ 1 ≤ k ≤ 64 ∧ D ∈ {2,3} ∧ r > 0 ∧ r2 有限 ∧ out 64 B 对齐 ∧ x 32 B 对齐` | 与父包同，只有 `bx` 放宽 |
| `kAli` | `(k & 7) != 0` | 走 `k % 8 != 0` 支（槽数 `kk8`） |
| `okEnt` | `kAli ∨ (nq ≤ 16 ∧ nq·k ≤ 1024)` | **`kAli` 还要求 `maxNq·kpad0 ≤ 1024`** |
| ⇒ 每核容量 | `maxNq = ceil(m/bn) + qa`，`kpad0 = (k+7) & ~7` | **`ceil(m/20) + 8 ≤ 1024/kpad0`** |

数值后果（`[UNVERIFIED-容量账]`，只由上面这个不等式推出，未经真机）：

* `k = 25`（`kpad0 = 32`）⇒ `maxNq ≤ 32` ⇒ `bn = 20` 时 **`m ≲ 440`** 才进臂；`bn = 40` 时 `m ≲ 760`。
* `k = 32`（`kpad0 = 32`）⇒ 同上。
* `k = 56`（`kpad0 = 56`）⇒ `maxNq ≤ 18` ⇒ `m ≲ 200`。
* 超出 ⇒ **入口 decline ⇒ 逐位回落到父包生产臂**（中性，不退化；本地 `ng-nqBig-*` 两例 m = 1200 实测
  `hit = 0`、`fb = 40/40`、输出 ≡ 父包）。
* 判题 `c2` 的 `m` 至今未知（`AGENTS.md` §0.3 第 ④：`m(c2/c8) > 20`，全仓唯一没测出来的形状参数）。
  ⇒ **若 `m(c2) ≳ 440`，本包在 c2 上就是中性包**：不退化、也不提速。这是**预登记的反证条件**。

---

## 4. 本地门禁读数（`build/v2083_gate/`，全 CPU stub，**只证语义**）

### 4.1 三条命令与结果

| 门 | 命令 | 结果 |
|---|---|---|
| 语义 / 机制（新增） | `python -X utf8 -B build/v2083_gate/gate_v2083_us4.py` | **RESULT: PASS**（26 用例 × `bn ∈ {20, 40}`，0 不合格；hit 932 核次、multi 840 核次；逐行 `hit+fb+skip == bn` 且进臂核 `Σnq == m` 已核平） |
| 父包回归（新增） | `python -X utf8 -B build/v2083_gate/_ab_parent.py` | **RESULT: PASS**（50 个 (用例, bn)：父包与本包的 **A 列逐 token 全等**；B 列另有 4 处差异，全部落在多批用例 = 本包唯一变量的预期效果） |
| 预检 | `python -X utf8 -B build/_prefire_check.py ops/radius/v2083-us4-slim --parent ops/radius/v2072-t11-combo` | **0 err**（exit 0） |

`_suite_vec.py v2083-us4-slim` **在本血统上跑不起来**（不是本包的错）：它的 TU 用
`build/research/2dtile/shim2dt.h`，而该 shim **没有排序模型**，父包 `v2072` 内核里的
`RadiusSort256`/`MrgSort`/`Cast(float←int32)` 编译不过（同一个错误在 `v2072` 上复现）。
本血统的语义门禁因此是 `build/v2081_gate/_run_matrix.py` 那一族（shim + `SORT_STUB`），
本包的新门禁 `gate_v2083_us4.py` 用的就是同一套 shim + 逐字抽出的 `_sortstub.h`
（`build/v2083_gate/_mk_sortstub.py` 从 `v2081_gate/_run_matrix.py` 的 `SORT_STUB` 取，一个字符没改）。

### 4.2 门禁口径（三列 A / B / G）

* **A** = `RadiusRunRange<DD,FP16>`（父包默认实例 = 生产臂）；
* **B** = 复刻 `Process()` 入口那 20 行（`kAli/qa/maxNq/okEnt` 照抄）后直接调
  `RadiusSmallDirect<DD,FP16>(fa,q0,q1,0,ze,0,ze,true)` ⇒ **本包唯一的入口行为**；
* **G** = `tools/radius_ref.py` 的 `window='full'`（朴素全扫 `[0,N)`、升序、全局 `j`）= 判题 golden 口径。

判据：**B ≡ G 逐 token 全等**（这是本包要证明的事）+ 正向 `hit > 0 ∧ fb == 0`（闸真开了、没有回落）
+ 负向 `hit == 0`（fail-closed）+ 多批 `multi > 0`（新分支**真的跑过**，AGENTS §9 ⑳）。
`A ≡ G` 只在 `by == 1` 上要求：`by > 1` 时生产臂按 `[px[b], n)` + `[0, px[b])` **旋转序**扫，
行内命中顺序与升序全扫不同 ⇒ `A ≠ G` 是**父包既有性质**（由 `_ab_parent.py` 另证 A 列逐 token 不变）。

### 4.3 全表读数（`build/v2083_gate/_log_gate.txt`，逐字）

`q/m` = 该用例进多批臂的查询总数 / 总查询数；`hit` = 兑现快路的核数；`fb` = decline 的核数；`skip` = `nq == 0` 的核。

```
case                   kind    B==G     A==G    hit    fb    multi q/m       bn    note
---- bn = 20（判题 µs 拓扑） ----
sp-bx2-d2-k32          sparse  OK       OK      20     0     20       64/64    20    闸已开 ≡ G ≡ A
sp-bx2-d2-k25          sparse  OK       OK      8      0     8        64/64    20    闸已开 ≡ G ≡ A
sp-bx2-d2-k31          sparse  OK       OK      12     0     12       96/96    20    闸已开 ≡ G ≡ A
sp-bx4-d2-k16          sparse  OK       OK      20     0     20       96/96    20    闸已开 ≡ G ≡ A
sp-bx2-d2-k56          sparse  OK       OK      20     0     20       64/64    20    闸已开 ≡ G ≡ A
sp-bx2-d3-k40          sparse  OK       OK      20     0     20       64/64    20    闸已开 ≡ G ≡ A
sp-bx3-d3-k24          sparse  OK       OK      20     0     20       64/64    20    闸已开 ≡ G ≡ A
sp-bx4-d2-f16-k24      sparse  OK       OK      20     0     20       64/64    20    闸已开 ≡ G ≡ A
sp-bx2-by2-k25         sparse  OK       DIFF 5（by>1，不判） 8   0   8     64/64    20    闸已开 ≡ G ≡ A
sp-bx3-by3-d3-k24      sparse  OK       OK（by>1，不判） 20   0    20       96/96    20    闸已开 ≡ G ≡ A
sp-empty-xbat          sparse  OK       OK（by>1，不判） 20   0    20       64/64    20    闸已开 ≡ G ≡ A
sp-rb5-odd             sparse  OK       OK      8      0     8        64/64    20    闸已开 ≡ G ≡ A
sp-py-empty            sparse  OK       DIFF 11（by>1，不判） 8  0   8     64/64    20    闸已开 ≡ G ≡ A
sp-bx2-k32-ign         sparse  OK       OK      20     0     20       64/64    20    闸已开 ≡ G ≡ A
sp-bx2-k25-ign         sparse  OK       OK      8      0     8        64/64    20    闸已开 ≡ G ≡ A
dn-bx2-d2-k32          dense   OK       OK      20     0     20       64/64    20    直扫 ≡ 判题 golden
dn-bx2-d2-k25          dense   OK       OK      8      0     8        64/64    20    直扫 ≡ 判题 golden
dn-bx4-d3-k40          dense   OK       OK      20     0     20       96/96    20    直扫 ≡ 判题 golden
dn-bx2-k32-ign         dense   OK       OK      20     0     20       64/64    20    直扫 ≡ 判题 golden
rg-bx1-by1-d3-k32      reg     OK       OK      20     0     0         0/75    20    单批老路未动
rg-bx1-by1-d3-k25      reg     OK       OK      8      0     0         0/64    20    单批老路未动
rg-bx1-by2-f16-k25     reg     OK       OK（by>1，不判） 8   0    0         0/64    20    单批老路未动
ng-n4096               neg     OK       OK      0      20    0         0/64    20    闸外 ✓
ng-nqBig-k32           neg     OK       OK      0      20    0         0/1200  20    闸外 ✓
ng-nqBig-k25           neg     OK       OK      0      20    0         0/1200  20    闸外 ✓
---- bn = 40（判题 ms 拓扑） ----
sp-bx2-d2-k32          sparse  OK       OK      40     0     40       64/64    40    闸已开 ≡ G ≡ A
sp-bx2-d2-k25          sparse  OK       OK      8      0     8        64/64    40    闸已开 ≡ G ≡ A
sp-bx2-d2-k31          sparse  OK       OK      12     0     12       96/96    40    闸已开 ≡ G ≡ A
sp-bx4-d2-k16          sparse  OK       OK      40     0     40       96/96    40    闸已开 ≡ G ≡ A
sp-bx2-d2-k56          sparse  OK       OK      40     0     40       64/64    40    闸已开 ≡ G ≡ A
sp-bx2-d3-k40          sparse  OK       OK      40     0     40       64/64    40    闸已开 ≡ G ≡ A
sp-bx3-d3-k24          sparse  OK       OK      40     0     40       64/64    40    闸已开 ≡ G ≡ A
sp-bx4-d2-f16-k24      sparse  OK       OK      40     0     40       64/64    40    闸已开 ≡ G ≡ A
sp-bx2-by2-k25         sparse  OK       DIFF 5（by>1，不判） 8   0   8     64/64    40    闸已开 ≡ G ≡ A
sp-bx3-by3-d3-k24      sparse  OK       OK（by>1，不判） 40   0    40       96/96    40    闸已开 ≡ G ≡ A
sp-empty-xbat          sparse  OK       OK（by>1，不判） 40   0    40       64/64    40    闸已开 ≡ G ≡ A
sp-rb5-odd             sparse  OK       OK      8      0     8        64/64    40    闸已开 ≡ G ≡ A
sp-py-empty            sparse  OK       DIFF 11（by>1，不判） 8  0   8     64/64    40    闸已开 ≡ G ≡ A
sp-bx2-k32-ign         sparse  OK       OK      40     0     40       64/64    40    闸已开 ≡ G ≡ A
sp-bx2-k25-ign         sparse  OK       OK      8      0     8        64/64    40    闸已开 ≡ G ≡ A
dn-bx2-d2-k32          dense   OK       OK      40     0     40       64/64    40    直扫 ≡ 判题 golden
dn-bx2-d2-k25          dense   OK       OK      8      0     8        64/64    40    直扫 ≡ 判题 golden
dn-bx4-d3-k40          dense   OK       OK      40     0     40       96/96    40    直扫 ≡ 判题 golden
dn-bx2-k32-ign         dense   OK       OK      40     0     40       64/64    40    直扫 ≡ 判题 golden
rg-bx1-by1-d3-k32      reg     OK       OK      40     0     0         0/75    40    单批老路未动
rg-bx1-by1-d3-k25      reg     OK       OK      8      0     0         0/64    40    单批老路未动
rg-bx1-by2-f16-k25     reg     OK       OK（by>1，不判） 8   0    0         0/64    40    单批老路未动
ng-n4096               neg     OK       OK      0      40    0         0/64    40    闸外 ✓
ng-nqBig-k32           neg     OK       OK      0      40    0         0/1200  40    闸外 ✓
ng-nqBig-k25           neg     OK       OK      0      40    0         0/1200  40    闸外 ✓

汇总：hit 合计 932 核次；multi 插桩合计 840 核次；不合格 0 条
RESULT: PASS   （B≡G 逐 token 全等；正向 hit>0 且 fb==0；负向 fail-closed；多批插桩 > 0）
```

用例覆盖（26 条，逐条都跑 `bn ∈ {20, 40}`）：

* **`c2` 形状**：`sp-bx2-d2-k32 / k25 / k31`（`k % 8 != 0` 与非对齐各一）、`sp-bx4-d2-k16`、
  `sp-bx2-d2-k56`（`kpad0 = 56` 的容量边界）、`sp-bx2-k32-ign` / `sp-bx2-k25-ign`（`ignore_same`）；
* **`c2` 边界**：`sp-empty-xbat`（`px = [0, 0, 1024]` 空 x 批）、`sp-rb5-odd`（`px = [0, 5, 1024]`，
  末端非 32 B 对齐的批界）、`sp-py-empty`（`py = [0, 0, 64]` 空 y 批，**跨 batch 边界**）、
  `sp-bx2-by2-k25` / `sp-bx3-by3-d3-k24`（两边都多批，`D = 2/3`）；
* **密度**：`dn-*` 四例 `r` 放大到"命中 ≫ k"（`dn-bx2-k32-ign` 是 `r = 400`）⇒ first-K 截断 + 行内顺序敏感；
* **`c1`/`c7`/`c8` 回归**：`rg-bx1-by1-d3-k32`（c1 形状 `n=448, m=75, k=32, D=3`）、
  `rg-bx1-by1-d3-k25`、`rg-bx1-by2-f16-k25`（`c8` 形状：fp16、`k % 8 != 0`、`by > 1`）；
* **负向**：`ng-n4096`（`n > 2048`）、`ng-nqBig-k32` / `ng-nqBig-k25`（`m = 1200` ⇒ 容量越界）。

**机制执行计数（AGENTS §9 ⑳ 的硬要求）**：`c2` 多批分支在本机 **840 核次**真跑（`multi` 合计），
`hit` 合计 932 核次，`fb = 0`（没有任何一次"进了闸又回落"）；每一行 `hit + fb + skip == bn` 且
进多批臂的核 `Σnq == m` 全部成立。

---

## 5. 本地门禁**覆盖不到**的东西（不许当已验证）

1. **入口 `Process()` 的那 4 行改动（L4874–4879）在本地一次都跑不到**：本地 TU 到 `[CORE-END]` 为止，
   且 shim 没有 `GetBlockNum()`。`gate_v2083_us4.py` 的 B 列是**在驱动里复刻**那 20 行（`kAli/qa/kpad0/okEnt`
   逐字抄），所以它证明的是"**闸开之后**的输出正确"，**不证明** `Process()` 里那行 `tvBx >= 1u` 真的编得过。
   ⇒ 真机 A/B 必须先 `build\_read_compile_msg.py <sid>` 看编译日志。
2. **全部性能数字都是 `[UNVERIFIED]`**（§6）。
3. **`tiling_key_radius.h` 故意不动**：`ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)` 在真机上零收益
   （`v983-kt`：c1 −0.01 / c7 +0.07 / c8 +0.09 µs，全在噪声内，AGENTS §0.5 第 2 条），
   且本地门禁对该文件**零校验能力**（`ASCENDC_TPL_ARGS_SEL(...)` 是变参宏，塞垃圾也 29/29 全绿）。
   工单原第 ① 条已被用户/领队撤下，本包按"保持 `afada4ae46bf` 逐字节"执行。
4. **`_suite_vec.py` 对本血统不可用**（缺排序桩，见 §4.1），所以"29 用例全绿"这条**在本包上不存在**；
   替代门禁是 `gate_v2083_us4.py`（26 例 × 2 拓扑）+ `_ab_parent.py`（50 组父包 A 列全等）。
5. **`c2` 的 `m` 未知** ⇒ §3 的容量上限决定了"这个包在 c2 上到底加不加速"。
6. **落盘的两支都有覆盖**，但覆盖面不对称：`kk8 == kk`（`k` 是 8 的倍数：`k = 16/24/32/40/56`，
   用例 `sp-bx2-d2-k32`/`sp-bx4-d2-k16`/`sp-bx3-d3-k24`/`sp-bx2-d3-k40`/`sp-bx2-d2-k56`）走动作 2-⑥ 那支；
   `k % 8 != 0`（`k = 25/31/24`，用例 `sp-bx2-d2-k25`/`sp-bx2-d2-k31`/`sp-bx2-k25-ign`/`dn-bx2-d2-k25`）
   走**动作 1**（并发落盘）。⚠️ 但 `k = 24` 同时是 8 的倍数 ⇒ `sp-bx3-d3-k24` 其实走 `kk8 == kk`；
   真正进 `k % 8 != 0` 支的只有 `k = 25 / 31` 那几条 ⇒ **动作 1 的语义覆盖只有 6 条用例**（每种 `bn`），
   判题 `c2` 若是 `k = 25` 一类，覆盖一致；若是别的零头 `k`，本地未逐值覆盖（属等价变换，风险低但记在这里）。

---

## 6. 预期增益（**全部 `[UNVERIFIED]`**，无真机读数）

> 本包**没有发过判题**，所以下面每一个数都是模型账，不是实测。判题重复性口径：c1 ±0.05 / c2 ±0.18 /
> c7 ±0.15 / c8 ±0.05 µs（AGENTS §0.6）⇒ c2 要 ≥ 0.4 µs 才可信。

| 动作 | 作用面 | 预期 | 依据 / 反证条件 |
|---|---|---|---|
| 1 落盘尾并发 | `k % 8 != 0` 且 `nq·k % 4 != 0`（`c2`/`c8` 的主支） | **−0.1 ~ −0.4 µs / 次** `[UNVERIFIED]` | 去掉的是每段一次 `MTE3_V` 死等（≈1 条 DMA 的暴露延迟）；反证：真机 c2/c8 逐格重复性 ±0.18/±0.05 ⇒ 若 < 0.4 µs 读不出来，就别声称兑现 |
| 2 掩码提前 + `PIPE_ALL`→flag | 所有走 `RadiusSmallDirect` 的格 | **−0.1 ~ −0.3 µs** `[UNVERIFIED]` | 减 4 道 `PIPE_ALL`（1.04 cycle/道，量级太小）+ 把 `Duplicate(mkpi)`/标量尾巴挪出关键路径（真正的份额在这里）；反证：`v836` 加 2 904 道才 +0.36% ⇒ 单看屏障数机制不可能兑现 >0.1 µs，收益只能来自重叠 |
| 3 c2 多批直扫 | **只有 c2** | **unknown，可能为 0** | 进臂要 `ceil(m/20)+8 ≤ 1024/kpad0`（k=25/32 时 `m ≲ 440`）。若判题 `m(c2) > 440` ⇒ 中性包（不退化）。**不承诺任何 µs** |
| c1 / c7 / c8 | 单批老路 | **应当 ≈ 0**（三条都不该变） | `rg-*` 三例 B ≡ A ≡ G 逐 token 相同；动作 1/2 若兑现则是**白赚**，未兑现也不该退化（少了 4 道屏障 + 少了 1 次死等） |

预登记判据（发炮前写死）：**c1 ≤ 5.130·1.00 / c7 / c8 不退化 > 0.15 µs**，c2 **只要不退化**
（`> 0.5 µs` 的提速才算兑现）。若 c2 退化 ⇒ 直接回滚动作 3（只留 1/2）。

---

## 7. UB 布局：**一个字节都没动**

`RadiusSmallDirect` 的 UB 预算（L2354–2355，与父包逐字相同）：

```cpp
constexpr uint32_t uEnd  = oYDC + 1536u;               // 166016 B = 162.1 KB
static_assert(uEnd <= 188u * 1024u, "RadiusSmallDirect UB overflow");
```

三处改动全部是"**同一个缓冲、同一个偏移上的指令重排**"：`pmsk` 早写、`mkpi` 早写、`o0l/o1l` 同批写，
没有新增任何 `LocalTensor`、没有改任何 `o*` 偏移、没有改 `Tb/tl/as/al` 的算法。
其余两处 `static_assert`（L2789 `183808`、L2797 `185856`、L3325 `RadiusCsrUB<3>`）也一字未动。

头文件 `tiling_key_radius.h`（`afada4ae46bf`）与 host（`44e286f74326`）逐字节相同 ⇒
`workspace = 0`、`blockDim = min(AIV, m)` 再被 `wide_axis` 钳到 20、`ASCENDC_TPL_*` 全同。

---

## 8. 红线自检

| 项 | 结果 |
|---|---|
| 4 个上传文件总字节 | **278 641 B** < 399 360 B（余量 120 719 B） |
| `\r\n` 计数 | **0**（5 个文件全 0，写入一律 `newline='\n'`） |
| `workspace` | **0**（host 未改，一字未动） |
| 禁用 `(float)(<unsigned>)` | 无（本包没有新增任何浮点强转） |
| `Muls<int32>` / `RoundMode::CAST_FLOOR` / `Select(` / `Duplicate<int64_t>` | 无新增 |
| UB 基址 32 B 对齐 | 沿用父包偏移，未新增 tensor |
| `CompareScalar` 长度 64/128 倍数 | 未改（`al`/`tl`/`tot8i` 的算法照抄） |
| 相邻同张量 V 操作间 `PipeBarrier<PIPE_V>` | 每个新插入的 V 序列之间都有（L2670/2672/2675 三处显式注释 WAR） |
| 跨 pipe 显式同步 | `V_S`（L2574/2583/2685）、`V_MTE3`（L2634/2677）、`MTE3_V`（L2646/2681）、`PIPE_ALL`（L2413/2695） |
| 既有包 | `v2072-t11-combo` 四文件 md5 与 §0 一致 ⇒ **未改**；`data/ tools/ docs/ refs/` 未写；`build/` 既有脚本未改（只新增 `build/v2083_gate/`） |
| `handoff/gpt/tools/check_scope.py --check` | ⚠️ **在本仓当前状态不可用**：它把基线钉在 `overnight/radius-overnight-1121`（HEAD `6355060eb4`），而仓已到 `main`、`build/` 下 7.4 万个既有未跟踪文件 ⇒ 全表 `[FAIL]`，与本次会话无关。替代证据：§0 的 md5 逐字节对照 + `_ab_parent.py` 的父包 A 列全等 |

---

## 9. 两个本地坑（记下来，省下一次排查）

1. **`radius_ref` 的 `beyond` 必须是 `'full'`**：`by > 1 ∧ bx == 1` 时（例如 `c8` 形状 `bx=1, by=2`），
   `beyond='empty'` 会把"没有 x 伙伴的 y 批"**整行判成空槽** ⇒ golden 自制错误，误报 23 行 54 token。
   题面/判题口径是"照样全量扫"（`radius_ref` L151–L153 的 `wrap-attr-global-scan-beyondfull` 格）。
2. **`shim2dt.h` 没有排序模型**：任何带 `RadiusSort256`/`MrgSort` 的血统在本地都编不过，
   必须补 `build/v2081_gate/_run_matrix.py` 的 `SORT_STUB`（本包 `build/v2083_gate/_sortstub.h` 逐字抽出）。

---

## 10. 复现

```bash
python -X utf8 -B build/v2083_gate/_mk_sortstub.py         # 抽排序桩（一次性）
python -X utf8 -B build/v2083_gate/_mk_drv.py              # 生成 drv2083.cpp（一次性）
python -X utf8 -B build/v2083_gate/gate_v2083_us4.py       # 语义/机制门禁（26 例 × bn20/bn40）
python -X utf8 -B build/v2083_gate/_ab_parent.py           # 父包回归（A 列逐 token 全等）
python -X utf8 -B build/_prefire_check.py ops/radius/v2083-us4-slim --parent ops/radius/v2072-t11-combo
```

日志：`build/v2083_gate/_log_gate.txt` / `_log_ab_parent.txt` / `_log_prefire.txt`。
