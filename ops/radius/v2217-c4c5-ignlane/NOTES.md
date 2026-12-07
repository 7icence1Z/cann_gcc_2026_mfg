# v2217-c4c5-ignlane —— `ignore_same_index`：距离域 13-op 罚链 → 标量单 lane 屏蔽（移植到 v2202）

> **状态：未发**（本包没有平台 sid，未提交、未跑判题机；全部读数均为本地门禁）。
> **一句话**：把已验证的 `v2167-c4-ignlane` 的唯一变量**逐字移植**到当前基线 `v2202-c5-cidfold`：
> 在 `spOK && a.ignSame` 臂，把「每批 `nb` 次 `Adds(al)` + 5 条宽 `w=nb·as` 依赖链 + 6 道 `PipeBarrier<PIPE_V>`」
> 换成「`nb` 次 ≤11 步**标量二分**（藏在 V 流水影子里）+ 1 对 `V_S` + `nb` 次 `dB.SetValue` + 1 对 `S_V`」，
> **一条向量指令都不补**；旧链原样留在 `r2 >= 1e29` 的 `else` 里当兜底。
> 本地门禁 `build/v2217_verify.py` = **RESULT: PASS**（P0–P6，**103 项全 PASS / 0 FAIL**，exit 0；
> 其中 P2 是**真 g++ 编译 + 真执行**源文件里的这段文本，**211 120 例 0 失败**）。

本包只写自己的 sid：**未发**。血统包 `v2167` 的读数仅作为「机制来源」引用，不借它的 sid 当本包读数。

---

## §1 血统与唯一变量

| 文件 | 父包 `v2202-c5-cidfold` | 本包 `v2217-c4c5-ignlane` |
|---|---|---|
| `op_host/radius.cpp` | 22 801 B / `3a9117f4cbec71b55c9dc38203abcd38` | **逐字节同** |
| `op_kernel/radius_tiling.h` | 1 562 B / `1036a15004028cf2b3069319c56a7618` | **逐字节同** |
| `op_kernel/tiling_key_radius.h` | 3 430 B / `afada4ae46bf3485043760dd0bd40bde` | **逐字节同** |
| `op_kernel/radius.cpp` | 322 442 B / `9aa1f389486ca725695c75c85960a07e` | **325 596 B / `9e02e9bd8cbec26f4cfb2d78081b416f`** |

- 4 文件合计 **353 389 B < 390 000 B**；4 文件 **CRLF = 0、bare CR = 0**；brace `1311/1311`。
- 唯一变量 = `op_kernel/radius.cpp` 的 `spOK && a.ignSame` 块（v2202 L4953–L4969，16 行）。
- **diff 是纯插入**（`difflib`，`autojunk=False`）：**2 个 hunk，-0 / +36 行，+3 154 B**，
  插入点 1 = 父包 **L4953 之后 / L4954 之前**（+35 行），插入点 2 = 父包 **L4968 之后 / L4969 之前**（+1 行）。
  ⇒ 除这 36 行外，**父包每个字节都在原地**（P0 逐行 opcode 断言 `dele == 0`）。
- 机制来源：`ops/radius/v2167-c4-ignlane`（其 `NOTES.md` 自述「未发」、本地 PASS）。本包不继承它的父包 `v2136`，
  而是把同一段文本移植到 `v2202` 的**新槽宽语义** `as = al`（v2177，L4919）上：
  槽宽 = `al`，所以 `dB.SetValue(ts*as + idx)` 与旧链读的 `dB[ts*as + lane]` 是**同一组 lane**，无需任何换算。

不是已封方向：`FACTS.md` / `CLOSED_LINES` 关掉的是造表向量化、blockDim、屏障数量、写端攒批、FMA、fp16 打包、
块级 AABB / 一维 F2 桶 / 标量 qgrid。本包**不改算法族、不改候选顺序、不改 UB 布局**，只把「逐 lane 距离罚」
换成「标量定位后单 lane 写」——这是 v2167 已验证的净删除型改写，不是那些已闭线。

---

## §2 代数：被换掉的 6-op 链**恰好**是 `dB[lane] += 1e30 ⇔ ppj[lane] == qi`

父包每批、每 lane 的链（`tB[ts*as]` 是 `w` lane 的工作区，`p = u.ppj[lane]`，`q = qi`）：

```
Adds(tB[ts], ppj, -q, al)      // p - q
Mul (tB, tB, tB, w)            // (p-q)^2
Mins(tB, tB, 1.0f, w)          // min((p-q)^2, 1)
Adds(tB, tB, -1.0f, w)         // min(...) - 1
Muls(tB, tB, -1.0e30f, w)      // (min(...)-1) * (-1e30)
Add (dB, dB, tB, w)            // 距离域相加
```

`p`、`q` 都是**整数**（`j` 号；`q` 来自 `qif`，见 §5），`n <= 20480 < 2^24` ⇒ float32 精确表示。
于是 `(p-q)^2 ∈ {0,1,4,...}`：

- `p == q` ⇒ `0 → 0 → -1 → +1e30` ⇒ `dB += 1e30`；
- `p != q` ⇒ `(p-q)^2 ≥ 1 → 1 → 0 → 0` ⇒ `dB += 0`。

P1 在 `p,q ∈ [-8,300) ∪ {16383,16384,20479,20480,65535}` 的 **313×313 对**上逐对验证（`f32` 逐步舍入），
**0 失配**。⇒ 旧链对整批的净效果 = 在唯一命中 lane 上加 `1e30`，其余 lane 原样。

新写法在这条唯一 lane 上写 `3.0e38f`（比 `1e30` 更大），于是**掩码逐 bit 同**的条件是 `r2` 同时小于两者。
判题契约 `r <= 2` ⇒ `r2 = r² <= 4`，离 `1e30` 有 29 个数量级；代码仍保留 `r2 >= 1e29` 时**回退旧链**，
所以即使上游哪天把 `r` 放大，语义也**一分不改**（P2 对 `r2 ∈ {1e29f, 1e30f, +inf}` 的 79 170 例验证：
dB **逐 bit 相等**、标量写 0 次）。

---

## §3 为什么可以二分：`ppj[0, real)` 严格升序，哨兵全在 `[real, al)`

1. 池先整段投毒：`Duplicate(u.ppj, -1.0f, al)`（L4813，`al = al64`），再按 run 装填 `real` 个真实 `j`（L4894–4905，
   fp16 档 L4859–4890 同构），装填后 `PipeBarrier<PIPE_ALL>()`（L4906）。
2. 顺序**不是**装填顺序：`if (spOK && !useHalo) RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8);`（L4907）
   把整池按 key = `-j` **降序**排（Sort32/MrgSort 腿；`RadiusSortPoolG` 定义在 L3663，
   键变换 `Muls(dd, ppj, -1)` 后 `… Mins(dd, dd, -1e30)`，即 `ppj == -1` 的键被压成 `-1e30`）。
   降序的 `-j` ⇒ `j` **升序**；`-1e30` 是最小键 ⇒ 哨兵落**尾部** `[real, al)`。
   `RadiusSortCalib` 的既有自检（`2*s+lo` / `262-s` 的定位断言）就是按这个序写的，v2045 起在判题机上跑。
3. `real` 的取值：`real = Σ sCnt`（run 长度之和，L4749 声明、L4789 外层门 `real > 0 && al64 <= pcap`、
   L4790 `spOK` 要求 `real >= 64`）。⇒ 池里**恰好** `real` 个真实 `j` 落在 `[0, real)`（升序），
   `[real, al)` 全是 `-1` 哨兵。
4. **`useHalo` 是死臂**：`bool haloG = false;`（L4093，注释「关闭 2D Halo（9n scatter 税）」），
   `bool useHalo = haloG;`（L4321），全文件**没有** `haloG = true` ⇒ `spOK = useHalo ? true : (…)` 永远走
   `(real >= 64 && …)` 那一支，且 `RadiusSortPoolG` 的 `&& !useHalo` 门永远成立（P6 逐条断言）。
   ⇒ 不存在「halo 档池未排序却进二分」的洞。
5. 二分只在 `[0, real)` 内（`hi = real - 1`），**永不读哨兵**。`qi` 若不在池里 ⇒ `hit = -1` ⇒ 不写
   （等价于旧链「什么也不加」）。`qi >= 0` 由 L4696 `pQJ[dst] = (float)(int32_t)(st + t)` 保证（查询号 ≥ 0），
   所以哨兵 `-1` 也**不可能**被命中（p6 断言了这条合同）。

---

## §4 `nb` 上界：预钳值确实到 64，但**钳在 nb 之前** ⇒ `pLane[16]` 正好安全

lead 的担心（`al=64, pcap=4096` 时 `TbB` 可能是 64）是对的，但 v2202 自己先钳了：

```
const int32_t as  = (al > 0u) ? (int32_t)al : 256;       // L4919 [v2177] as = al
const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;     // L4920 4096 / 2048
int32_t TbB = laneB / (as > 0 ? as : 256);                // L4921  as=64,pcap=4096 -> 64
if (TbB > 16) { TbB = 16; }                               // L4922  ← 钳在这里
int32_t rowBo = (int32_t)((pcap / 2) / kk8);              // L4924 只可能更小
if (rowBo < 1) { rowBo = 1; }
…
if (nb > TbB) { nb = TbB; }                               // L4931
if (nb > rowBo) { nb = rowBo; }
```

P0b 在**真实定义域** `al ∈ {64,64+64,…,nmax}`、`(pcap,nmax) ∈ {(4096,1024),(2048,1728)}` 共 **43 个 (pcap,al) 点**
上用源码公式重算：

| 量 | 值 |
|---|---|
| 预钳 `TbB` 最大值 | **64**（`as=64, pcap=4096`，确实就是 lead 担心的那点） |
| 钳后 `nb` 最大值 | **16** |
| `nb*as` 最大值 | **4 096 = pcap** |
| `pLane[16]` 下标上界 | `(nb-1)*as + (al-1) = nb*as - 1 <= pcap - 1` |

⇒ `int32_t pLane[16]` 在**当前源码**下是**恰好**安全（不是「拍脑袋 16」）：多 1 个就浪费，
少 1 个（=15）在 `as=64..256` 档会越界。若未来基线把 `TbB > 16` 的钳位改大，`build/v2217_verify.py::p0b_nb_bound`
会直接 FAIL（它把 pLane 尺寸与重算上界绑死）。

---

## §5 新臂的同步与可见性（没有新增 UB、没有新增向量指令）

新文本（本包 L4953–L4988，`if (a.r2 < 1.0e29f)` 支）：

```
if (a.r2 < 1.0e29f) {
    int32_t pLane[16];
    for (ts < nb) { qi2 = u.qif.GetValue(q+ts); … 标量二分 u.ppj[0,real) … pLane[ts] = hit; }
    SetFlag<HardEvent::V_S>(0);  WaitFlag<HardEvent::V_S>(0);   // 距离链向量写 dB 结束 → 标量写
    for (ts < nb) if (pLane[ts] >= 0) dB.SetValue((ts*as + pLane[ts]), 3.0e38f);
    SetFlag<HardEvent::S_V>(0);  WaitFlag<HardEvent::S_V>(0);   // 标量写 dB → CompareScalar 向量读
} else {
    … 父包 16 行旧链**逐字节**…
}
```

顺序理由（P4 按字符偏移逐条断言）：

- `V_S` 在**第一次** `SetValue` 前：距离链在本批是 V 侧写 `dB`（`Add(dB,dB,tgt,w)` 等），标量改同一段 UB 必须先等 V。
- `S_V` 在**最后一次** `SetValue` 后、L4990 `CompareScalar(u.msk, dB, a.r2, …)` 前：V 读 `dB` 前必须等标量写完。
- 二分读 `u.qif` / `u.ppj` 发生在 `V_S` **之前**（P4 断言 `GetValue((uint32_t)mid)` 偏移 < `V_S` 偏移）：
  这两块 UB 在本批开始前已由 `PipeBarrier<PIPE_ALL>()` 收尾 —— `u.qif` 的 DMA（L4916）后紧跟 `PIPE_ALL`（L4917）；
  `u.ppj` 的排序 `RadiusSortPoolG` 函数尾自带 `Adds(u.ppj, u.tmp, 0.0f, n)` + `PipeBarrier<PIPE_ALL>()`（L3695）。
  也就是说二分是**藏在 V 流水影子里**的，不额外加 drain。
- 新臂**零向量指令**：无 `Adds/Mul/Muls/Mins/Add/Duplicate/PipeBarrier`（P4 对 7 个符号逐条断言 `not in`）。
  全臂只多出 ≤16×⌈log2 1728⌉ ≈ 176 次 UB 标量读 + ≤16 次 `SetValue` + 2 对 flag。
  UB 标量读按项目价 ~7.4 cycle、向量 lane 按 ~0.156 cycle 计（`OPLAW.md` / `FACTS.md` §17.1），
  旧链每批是 `5w` lane 的依赖链（`w` 最大 4096）⇒ **净删除**；但具体 µs 增益 `[UNVERIFIED]`（无判题机）。
- **UB 布局零改动**：补丁不新增 `LocalTensor`（305/305）、不新增 `Duplicate`（81/81）、不新增堆分配；
  `pLane[16]` 是 64 B 栈数组。UB 常量 `188928/181792/oPX/oPZ/oPJ/oDD/oTM/oMK/oRW/oR3/oHV/oHT/oSB/nmax/pcap`
  在**可执行文本**里计数逐项不变（注释里多引了两次 `pcap` 字样，代码计数不变）。

---

## §6 红线（P0/P6 逐项机器断言）

| 项 | 结果 |
|---|---|
| 只上传 4 文件 / 非变量文件逐字节同 | PASS（3/3 IDENTICAL） |
| 源码总量 < 390 000 B | **353 389 B** PASS |
| CRLF / bare CR | **0 / 0**（4 文件全查）PASS |
| `workspace` 严格 0 | `currentWorkspace[0] = 0;` 在 `op_host/radius.cpp`，且 host 与父包逐字节同 PASS |
| `PRINTF` / `getenv` / `Select(` / `Muls<int32_t>` / `Duplicate<int64_t>` / `And<uint8_t>` / `And<int32_t>` / `Add<int32_t>` / `CAST_FLOOR` | 文本计数与父包同；**剥注释后可执行文本 0/0** PASS |
| `(float)(unsigned…)` 强转 | 0/0 PASS |
| `noinline` / `SyncAll` | **5/5**、**8/8** 不变 PASS |
| 新臂 `PIPE_ALL` | 0（未新增）PASS |
| 旧链保留 | `Muls(tB, tB, -1.0e30f` 计数 2/2 PASS；fallback 文本与父包块体逐行同（只差包裹的 `}` 缩进）PASS |

---

## §7 本地门禁 `build/v2217_verify.py`（RESULT: PASS，103 PASS / 0 FAIL）

不是 shim 语义：P2/P3 把**源文件里的原文**用锚点 + 括号配对抠出来，`g++ 15.2.0 -O2 -std=c++17` 编译后**真执行**，
`new` / `v2202 old` 两个函数各跑一遍，逐 lane 比**掩码 bit**（`<= r2`）与 dB 位型。

- **P1 代数**：313×313 对 `(p,q)`，0 失配。
- **P2 全网格**：**211 120 例，failed = 0**，标量写 **234 075** 次。网格 =
  `pcap ∈ {4096,2048}` × `al ∈ {64,128,192,256,320,384,448,512,576,640,704,832,960,1024,1728}`（按 `nmax/pcap` 过滤）
  × `nb ∈ {1,2,3,4,5,8,12,16}`（`nb*as <= pcap`）× 13 个 `real`（含 **0**、1、2、3、7、63、64、65、`al-1`、`al`、`al/2`、460、504、随机）
  × 哨兵尾 2 类（`-1` / `-12345`）× 7 类 `qi`（池内随机、池外随机、`pool[0]`、`pool[real-1]`、**0**、`real-1`、65535）
  × 8 类 `r2`（`0, 0.01, 0.25, 4, 1e28, 1e29, 1e30, +inf`）× 4 类 dB 初值（小 / 1e30 / inf / 0）。
  断言：① 掩码逐 bit 同；② 标量写次数 = 池中命中的查询数；③ 命中 lane 的值恰为 `3.0e38f`、非命中 lane 与旧链**位同**；
  ④ 改动 lane 数 = 命中数；⑤ `r2 >= 1e29` 时 **dB 全体位同**且写 0 次。
- **边界覆盖**（每类都 > 0）：`r2>=1e29` **79 170**、`real==0` **16 240**、`nb==16` **8 736**、
  `al>=1024` **10 192**、`qi` 不在池 **187 616**、`qi==0` **114 192**、`qi==pool[real-1]` **106 368**、`qi==pool[0]` **107 240**。
- **P3 负对照**（6 个变异体全部被 P2 抓住，编译均通过）：
  | 变异 | 抓到的失败例数 |
  |---|---|
  | 二分比较反号 `pv < qf` → `pv > qf` | 90 145 |
  | `hi = real - 1` → `real - 2`（漏尾元素） | 66 480 |
  | `lo = 0` → `lo = 1`（漏 `pool[0]`） | 67 025 |
  | 毒化 lane 0 而非搜索到的 lane | 83 705 |
  | 毒化值 `3e38` → `1e-30` | 101 250 |
  | 闸门 `1e29` → `1e40`（把 fallback 也走新路） | 40 500 |
- **P4 同步/可见性**：V_S 对在首次写前、S_V 对在末次写后且都在 `CompareScalar` 前；各恰好 1 对；
  写点恰好 1 处；`pLane[ts] >= 0` 守卫在；`hi = real - 1` 在；`u.qif` DMA+PIPE_ALL 在块前；
  `RadiusSortPoolG` 尾 `PIPE_ALL` 在；排序调用在块前；新臂 7 个向量符号 0 命中。
- **P5 UB**：见 §5 末。
- **P6 halo / 合同**：`haloG` 只被赋 `false`、`useHalo` 纯别名、`spOK` 门原文在、外层 `real>0` 门在、
  `real` 声明在作用域、`qif` 载荷是非负查询号（无 `qi == -1` 合同洞）。

### `_suite_vec.py` 29 用例：本机不可用（与父包同错，不是本包引起）

`python -B build/_suite_vec.py v2217-c4c5-ignlane` 在 TU `_B` 上编译失败：`'MrgSort' / 'MrgSortSrcList' / 'Sort32'
was not declared`。原因在冻结的 `build/research/2dtile/shim2dt.h`：`Sort32`、`MrgSort`、`MrgSortSrcList`
出现次数**均为 0**。同一脚本对父包 **`v2202-c5-cidfold` 报完全相同的错**（同一个 stub 缺口）⇒
该门在本环境对 v2202 血统的所有包都跑不了，**不能作为本包的正/负证据**；本包的语义证据以 P2 的
211 120 例逐 lane 掩码对拍为准（它直接编译执行改动块，强于整套件对这段逻辑的覆盖）。修 stub 属于冻结区，未动。

---

## §8 预登记判据（发炮前先写死，防事后找理由）

1. **硬门（不满足就废）**：判题机 8/8 Pass（编译 + 数值）。本改动只改等价式，任何 1 格 WA/RE 都直接判负，不许解释。
2. **性能预期**：只可能影响 `a.ignSame == true` 的用例（c4/c5 的命名即指这条线）；其余用例逐字节同代码，
   µs 应落在窗口噪声内。预期方向 = **同格不慢、命中越密越快**；`[UNVERIFIED]`（无判题机，未测）。
3. **反证条件（任一成立 ⇒ 报负结果并回滚）**：
   - 任 1 格 µs 比同夜重交的 `v2202` 慢出噪声（c1/c7/c8 > 0.05 µs，c2 > 0.18 µs，c3/c4/c5/c6 记相对 % 且 > 0.5%）；
   - 均分（`build/_read_shot.py` 当场那套 `tbest` 复算）比同夜 `v2202` **低**，或增益 `<= +0.5`（AGENTS §0.6 发炮判据）；
   - `nb` 上界被未来基线改大而 `pLane[16]` 未同步（用 `p0b_nb_bound` 复核，FAIL 即回滚）。
4. **不许借的读数**：`v2167` 的本地 PASS 只证明机制在 `v2136` 上对；本包在 `v2202` 上的对拍是 P2 的 211 120 例。
   `v2167` 的任何「预期收益」数字都不是本包的实测，本包无平台读数。
