# v998-vecout —— 把"逐命中标量回填槽位"整段换成两条 `Cast`

## 0. 状态

- **未发炮**（本包只到"五门全绿 + 预登记判据"，没有 sid，不许外借别人的）。
- 血统：`ops/radius/v940-c2vec`（整目录复制后改）。
  - 父包 `op_kernel/radius.cpp` md5 **3FDCDA816CE866E4E122719D2524F237**（134063 B）。
  - 本包 `op_kernel/radius.cpp` md5 **769DE22A2851C57E403BF71E34C44E37**（137431 B，+3368 B）。
  - 整目录 157351 B → 160719 B。`op_host/`、`tiling_key_*`、`radius_tiling.h` **一个字节未动**。
- 影响格：**c1 / c7 全部**（`m=75`，每核 3.75 查询），**c8 / c2 部分**（`m=20`，每核 1 查询；c2 还要
  落在 `RadiusRunSegVecF32` 派生出来的 `n0/head` 上，见 §4）。c3/c4/c5/c6 走 `segGate` 分段支，
  **一行不改**，golden 8 用例逐字节相同可证。

## 1. 唯一机制变量（具体到文件与行）

全部在 `op_kernel/radius.cpp` 的 `RadiusGridScan<DD,FP16>` 内，**同一条链的三段**，拆不开：

| # | 行（本包 `op_kernel/radius.cpp`） | 改什么 |
|---|---|---|
| E1 | L1021（`sel` 声明之后） | 新增 `LocalTensor<int32_t> t2v(TPosition::VECCALC, oIX, NB);` —— 占的是 v427 起就空着的 `oIX` 槽 ⇒ **UB 布局一字节不动** |
| E2 | L1256–1272（块循环头、逐查询循环之前） | 只在 `!segGate`：造元素号表 `t2v[e] = nbase + e`，float 域「8 种子 + 倍长 `Adds`」+ 一次 `Cast` |
| E3 | L1303–1309（`CompareScalar` 之前） | 只在 `!segGate && a.ignSame`：把自身 lane 的 `d2` 毒成 `GRID_FAR` ⇒ `LE(r2)` 必假 ⇒ 自身不进掩码 |
| E4 | L1331（`GatherMask` 的 `src0`）+ L1336–1363（命中写出） | `src0` 从**字节偏移表 `ix`** 换成 **`t2v`**；命中写出从「逐命中 `GetValue` + 除法 + `RadiusPut2`」换成「`Cast` 写行 1 + `Duplicate` 写行 0 + `Cast` 写行 1」，长度必须是 4 的整倍数，否则回退原逐命中路径 |

**为什么不能拆**：E4 报出的 `sel[r]` 语义完全由 `src0` 决定。只要 `src0` 还是 `ix`，`sel[r] = hit*(DD*4)`，
就必须逐命中除以 `DD*4` 再加 `nbase` ⇒ 390 cycle 的标量链一分也省不掉；只把写回向量化（E4 + `ix` 不动）
省不到除法与加法，且 `Cast` 拿到的还是字节偏移。反过来只换表（E2 + E4 前半）不换写回，则表白造。
E3 是 E4 的**逻辑前提**：E4 把两条 `ignSame`/`!ignSame` 循环合成一条，自剔除必须挪到上游；挪到掩码之前
才同时消掉「逐命中条件分支」这笔钱。

## 2. 为什么不是已封方向（逐条）

`build/qvslab/REPORT.md` Route 5 曾给三条否证。三条都**只对"没有元素号表"的实现成立**：

1. *「`j` 在向量域里拿不到」* —— 说的是 `GatherMask` 只能吐出 `src0` 里的东西。现在 `src0` 就是
   `j` 本身（`t2v[e] = nbase + e`）⇒ 否证消失。造表这条路曾被 v982-tabpair 判"收益 0"，但那一发
   **是拿向量表去替换标量表**（替换后仍要逐命中除 `DD*4`），省的是"造表"这 1.11 µs 的一部分；
   本包**多造一张表**，省的是"每查询 390 cycle"，是两笔不同的钱。
2. *「每查询行基址要按 `nh` 偏移（标量）」* —— 本包不改"行基址"的算法，仍用 `qrow = qi*kk`
   （v773 已提出循环），只在 `cntq == 0` 时对**第 0 槽**落一次 `Cast`（`lo = 0, hi = len`）⇒ 基址是
   `(q*kk)*8`，与 `nh` 无关。
3. *「`ignore_same_index` 需要逐命中条件删除」* —— v350 的注释里早就写着"自剔除可以挪到掩码里，
   只是当时不知道掩码位序"。现在**不需要知道位序**：把自身那一 lane 的 `d2` 改成 `1e30`，
   让 `CompareScalar` 自己不置位，位序无关。

## 3. 预期增益（`[UNVERIFIED]`：本机无 NPU / 无 CANN，一个数都没实测）

| 量 | 值 | 依据 |
|---|---|---|
| 省下 | 390 cycle/查询 − 约 30 cycle（3 条向量 op，≤32 lane） | `build/qvslab/REPORT.md` §4 的 1240 = 840（压实）+ 390（逐命中）+ 10（填充/落盘） |
| 折 µs | ≈ 0.167 µs/查询（按 2.15 GHz） | 时钟是假设，未证 |
| c1 | 8.850 → **≈ 8.22**（−0.63） | 75 查询 / 20 核 = 3.75 条，再扣造表 ≈ 0.03 µs/核 |
| c7 | 8.983 → **≈ 8.35** | 同 c1 形状（fp16） |
| c8 | 7.297 → **≈ 7.13** | 1 查询/核 ⇒ −0.17 |
| c2 | 7.240 → **≈ 7.07 ±0.2** | 同上，但见 §4 第 1 条 |
| 逐格分（tbest 取 5.130/4.527/5.197/4.660） | c1 +3.5、c2 +1.3、c7 +3.5、c8 +1.3 | `100/(1+ln(t/tbest)/ln1.5)` |
| **衍生均分** | **≈ +1.1 ~ +1.2** | 只动 4 格，按 8 格等权 |

**预登记判据（发炮前写死，事后不许改）**：

- **成立**：c1 与 c7 **同时**各降 ≥ **0.25 µs**（可重复性下限：c1 ±0.05 / c7 ±0.15），且 c2 不低于
  7.24（c2 是窗口计，不能当机制证据）。
- **反证**：c1、c7 的降幅都 < 0.25 µs ⇒ "390 cycle 的逐命中链"这条分解**错**，本方向连同 qvslab §4 的
  1240 分解一起作废；不许用"体积税"当解释，除非 c2/c8 也同向变差（体积税会惩罚没碰的格）。
- **必查**：c4/c5/c6 是否纹丝不动（golden 已证逐字节相同，若判题机上这三格动了，说明不是本包机制）。

## 4. 残余未知（按风险排序）

1. **int64 `Cast` 真机可用但有前提**：v809（`RadiusQueryCells`）与 v735 都在判题机上跑过
   `Cast(LocalTensor<int64_t>, LocalTensor<int32_t>)`，**8/8 Pass** ⇒ API 面不是未知。未知的是
   **本包的用法**：`dst` 落在 `oW0/oW1` 的 `q*kk*8` 偏移上（不是数组头）。所有基址与长度都是 32 B 整倍
   （要求 `kk % 4 == 0` 且 `len % 4 == 0`，都由 `if` 守住，守不住就走回退支），按 §4 第 1 条真机硬规则
   应当合法，但**没有先例直接证过"非零偏移的 int64 视图"**。若真机 RE，第一个要看的判据就是
   `c1` 的 `ACL error 507035`。
2. **向量写的 32 B 落盘粒度**：E2 的 `Cast(t2v, ...)` 只写 `nb8 = nvu & ~7` 个元素，余下 ≤7 项走标量，
   两种解释（按 `count` 截断 / 按 32 B 块落盘）下都安全。但 `oIX` 之后紧邻 `ix` 那张字节表，
   **一旦越界就是整块 WA** ⇒ 这是本包最脆的一处，`nb8` 的推导必须复核。
3. **`Cast`/`Duplicate` 三条向量 op 之间没有 `PipeBarrier<PIPE_V>`**：依 L1245–1249 的先例（同 pipe
   顺序执行），且 `sel` 既是 `Cast` 的源又是 `Duplicate` 的落点，属于"同 buffer 连续读写"。
   若真机出现脏数据，第一个修法是在 `Duplicate` 前补一条 `PipeBarrier<PIPE_V>()`。
4. **c2 是否真进这条臂**：c2 走 `RadiusRunSegVecF32`，进 `RadiusGridScan` 时 `n0/head` 可能非 0，
   `rot` 循环把它们拼起来。E2 的表按 `nbase` 造，与 `rot` 无关，逻辑上成立；但若 c2 的 `nh` 经常
   `% 4 != 0`，它就退回逐命中路径、**收益接近 0 而不是负**（这是本包对 c2 的预期下限）。
5. **体积税**：内核 +3368 B。`AGENTS.md` §0.7 第 5 条"所有 +0.5~2.5 KB 的包在 µs 四格稳定 +5~12%"
   是**观测**不是机制（v650 把新代码挪进冷函数就收回 0.31 分，说明税主要来自**被执行**的指令）。
   本包删掉的执行指令远多于新增的（每查询 96 条标量 → 3 条向量），但这条读数关系没有被推翻过 ⇒
   风险仍在，上面预登记判据里已把"c1/c7 都不动"设为反证条件。

## 5. 五门读数（本机，2026-11-25）

| 门 | 命令 | 结果 |
|---|---|---|
| vec 29 | `python -B build\_suite_vec.py v998-vecout` | **PASS 0/29 不一致** |
| cells 8 | `python -B build\_suite_cells.py v998-vecout` | **PASS 0/8 不一致** |
| seg 13 | `python -B build\_suite_seg.py v998-vecout` | **PASS 0/13 不一致** |
| golden 8 | `python -B build\_golden_cmp.py v940-c2vec v998-vecout` | **PASS 8/8 逐字节相同** |
| prefire | `python -B build\_prefire_check.py "ops\radius\v998-vecout" --parent="ops\radius\v940-c2vec"` | **PASS 0 err / 0 warn** |
| cast 静态 | `python -B build\freesmall-tabfloat\lint_aicore_cast.py ops\radius\v998-vecout` | **OK 0 处可疑** |

`_suite_vec` 的 B 列这次**真的执行了**这条新路径：本地 shim 原本没有 `Cast(int64←int32)` 与
`Cast(int32←float)` 两条真机重载，所以 v940 把 v809 的 shim 补丁放在 `RadiusCellGroup` 之前（对
`RadiusGridScan` 无效）。本包把那段补丁**原样上移**到 `RadiusGridScan` 之前（`FPGATE_LAND` 判据不变，
真机不定义该宏 ⇒ 预处理掉、零影响）⇒ B 列从此能编、能跑真语义对拍。
**这段补丁代码本身不算机制改动**：真机编译时它不存在。

`check_scope.py --check` 在本仓**必然 FAIL**：它手里的 `BASE.json` 是 11-21 的
`overnight/radius-overnight-1121` 分支快照，而仓库现在在 `main`，全仓 3942 条"越界/被改"全部是这几天
别的窗口动的。本包只**新增** `ops/radius/v998-vecout/**`，没有改/删任何既有文件（v940 目录仍是
157351 B、内核 md5 未变）。
