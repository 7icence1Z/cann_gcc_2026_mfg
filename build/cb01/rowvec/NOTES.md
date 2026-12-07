本对话开始时间 2026-11-26T01:51:07+08:00 ；我读到规格文件的字节数 = 17403 B（build/cb01/root/ROWVEC_SPEC.md，Get-Item .Length 读数）

---

# rowvec 作业记录（实现代理，2026-11-26 02:0x–02:2x）

> 本文件是**作业日志**（我做了什么、哪里踩了、数字怎么来的）。
> **交付物本身的自述**在 `ops/radius/v1231-idrow/NOTES.md`（规格 §7 要求的血统/唯一变量/五条/六条/预登记/收益/门禁输出/
> `[UNVERIFIED]`/反证条件全在那里）。两份内容不重复：这份记"过程与坑"，那份记"交付包"。

## 0. 最终数字（对着 `ops/radius/v1231-idrow` 现盘读数）

| 项 | 值 |
|---|---|
| 内核 | `ops/radius/v1231-idrow/op_kernel/radius.cpp`，**145 181 B**，md5 `D3DAA9C522BA658A676B857375E6CE3E`，crc32 `09BA33E5`，2 326 行 |
| 父包 | `v940-c2vec` 内核 134 063 B，md5 `3FDCDA816CE866E4E122719D2524F237`，crc32 `4CE34977` ⇒ **+11 118 B（+8.3%）** |
| 换行 | `\r\n` = 0、裸 `\r` = 0、其他控制字符 = 0 |
| `op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` | 三个都**父包逐字节相同**（md5 分别 `0EF3BB2B…` / `1036A150…` / `617ECDA0…`） |
| 七道门禁 | **7/7 PASS**（`_gate1`–`_gate7`，日志留在本目录） |
| 覆盖率报告 | `build/v1231_cov.py` ⇒ `rowOK` **11/37**（门禁口径）/ **20/37**（判题机对齐口径）；真跑 m4 向量写 **2/37** / **4/37** |
| 补充语义证据 | 24 条稠密用例 A==B 全同 **且 m4 100% 触发**（`_attempt/extra_dense.py`，`_extra_dense.log`） |

## 1. 规格 vs 现实：六处不一致（都按"规格为准 + 记录"处理，细节在包内 NOTES §3）

1. **`Cast(int32→int64)` 的 shim 版本在 core 之后** ⇒ 模板里的非依赖调用编不过 ⇒ 加了一条**只在 `FPGATE_LAND`（本地 shim）下编译**的前置声明（L939–945），真机不编、不新增符号。
2. **规格 §6 要求运行期门 `nhx >= 8`，但 §4 改动 E 要用 `nh` 选 `GatherMask` 的 src，而 `nh` 是那个 `GatherMask` 的输出** ⇒ 逻辑上不可能放在选 src 处。本包：`rowOK`（chunk 级）选 src；进入后**逐查询**按 `nhx >= 8` 决定"m4 向量写 / 标量退回"。两条要求都实现。
3. **改动 D 引用的"`v940` L1340–1345 的 `else` 那半边"落在 `segGate` 分支里**，而 `segGate` 真时 `rowOK` 恒假 ⇒ 那半边永不可达。按语义放到 `!segGate && !a.ignSame` 分支的 `else`，父包原循环体逐字留在 `!rowOK` 支路。
4. **`(a.k & 3) == 0` 我写成 `a.k % 4 == 0`**（同值）。
5. **规格 §4 改动 B 说"UB 峰值 164 608 → 166 656 B"，那是 `NB = 4864/3840` 旧注释时代的数**；当前 `NB` 按形状派发（512 / 2048），实测账：`ubEnd` 最大 106 816 → 108 864 B，`wEnd` 最大 172 352 → 174 400 B，**`wOK`（≤188 KB）在 NB∈{512,2048} × DD∈{2,3} × FP16∈{0,1} 全部组合上都仍为 1** ⇒ +2048 B 不翻转任何一道闸。
6. **规格 §4 改动 C 给的 `a.k > 0`** 我第一版误收紧成 `a.k >= 8`，**已改回规格原文**并重跑七门 + 覆盖率（重跑前 145 183 B / crc32 `042DA993`，重跑后 145 181 B / `09BA33E5`）。

## 2. 规格 §2 五条「为什么不是已闭方向」

见包内 NOTES §2（逐条复述 + 每条落到本包的行号）。这里只记一条**我的独立判断**：
`v381/v382/v383/v384` 三连负的是"落盘时机/窗口"，而本包第一次把**逐命中 `SetValue` 换成 `Cast` 向量写**；
`v1035` 的死因（`V_MTE3` 跨查询握手）本包**结构性避开**（chunk 末尾 `PipeBarrier<PIPE_ALL>` 收口，无新 flag）。

## 3. 规格 §4 六条门排除理由 + 一条规格没写的坑

六条见包内 NOTES §4。**规格没写、但我判为最大 WA 风险的一条**：
`Adds(gall, sel, …)` 之后只有 `PipeBarrier<PIPE_V>()` 就 `gall.GetValue(r)`（标量读向量结果 = V→S 依赖）。
父包在同类点位用的是 `SetFlag/WaitFlag<HardEvent::V_S>(0)`。规格逐字要求 `PipeBarrier<PIPE_V>`，我**没有加**（不自创握手），
但把风险写进包内 NOTES §8 第 2 条。**第二风险**：`m4 = 4` 时 `Duplicate`/`Cast` 只写 16 B < 32 B 写粒度 ⇒ 可能覆写
`[cntq+m4, cntq+m4+4)` 四个槽（那四槽本该留铺底 `-1`）。规格只论证了**落点** `t*8 % 32 == 0`，没论证**长度 ≥32 B**。

## 4. 规格 §5 预登记表

包内 NOTES §5 原样抄录（未改一个字）。执行时一律按该表的反证条件判定，不另立标准。

## 5. 规格 §6 收益算式 + 我这边能加的只有"边界"

包内 NOTES §6 原样抄算式与表格。**三句必须与算式一起读的话**：

- `[UNVERIFIED]`：**预期 +1.0~+1.7，其中 c3 占大头，c6 视覆盖率可能再加 0~2**。
  （规格原文写 `+1.2~+1.7`；我报账把下界放到 `+1.0`，因为我这台的覆盖率证明只覆盖 2/37 条用例走新写端、
  剩余靠"`nhx>=8` 在判题数据上会命中"这个**未验证**前提。）
- **不套 `v1004` 的体积税**：那条「+8.4% 字节 ⇒ µs 四格 +5~14%」的前提是"改动的新臂被闸挡在外面、四格不执行它"；
  本包改的正是 µs 四格自己执行的 `RadiusGridScan` 命中段 ⇒ **属机制，不属税**。但这是推理不是读数，仍 `[UNVERIFIED]`。
- 反证条件照规格 §5 表执行；另加一条整体作废条件：**`c4`/`c5` 任一变动 >2% ⇒ 路由判错**。

## 6. 规格 §7 门禁输出（原样尾）

命令与包内 NOTES §7 完全相同（`$env:PYTHONIOENCODING='utf-8'` 下跑，原始日志 `_gate1.._gate8_*.log`）：

```
[gate1] python -B build\_suite_vec.py v1231-idrow
  packofl-d2-n4097       A==B: True
RESULT: PASS   (0 个用例不一致 / 共 29)

[gate2] python -B build\_suite_cells.py v1231-idrow
  cells-ign-k16          A==B: True
RESULT: PASS   (0 个用例不一致 / 共 8)

[gate3] python -B build\_suite_seg.py v1231-idrow
  fullk-b2-n1025-k8            A==B: True
RESULT: PASS   (0 个用例不一致 / 共 13)

[gate4] python -B build\_golden_cmp.py v940-c2vec v1231-idrow
  编译 OK: v940-c2vec              kernel crc32=4CE34977  134063 B
  编译 OK: v1231-idrow             kernel crc32=09BA33E5  145181 B
  ... 8 条 逐字节相同 ...
RESULT: PASS   (0 个用例不一致 / 共 8)

[gate5] python -B build\v1032_pc.py v1231-idrow 40
RESULT: PASS   (0 个用例不一致 / 共 8)

[gate6] python -B build\_prefire_check.py ops\radius\v1231-idrow --parent=ops\radius\v940-c2vec
差分：新增/改动 127 行（父包 v940-c2vec）
[OK  ] v1231-idrow  (0 err / 0 warn)
RESULT: PASS（可发）

[gate7] python -B build\hostwin\host_syntax_check.py
HOST SYNTAX PASS（桩不等于真头文件）
        # 额外：python -B build\hostwin\host_syntax_check.py v1231-idrow
        #   ops\radius\v1231-idrow\op_host\radius.cpp:165:66: warning: unused parameter 'context'
        #   !! 开关行没找到，B 态检查跳过   ← op_host 与父包逐字节相同，这条 !! 是父包自带的
        #   HOST SYNTAX PASS
```

## 7. `build/v1231_cov.py` 的结论（规格 §7 额外要求）

**问题**：`rowOK` 是运行期门（`bs` 依赖 UB 容量 / 所有权 / 对齐 / 每核查询区间），用 Python 复算必然漂。
**做法**：把内核源码在内存里打两处 `fprintf` 探针（`rowOK` 之后、`nhx` 之后），用**与门禁完全相同的 shim + driver**
编探针 exe 逐用例跑；`ops/` 里的包**一个字节不动**，临时 TU/exe 全在 `_attempt/cov/`。

**A 趟（门禁同款驱动，规格要的那个数）**：29 个 `_suite_vec` 里 **11** 条 `rowOK` 真；8 个 `_suite_cells` 里 **0** 条 ⇒ **11/37**。
**B 趟（把驱动 `o0` 强推到 32 B 对齐 = 判题机代用）**：**20/29 + 0/8 = 20/37**。
两趟差 9 条，全是 `burst/aln`（本地 `std::vector<int64_t>` 只保证 16 B 对齐、判题机 `aclrtMalloc` 恒 512 B）⇒ **本地假象，不是真门**。
真门里拦得最多的是 `burst/nslot`（4 条，`nslot > WSLOT = 4096`，判题机同样拦）与 `segGate`。

**逐条拦它的门（A 趟全表见 `_gate8_cov.log`）**：
`burst/aln` ×9（n256-d2-k8、n1025-d2-k8、n1025-d3-f16-k32、n4097-d3-k8、dense-f16-d2-n4097、f16-d2-n2049-k4、
sparse-k64-d2-n2049、packmix/packofl-d2-n4097）、
`burst/nslot` ×5（fullk64-d3-n1025、ign-d2-n1025、sparse-k128-d2-n2049、m75-k64-d2-n256、m75-k128-d2-n256）、
`segGate` ×2（fullk8-d2-n4097、cells-c4like-k8）、`ignSame` ×1（ign-d3-n1025-f16）、
`未进 RadiusGridScan` ×2（r0-d2-n4097、r0-d3-n1025）+ **cells 7/8**（走 cells 臂 `RadiusQueryCells`，与 c4/c5/c6 之外的形状无关）。

**「真的跑过 m4 向量写」= 2/37（A 趟）/ 4/37（B 趟）**：`dense-d2-n4097`（33/33 查询）、`dense-d3-n1025`（97/97）、
B 趟加 `dense-f16-d2-n4097`（33/33）、`packofl-d2-n4097`（15 查询）。其余 9 条 `rowOK` 真的用例，全部查询都是
「标量退回（`0 < nhx < 8`）」或「零命中」—— 因为那 9 条是 `half=400` 的稀疏点云，每查询命中数 < 8。

**⇒ 这就是"门禁全绿但新路没跑"的实证**（AGENTS §8.5）。为补这个洞，另做了 `_attempt/extra_dense.py`：
24 条稠密用例（`r=2.0, half=4`）× `k∈{8,16,32}` × `D∈{2,3}` × `f32/f16` × `m∈{33,97}`，
**A==B 全同 + m4 覆盖 100% 查询**（`rok/m4/fb = 1/查询数/0`）⇒ 新写端的语义证据从 2 条扩到 26 条。
**注意：这 24 条不是规格七门之一，只是补充证据，不能写进"门禁通过"报账。**

## 8. 关于 c6（lead 三问中的 ②）

- **c6 形状（`k=16`, `D=2`, fp32, 单批, `n<8192`）会进新路**：本地对应用例 `n2049-d2-k16` **A 趟就 `rowOK` 真**
  （5 个 chunk、165 条查询被探针看到），**不被 `burst`/`seg`/`segGate`/`k`/`ntab` 任何一条挡**。
- **但本地这 165 条查询里 0 条走进 m4**：41 条"标量退回"、124 条零命中 ⇒ 本地 `r=6.0` 稀疏 fixture 命中太稀。
  ⇒ **c6 的收益完全取决于判题数据上"每（查询,块）命中数 ≥8"的比例**。判题数据是稀疏的
  （AGENTS §0.0：命中率 10~20%）但 **c6 的 `K` 只有 16 ⇒ 只要某查询真实命中 ≥8 个点就必然触发**（命中被 K 截断前通常远多于 8）。
  ⇒ 我的判断：**c6 在判题机上会大量走进 m4**，但这是 `[UNVERIFIED]`（本地测不到判题密度）。
- **`_suite_cells` 8 条为什么 0/8**：`cells-c4like-k64/-dense64/-k128/-d3-k32`、`cells-c5like-f16-*`、`cells-ign-k16`
  **7 条根本没进 `RadiusGridScan`**（它们走 cells 臂 `RadiusQueryCells`，是另一条代码路径，本包一个字没动它），
  剩下的 `cells-c4like-k8` 进了却被 **`segGate`（`(qs1-qs0)*a.k > 4096`）** 挡住。
  **一句话回答 lead**：**c6 形状没有被任何门挡；被挡的是 cells 臂那 8 条 —— 5+2 条压根不走这段代码（cells 路由），
  1 条走 `segGate`。所以 c4/c5 的"不动"是结构性的，不是我这发运气好。**
- 另给一条 lead 可能关心的：**`rowOK` 里 `nslot = nq·kk ≤ WSLOT = 4096` 是 c6 覆盖率的一个隐藏上界** ——
  `k = 16` 时每核每组查询最多 `4096/16 = 256` 条（本地这 5 个 chunk 每个 33 条查询、`nslot = 528`，远未撞上）。
  判题机 c6 的每核查询数 ≈ `m/40`，只要 `m ≤ 10240` 就撞不到；**若 c6 的 `m` 比这更大，chunk 循环会不会自动收窄 `nq`，
  我在本地没测到**（本地没有能触发这条的 c6 级 fixture）⇒ 记一条 `[UNVERIFIED]`，我没有改 `WSLOT`（规格禁区）。

## 9. 清理

- 规格外的调试中间物（`_case_9252.txt`、`_dbg_*.txt`、`_tu_*`、`*.exe`）**全部挪进或只写在 `_attempt/` 下**，
  本目录根只剩：`NOTES.md` + `_gate{1..8}_*.log` + `_gate7b_host_pkg.log` + `_extra_dense.log` + `_attempt/`。
- `_attempt/` 里留了两个**可复跑**的脚本（`extra_dense.py`、`dbg_guards.py`）与覆盖率临时物；
  `dbg_guards.py` 是我查 `bs` 子项的临时探针，**结论已写进 §7/§10，脚本可弃**。

## 10. 一次踩坑记录（供以后复用）

查 `bs` 为什么假时，探针里 `fprintf(..., "%ld", (long)b0)` 打出来 `-1`、`(long)(b0 - (sbase+nslot))` 打出 `-3105`，
而 `b0 < 0` 又为假 —— 自相矛盾。原因：**Windows 是 LLP64，`long` 只有 32 位**，`b0 = 0x7FFF…FFFF`
被截成 `0xFFFFFFFF`（= -1），差的低 32 位是 `-3105`。**内核没错，是探针的格式串错了**：
在这个仓里打 64 位整数一律用 `(long long)` + `%lld`（MinGW 的 `%lld` 是 64 位），别用 `%ld`。
教训：**探针读数自相矛盾时先怀疑探针的 ABI，再怀疑内核。**
