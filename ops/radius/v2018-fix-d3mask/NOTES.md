# v2016-c6-fasttail —— c6 回退阶梯：继承 512 档 + 一次全域 `GatherMask` 收口

## 血统

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2015-d3-gmask/`（五门全绿：prefire 0 err / vec 29/29 / cells 8/8 / seg 13/13 / v1032_pc 40 8/8） |
| 父包 `op_kernel/radius.cpp` md5 | 见文末「自检」段（建包时由脚本打印源 md5） |
| 唯一变量 | `RadiusUbDirect<2,false>` 的**回退阶梯**（512-tier 批未凑够 K 的查询）两处：<br>① 继承批已算好的 512 档掩码，不再 `nmask=0` 重算 tile0；<br>② 阶梯扫完剩余 tile 后**一次** `GatherMask(tmpBig, ixi, mk, alN)` 收口，删除 512/2048 两档各自的 `GatherMask` 与 2048 分块慢尾骨架。 |
| 改动位置 | `op_kernel/radius.cpp`：`RadiusUbDirect` 内 <br>• L3738 后新增 `mks`（复用 `uIXC`）/ `tmpBig`（复用 `uRAW`）两个**视图声明**；<br>• `Tb=8` 预扫 `CompareScalar` 后 +1 条 `Adds`（128 word 掩码存档）；<br>• `Tb=4` 尾批同理（64 word）；<br>• 回退阶梯整段替换（原 `nmask=0` 重算 + 两档 gather + 慢尾分块）。 |
| 参照设计 | `build/research/c6c3_breakthrough/PLAN.md` §3（c6 单包改法；目标 256 → 115…190 µs） |

## 唯一变量逐条

1. **继承 512 档**：批预扫（`Tb=8`/`Tb=4`）的 `c0/c1`、`a.r2`、`CMPMODE::LE`、512 位序与阶梯
   "从 `nmask=0` 重算 tile0"**逐字相同** ⇒ 掩码逐位同。批内第 `t` 条的 64 B 掩码在
   `CompareScalar` 后立刻 `Adds(mks[qb*16], mk.ReinterpretCast<int32_t>(), 0, n)` 存进 `uIXC`
   （载入期后完全空闲），阶梯里 `Adds(mk[0..16), mks[qq*16], 0, 16)` 拷回 `mk[0,64)` 后 `nmask=1`。
2. **一趟扫完 + 一次全域收口**：`while (nmask < nu)` 用父包原样的 6-op 算术链补 tile1..，然后
   `GatherMask(tmpBig, ixi, mkw, true, alN, {1,1,0,0}, selv)`；判据 `rsvdCnt >= kk`（**不读
   `tmpBig[kk-1]`** —— 压实模式只写前 `rsvdCnt` 槽），命中就 `Adds(rowJ[rof], tmpBig, 0, kpad)` +
   `Duplicate(rowI[rof], qi, kpad)`（与父包快路逐槽同值）；否则整行 `Duplicate(-1)` 后按 `rsvdCnt`
   截断到 `kk` 逐命中写回，`[rsvdCnt, kk)` 严格保持 `-1`（`o0`/`o1` 同）。
3. 末组残留 `gn % 4` 条（<4）未被任何批覆盖 ⇒ `nmask=0` 仍走原重算路（fail-safe）。

## 0 新增 UB / 32 B 对齐 / 逐位等价 核对

| 项 | 结论 |
|---|---|
| UB 预算 | `uEnd = 179712` 一个字节不变（`static_assert(uEnd <= 188*1024)` 原样通过）；`mks` 是 `uIXC`（132224，÷32=4132）的 1024 B 视图、`tmpBig` 是 `uRAW`（99456，÷32=3108）的 **8192 int32 = 32768 B** 视图，恰好到 `uIXC` 起点为止（不越界、不新增槽）。 |
| `uRAW` 死区核实 | 函数内 `raw` 只在载入期 `DataCopy`/`Gather`；`cqi` 是未引用声明；`d2b`/`ttb` 只在本组批量预扫被**整块覆写**（`Adds`×8 / `Mul` 4096）⇒ 阶梯期写 `tmpBig` 无消费者。 |
| `uIXC` 死区核实 | `ixc`/`ixcU` 只在载入期第 2 步（建偏移表 + `Gather` 解交错）⇒ 之后零引用。 |
| 对齐 | `GatherMask` dst `uRAW=99456`、src `uIXI=1024`、mask 基址 `uMK=0` 全 32 B；`mks` 基址 132224 32 B；每次 64 B/128 word/16 word 拷贝的界都是 32 B 的整数倍。 |
| `rsvdCnt` 截断 | `nh = min(rsvdCnt, kk32)`；命中路 `rsvdCnt >= kk` 固定写满 `kpad`（`[kk,kpad)` gap 由组尾 `mkp` 压缩丢弃，与父包快路同）。 |
| `ignSame` | 入口 L3538 `if (a.ignSame) return false;` ⇒ 本臂只在 `ignSame == false` 下运行，`j == i` 剔除**不参与**；本包未改该门。 |
| `(float)(<unsigned>)` | 本包新增代码无任何浮点↔无符号强转（只有 `Adds<int32_t>` 与 `(int32_t)` 中转）。 |
| 屏障 | 相邻同 tensor 向量读写：拷贝 `Adds` 后 `PIPE_V`、每轮 `Adds/Mul/Adds/Mul/Add/CompareScalar` 之间 `PIPE_V`（父包原样）；`GatherMask` 后 `PIPE_ALL`；稀疏路 `Duplicate`→`PipeBarrier<PIPE_ALL>`→`SetValue`；`Cast`→`DataCopyPad` 的 `V_MTE3`/`MTE3_V` 对**原样未动**。 |
| workspace / 文件 | `workspace = 0` 未动；4 文件；LF-only（`\r` 计数 0）；`op_kernel/radius.cpp` < 390 KB。 |

## 验证

| 门 | 结果 |
|---|---|
| `_prefire_check.py ops/radius/v2016-c6-fasttail` | 见 §结果（0 err） |
| `_suite_vec.py v2016-c6-fasttail` | 见 §结果 |
| `_suite_cells.py v2016-c6-fasttail` | 见 §结果 |
| `_suite_seg.py v2016-c6-fasttail` | 见 §结果 |
| `v1032_pc.py v2016-c6-fasttail 40` | 见 §结果（`bn=40` 判题拓扑，含每核 `ok` 计数） |

## 预登记判据（未发炮，`[UNVERIFIED]`）

- 预期 c6 `256.105 → 115…190 µs`（`PLAN.md` §3.3）。
- 杀①：c6 `>= 230 µs` ⇒ 慢尾不是成本主体，回退。
- 杀②：c6 变慢 ⇒ 8192-lane `GatherMask` 太贵 ⇒ 退 `S = 4096` 档（用 `uT0` 的 `tmp8` 当目的地，零新增 UB）。
- 杀③：`8/8 Pass` 必须保持。
- 必须插桩：`g_ud_full`（走全域收口）/ `g_ud_sparse`（落稀疏路）计数；判据 `g_ud_sparse ≈ 0`。

## §结果（全部本机跑绿，2026-11-29）

| 门 | 命令 | 结果 |
|---|---|---|
| 预检 | `python -B build/_prefire_check.py ops/radius/v2016-c6-fasttail` | **PASS（0 err / 0 warn）** |
| 向量臂 | `python -B build/_suite_vec.py v2016-c6-fasttail` | **PASS 29/29**（0 个用例不一致） |
| cells 臂 | `python -B build/_suite_cells.py v2016-c6-fasttail` | **PASS 8/8** |
| 分段臂 | `python -B build/_suite_seg.py v2016-c6-fasttail` | **PASS 13/13** |
| 判题拓扑 | `python -B build/v1032_pc.py v2016-c6-fasttail 40` | **PASS 8/8**（bn=40，A/B 逐字节） |
| **专项：强打 UbDirect 阶梯** | `python -B build/_v2016_c6_ubdirect_case.py` | **PASS 3/3，且 B 列分支真跑**（见下） |

### 专项用例（自建驱动，因为本地五门对该臂零覆盖）

`build/research/2dtile/drv.cpp` **不注入 `a.bn/a.bid`（默认 0）**、且 `x/o0` 只有 `vector` 的 16 B 对齐
⇒ `RadiusUbDirect` 的 `bn/bid` 闸与 32/64 B 对齐闸会让它**一次都不进**（AGENTS §20 的同类盲点）。
`build/_v2016_c6_ubdirect_case.py` 在内存里改驱动（不碰冻结文件）：注入 `a.bn/a.bid`、把 `x/y/o0/o1`
抬到 64 B 对齐、`bn=40`（判题拓扑），插桩 `G_UD_FULL`（收口）/ `G_UD_SPARSE`（稀疏兜底）：

| 用例（fp32, D=2, 单批, !ignSame, k=20 ⇒ `k%8!=0`） | A==B | 插桩 I==B | `G_UD_FULL` | `G_UD_SPARSE` |
|---|---|---|---|---|
| `n=6144, m=400, r=15`（每查询全域期望 ≈27 命中） | True | True | **353** | 47 |
| `n=6144, m=400, r=6`（期望 ≈4 命中 ⇒ 全稀疏） | True | True | 0 | **400** |
| `n=4097, m=400, r=15`（`alN=4608`，末组 `gn=10` ⇒ Tb=8 + 残留 2 条） | True | True | 127 | 273 |

- **100 % 触发**：r=15 那格 `353 + 47 = 400 = m` ⇒ 每条查询都走新阶梯（批预扫的 512 档一条都没凑够 K）；
  88 % 走全域收口、12 % 走稀疏兜底，两条新路都被打到且**输出与标量链 golden 逐字节相同**。
- r=6 那格 `400/400` 走稀疏兜底（整行 `-1` + `[0,rsvdCnt)` 逐命中、`[rsvdCnt,20)` 保持 `-1`）⇒ 契约尾槽正确。

## 自检

- `v2015` 父包 `op_kernel/radius.cpp`：309 087 B，md5 `56d9f80dc7afae2bdb9db862d8d985ac`，`\r` 计数 0。
- 本包 `op_kernel/radius.cpp`：308 519 B（**−568 B**），md5 `b69d8650c1304ecd4d7114f06efbbb60`，`\r` 计数 0。
- 4 文件、`workspace = 0`（host 未动）、`uEnd = 179 712 B` 与父包逐字节相同（`static_assert` 原样）。
- 建包脚本：`build/_v2016_c6_fasttail_patch.py`（唯一变量替换，纯字符串级，可复现）；
  类型修正：`build/_v2016_fix1.py`；专项驱动/用例：`build/_v2016_c6_ubdirect_case.py`。
- 未发炮 ⇒ 本包所有性能字样仍为 `[UNVERIFIED]`（预期 c6 `256.105 → 115…190 µs`，`PLAN.md` §3.3）。
