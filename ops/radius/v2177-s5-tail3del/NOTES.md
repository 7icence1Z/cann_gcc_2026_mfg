# v2177-s5-tail3del —— 阶段 5「定长尾三连删」（DESIGN.md §6 #2）

> **未发**。本机无 NPU/CANN、无判题额度：本文件里所有时间/收益数字都是 `[UNVERIFIED]`（预期值 + 依据 + 反证条件），
> 唯一 `[LOCAL]` 证据是 `build/v2177_verify.py` 的语义对拍与 32 B 对齐穷举。

## 0. 血统

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2136-c2-thin-unlock/`（**逐字节复制**，未改冻结包） |
| 父包 md5 | `op_kernel/radius.cpp` `f1c4236dce5f6642a1446dedff3938a3` |
| | `op_kernel/radius_tiling.h` `1036a15004028cf2b3069319c56a7618` |
| | `op_kernel/tiling_key_radius.h` `afada4ae46bf3485043760dd0bd40bde` |
| | `op_host/radius.cpp` `3a9117f4cbec71b55c9dc38203abcd38` |
| 本包 md5 | `op_kernel/radius.cpp` `46cec28a07e5ec64c4c732a4bdc124b1`（314436 B） |
| | 其余 3 个文件与父包**逐字节相同**（见 §5 自检） |
| 唯一变量 | 阶段 5（`RadiusGlobalCSR` 内、`al64` 之后）的**定长尾三连删**，共 5 个 hunk、3 条机制 |
| 设计出处 | `build/c3c5_gap/DESIGN.md` §6 **#2「S5 定长尾三连删（`as=al64` / `bulk=&~7` / `cOff` 提升）」** |
| 原型 | `ops/radius/v2152-c4c5-turbo/`（同三条改动，但**从未编译过**：NOTES 自述本地 `Sort32` 桩缺声明）。本包把三条**干净地落到 v2136 基线上**并首次拿到本地语义读数 |

## 1. 改了什么（精确到行，父包行号 → 本包行号）

```
== insert  par L4737      -> pkg L4737-4740
  +                int32_t cst[28];                                 // [v2177] 每个 run 的 GM 起点只读一次（nsl <= 27）
  +                for (int32_t s = 0; s < nsl; ++s) {
  +                    cst[s] = u.cOff.GetValue((uint32_t)sCell[s]); // 父包在 2 个面 + j 面各读一次 = 3nsl 次 UB 标量读
  +                }
== replace par L4759      -> pkg L4763          （x / y 面，d2 循环内）
  -                            const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);
  +                            const int32_t cstart = cst[s];
== replace par L4767      -> pkg L4771          （fp16 staging Cast 粒度）
  -                            const int32_t bulk = ccnt & ~15;
  +                            const int32_t bulk = ccnt & ~7;   // [v2177] Cast 粒度 8 lane（=32 B），父包按 16 切 ⇒ 标量尾翻倍
== replace par L4783      -> pkg L4787          （pSJ 面）
  -                    const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);
  +                    const int32_t cstart = cst[s];
== replace par L4814      -> pkg L4818          （批量步长）
  -                const int32_t as = (int32_t)((al + 255u) & ~255u);
  +                const int32_t as = (al > 0u) ? (int32_t)al : 256;   // [v2177] `as = al`（al64 恒 64 lane 对齐 ⇒ 仍 32 B 对齐）
```

三条机制：

1. **`cOff` 提升**（`3·nsl` → `nsl` 次 UB 标量读）。父包 fp16 分组装填里，x 面 / y 面 / j 面各读一次
   `u.cOff.GetValue(sCell[s])`；本包进组前一次读进 `cst[28]`，三处复用。`nsl <= 27`（`sCell[27]`/`sCnt[27]`，
   L4637），故 `cst[28]` 足够（v2152 写的是 `cst[64]` + `s<64` 守卫；本包按真实上界收紧，栈上省 144 B）。
   **非 fp16 分支不动**（那里本来就是每 run 读一次，`u.cOff.GetValue` 残留计数 = 1，门禁按此校验）。
2. **`bulk = ccnt & ~7`**：`Cast` 目的起点 `dof[s]` 与池里落点都只要求 8 lane（fp32 ⇒ 32 B）；父包按 16 切，
   标量尾被翻倍成 0–15。语义逐位相同（尾 lane 仍走 `RadiusHalf2Float` 标量）。
3. **`as = al64`**：`al = (uint32_t)al64`、`al64 = (used+63)&~63`（L4688），父包再 `ceil256` ⇒ 每个查询槽里
   多出 `as-al` 条 padding lane，距离链 8 条宽 op 与 `CompareScalar`/`Duplicate(u.dd)` 都按 `w = nb·as` 白算。

## 2. 32 B 对齐证明（穷举，`build/v2177_verify.py` §3）

判据是**不变式**，不是抽样：

| 不变式 | 依据 | 穷举结果 |
|---|---|---|
| `as = al64` 且 `al64 % 64 == 0` ⇒ 槽宽 **256 B 整数倍** | L4688 `al64 = (used+63)&~63` | `al64 ∈ {64,128,…,1024(DD2)/1728(DD3)}` 全绿 |
| 掩码字下标 `(tq*as)/32` 必为整数（父包/本包 `GatherMask` 两处：L4879、L4912） | `as % 64 == 0 ⇒ as % 32 == 0` | 同上，0 违约 |
| `w = nb*as <= pcap = 4096`（`u.dd` 不越界） | `TbB = min(16, pcap/as)`，`nb <= TbB` | 311 组 `(dd, al64, nb)` 全绿 |
| `tq*as + al <= w`（GatherMask 单槽写 ≤ al） | 同上 | 全绿 |
| `bulk = ccnt & ~7 ⇒ bulk % 8 == 0` ⇒ Cast 写长 **32 B 整数倍** | 8 lane × 4 B(fp32) | `ccnt ∈ [0,1728]` 全绿 |
| Cast 目的 `dof[s]` 按 `roundup8` 累加 ⇒ **32 B 对齐**、且 `dof[s]+bulk <= dof[s+1]`（**不重叠**） | L4752 `dof = w2; w2 += (ccnt+7)&~7` | 6916 组 `(ccnt, 连续 4 run)` 全绿 |
| fp16 staging **源** `hPl[so]` 按 `roundup16` 推进 ⇒ half 视图下 **32 B 对齐**、`so+bulk <= so+need` 不越块 | L4751/L4753 `so = acc; acc += (ccnt+15)&~15` | 全绿 |
| 掩码/padding 语义：父包 `[al, as)` 的 padding lane 是 POISON ⇒ 从来不命中；本包 `as == al` 只是**不再读**这些 lane | L4709–4712 `Duplicate(..., POISON/al)` + L4873 `Duplicate(u.dd,-1.0f,w)` | 由 `A==B` 逐字节对拍实证（§4） |

**唯一风险点（写进代码即失效的方式）**：`as % 32 == 0` 依赖 `al64` 的 64 lane 对齐。若将来有人把 `al`
改成非 64 对齐（如按 `used` 直接取），`(tq*as)/32` 立刻变成非整字 ⇒ 必须同步改回 `ceil32/ceil256`。
`bulk` 同理：若有人把池目标 `dof` 从 `roundup8` 改成精确打包，`Cast` 目的基址立刻非 32 B ⇒ 真机 `ACL 507035`。

## 3. 预期增益（**`[UNVERIFIED]`**，来自 DESIGN.md §6 #2 的 cycle 账；本机无 NPU，读数一律未测）

| 格 | 机制账 | 预期 | 反证条件 |
|---|---|---|---|
| **c5** | `as 1280→1088`（`al64=1088`）：链 8 op × 192 lane × 0.036 = 55 cycle/查询；掩码 `w = nb·as` 40→34 词 × 15.5 = 93 cycle/查询 ⇒ ≈150 cycle/查询 | **−10.7 µs**（194.2→183.5）⇒ 28.83 分 **+0.14** | 判题 c5 µs 未降 ≥3 µs ⇒ 机制未兑现（先查窗口：c2 同码可漂 18%） |
| **c3** | fp16 档 `as 768→576`，`TbB 5→7`（仅批宽变化）；fp16 staging 标量尾 0–15→0–7 | **−1.5 µs** ⇒ **+0.10** | c3 反向变慢 > 3% ⇒ 判为 UB 布局位移副作用，回滚 |
| **c4** | `al64` 量级 ~512–614（DESIGN §1 估），padding 比例小 | −2~4%（≈−4.7 µs 属另一条 #1，**不计入本包**） | 同上 |
| **c6** | `al64` ~200（< 256 ⇒ 父包 `as` 恰为 256，本包 256→192/256） | −2~4% | 同上 |
| 其余四格 | CSR 臂不进 / `al` 小 | ≈0 | — |
| **合计** | | **+0.15~0.20 均分** | 判题若 < +0.1 则本机制不成立 |

**`TbB` 不会因此变大**（`pcap/as` 仍是 1，因为 `al64=1088`；只有 `al64=1024` 的格会 1→2）——**别把"批量化"算进这条账**。
`cOff` 提升的账面：UB 标量读 7.4 cycle × `2·nsl` × 每核格数 ≈ 数百 cycle/核，量级远小于上面两条，单独不可测（合包搭乘）。

## 4. 本地验证（`[LOCAL]`，`build/v2177_verify.py`，全量 23 s，**RESULT: PASS**）

运行：`python -X utf8 -B build/v2177_verify.py`（日志 `build/v2177_verify_out/v2177_verify.log`）

1. **静态**：4 文件合计 **342229 B** < 390000；`CRLF=0`、`bareCR=0`、控制字符 `0`；
   `currentWorkspace[0] = 0;` 保留；禁用 API（`And<uint8_t>` / `And<int32_t>` / `Muls<int32_t>` /
   `Duplicate<int64_t>` / `Select(` / `CAST_FLOOR` / `Or<uint16_t>` / `PRINTF(` / `getenv(`）命中 **0**；
   `(float)(<unsigned>)` 强转 **0**。
2. **唯一变量**：与父包内核逐行 diff = **恰好 5 个 hunk**，全部落在 L4737–4818 的三条改动内；
   `cst[s]` 复用点 2、`u.cOff.GetValue` 残留 1（非 fp16 面）、旧形态（`& ~15`、`ceil256`）均已消失。
3. **对齐穷举**：311 组 `(dd, al64, nb)` + 6916 组 `(ccnt, 连续 run)`，**0 违约**（§2 全部不变式）。
4. **`bn=40` 语义网格**（A = 出厂逐查询标量链 = 暴力 oracle，B = 本包向量臂；40 线程 `SyncAll` 栅栏）：
   - 3 个 c3/c4/c5-like 形状族（`n=6000/16384/8192`，`m=4096/5120`，`k=64`）
     × `DD ∈ {2,3}` × `FP16 ∈ {0,1}` × `ignSame ∈ {0,1}` × 密度 `r ∈ {0.126 稀疏, 0.8 稠密}`
     + 8 个 `r=2.0` 超额稠密（池装不下 ⇒ 结构性回退，验回退路径逐字节不变）；
   - **56/56 PASS**：`A==B` 逐字节相同（`2·m·k` 个 int64 全等）；
     `ok=40`（48 例进臂跑满）、`Σnq == m`、`unwritten=(0,0)`、`viol=0`；
   - 覆盖：`spOK` 臂 29 例、`!spOK` 标量臂 27 例、**`qsArm` 进入 8 例**、fp16 档 28 例、批处理 48 例；
   - 对齐探针 20/21（`RadiusAlnProbe`）：进臂例 `aln_n=160/280/320 > 0`、`aln_rem=0`；
   - **负对照**：把 `RPAD` 宏长度 +4 B ⇒ `aln_rem=160`（探针必响）⇒ 该门有灵敏度，`aln_rem=0` 不是"探针没接上"。
5. 本地**做不到**的（盲点照旧）：真机 `ACL 507035`、flag 语义、UB 越界、`tiling_key_*.h` 内容、
   以及 `qsArm` 的 96-lane **成功**子臂（`qsok=0`：本机合成 fixture 的 `nhx > 96`，只进到 `qsArm` 的标量回退）；
   它只共用 `(tq*as)/32` 这一个 `as` 依赖，已由 §2 穷举覆盖。
6. **⚠️ 常设门禁 `build/_suite_vec.py` 对本包「结构不可用」（与父包同因）**：
   `_suite_vec.py` 用的 `build/research/2dtile/shim2dt.h` 没有 `Sort32` / `MrgSort` / `MrgSortSrcList` 声明，
   而本内核线（`v2136` 起）在 `qsArm` 里调它们 ⇒ 向量列编不过。
   实测：`python -B build/_suite_vec.py v2177-s5-tail3del` 与 `... v2136-c2-thin-unlock`
   **报的是同一组错误**（`_tu_*_B.cpp: L5472/L5473` 起），⇒ **不是本包引入的回归，是这套 shim 的老缺口**；
   向量列要编得过只能走 `build/v2166_verify.py` 的 `compose()`（带 `SORT_STUB`），也就是本包 §4 的第 4 步。
   ⇒ 结论：**本包的验收读数只认 `build/v2177_verify.py`**；`_suite_vec.py` 的 PASS/FAIL 对它无判别力（父包同样红）。
7. `handoff/gpt/tools/check_scope.py --check` 在**本机当前仓状态**下恒 `RESULT: FAIL`：它自带
   「分支必须是 `overnight/radius-overnight-1121`、工作区相对 `main` 无改动」的旧快照判据，而本仓自 11-23 起
   已累积 21236 项区外改动/新增（其中只有 `build/radius_half.cpp` 12-01 22:23、`build/shots_pending.tsv` 12-02 05:48
   两处 ` M`，均**早于本包任何写入**，与本包无关）。`git status --porcelain -- ops/radius/v2177-s5-tail3del`
   只有 `?? ops/radius/v2177-s5-tail3del/`（新增），`ops/radius/` 里**所有既有包都是 `??`（未改）**。

## 5. 自检结论

- 4 上传文件：`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`、`op_host/radius.cpp` 与父包**逐字节相同**；
  `op_kernel/radius.cpp` 只在上述 5 个 hunk 不同。
- `workspace = 0`、无 `PRINTF`/`getenv`、无 unsigned↔float 强转 ⇒ 3 条上传红线全过。
- 未提交平台、未改任何冻结包 / `tools/` / `data/` / `refs/` / `AGENTS.md` / 既有 `build/` 脚本，未跑任何 git 写命令。
- **状态：未发**。预登记判据：判题 c5 `−≥3 µs` 且 c3 不反向变慢 > 3% 才算兑现（预期 +0.15~0.20 均分）。
