# µs 四格（c1/c2/c7/c8）真实执行路径 + 地板定价 + 工程计划

基线：`ops/radius/v2564-nettabcap`（kernel md5 `4E90E5C9A4B6AF032A6493B93B0ECCAD`、363 466 B、5822 行；host md5 `B1388428C26C362B432E9D82A2A81A3F`）。
判题读数（同窗口）：c1 6.693 / c2 6.867 / c7 7.217 / c8 7.187；tbest 5.047 / 4.367 / 5.150 / 4.390。
本文只读代码 + 已有判题读数。标 `[REAL]` = 判题机读到的；`[DERIVED]` = 由读数反解；`[MODEL]` = 只有模型；`[PREP]` = 本地 shim 计数（`build/floors4`）。
行号一律指 `ops/radius/v2564-nettabcap/op_kernel/radius.cpp`（除注明 host）。

---

## §0 结论先行（五条）

1. **四格的真实入口是同一段代码**（L6130–6378）：6 条 8 B tiling 读 → `fastOK` → 2 次 32 位整除定 `q0/q1` → 造 `RadiusCoreArgs` → 直调 `RadiusSmallDirect`，**从不进 `Process()`**。
   c1/c7/c8 全部命中；**c2 在此处就被判据挡住**（`a.seg && a.bx>1 && !segA`，L2340），退回 `Process` → `RadiusRunSegVecF32` → 逐批 `RadiusGridScan`。
2. **c2 的“薄路径化”是死路**：c2 现在整格 6.867，机身（entry）≈5.40，**厚路径体只占 ≈1.46 µs**（每核 1 条查询）；把 c2 塞进薄路径的下限 =
   5.40 + prep 0.78 + 体 0.35 + 旋转/回填 ≥0.31 ≈ **6.84**，与现状打平。这解释了 `v2030` 的 `uniWin` 为什么“没兑现”且 `v2031` 直接撤掉（`ops/radius/v2031-big-leap/NOTES.md` L49：uniWin 在 c2 上**没有命中** ⇒ c2 的 `by>1`，且放宽本身在 c1/c7/c8 上 +0.17…+0.47 `[REAL]`）。
3. **c8 是唯一还有 ≥0.5 µs 体可砍的格**：floor = t0(19) 5.05 + prep 1.423 = 6.47，实测 7.187 ⇒ 体 0.72；而 prep 比 c1 多 0.49 µs，全部可点名（14 条标量投毒 `SetValue`、1 道 `PIPE_ALL`、4 条掩码 `Duplicate`、2 条 3540 lane 的 `GatherMask` 解交错、6144 bit 掩码容量、`bigB` 换基址）。
4. **自律纠正（我自己先猜错、后被本地门禁否掉的一条）**：我一度认为 `DD==3` 时 `bigB` 会让 `d2`（基址 `oC2`）压掉 z 平面 `c2`（`[DERIVED]` 链：L2431 `c2→oC2`、L2650 `d2→oC2`、L2700 先写 `d2`、L2710 后读 `c2`）。
   **它不成立**：`bigB` 的整块被 `if constexpr ((DD == 2) && FP16)`（**L2639**）包住 ⇒ `DD==3` 编译期就被摘掉，c1/c7/c2 永远不走加宽批。
   实证：`--only=n2048 --bns=8`（`as==2048`、`nq==10` ⇒ 若无非 constexpr 门就必进 `bigB`）14/14 PASS，含 `sp-n2048-m75-d3k32`。
   ⇒ 记录在此，防止后来者重复怀疑；顺带确认 **本地 shim 是共享 UB 的（`build/research/2dtile/shim2dt.h` L110 `g_vec_ub + addr`）⇒ 别名类 bug 本地能抓**（与 AGENTS §4(d) 的"shim 无排序模型"不是一回事）。
5. **地板结构**：四格的墙是 `t0(bn) + prep`。c1 5.67 / c2 5.83 / c7 5.81 / c8 6.47（`[PREP]`+`[DERIVED]`）。四格 tbest 全在 5.05–5.15 ⇒ **这套机身下四格到不了 1.00×**，
   但仍有 `tbest − floor` 之外的结构余量：c1 +0.57 / c2 +0.44 / c7 +0.96 / c8 +0.47（体）；而体在 c1/c7 上**已经贴 lane 价**，只剩 c8、c2 两个非 lane 价项。

---

## §1 四格的真实执行路径（逐格，带行号）

### §1.1 公共前缀：内核入口（L6130–6378，所有 µs 格都走）

| 步 | 行 | 动作 | 价 |
|---|---|---|---|
| 1 | L6130-6160 | 12 条 `static_assert(__builtin_offsetof…)`（纯编译期） | 0 |
| 2 | L6161-6229 | 读 tiling：`if (tiling & 7)` → 12×4 B `tg[i]`；否则 6×8 B `tg8[i]` 拆包（v2541） | 6 次 GM 标量读 = 6×73 cycle `[REAL 律]` |
| 3 | L6248-6249 | `qa` = 1/2/4（由 `fk&3`），`kpad0=(fk+7)&~7` | 标量 |
| 4 | L6261-6267 | `fastOK`：`(tvBx>=1)&&(tvSpin==0)&&(tvM<=1048575)&&(tvN∈[64,2048])&&(tvK∈[1,64])&&(tvD∈{2,3})&&(tvR>0)&&(tvR2<=FLT_MAX)&&(out&63)==0&&(x&31)==0` | 10 个 fp32 谓词 + 2 个位测试 |
| 5 | L6286-6287 | `q0=(fm32*bd32)/bn32`、`q1=(fm32*(bd32+1))/bn32`（32 位整除，`RadiusDivT<true>` L5937-5942） | 2 次软件整除 |
| 6 | L6290-6315 | `kAli` → 对齐到 `qa` + `maxNq` + 拒绝条件 `(ze&3)!=0 || maxNq*kpad0>1024` | 标量 |
| 7 | L6317-6334 | 造 `RadiusCoreArgs fa`（`fa.seg=(tvBx>1||tvBy>1)`、`fa.o1=fa.o0+ze`、18 个字段） | 标量、栈上 |
| 8 | L6336-6345 | `if (okEnt && (kAli \|\| (nq<=16 && nq*fk<=1024))) return RadiusSmallDirect<3\|2,true\|false>(fa,q0,q1,0,ze,0,ze,true)` | 一次调用 |
| 9 | L6347+ | 否则回落 `RadiusTilingData` + `op.Init/SetTiling/Process` | c2 走这条 |

**入口价（`[REAL]`，逐发反解，见 §3.3）**：3.860（平台+发射，B=20）→ 4.547（+48 B tiling 读，+0.687）→ 5.403（+`fastOK`+fp32 谓词+2 整除+`qa`+args+调用，+0.856）→ v2564 6.693（+体 1.29）。
v2564 的 6×8 B 读把 12×4 B 的 0.687 压到 ≈0.45 `[MODEL]`。

### §1.2 c1（fp32 · D=3 · m=75 · k=32 · bx=by=1 · `!wide_axis`）

`cap`：host L179-182 `block_dim=num_cores_aiv` → L222 `cap = wide_axis?bd:20` → L238-241 `bstar` → **L251 `if (!wide_axis && bx<=1 && by<=1 && m∈[64,128) && cap>12) cap=12`** → L252-254 `block_dim=min(bd,cap)=12`。
⇒ bn=12、nq=6/7、`kk8==kk`、`nq<=16` ⇒ 入口第 8 步命中，进 `RadiusSmallDirect<3,false>`。

体内（L2311–3056）：
1. L2331 `gate322`（fp32/D2/k<64 才 false，c1 是 D3 ⇒ 与 c1 无关）；L2337 `segA=false`；L2340 判据 `!a.seg ⇒ 通过`。
2. L2345-2354 `kk8/tot8`；L2355-2364 `fastW` + p0/p1 的 32 B 对齐（c1 恒过）。
3. L2416-2421 UB 静态断言（`uEnd=166016 ≤ 188 KB`、`uEnd2=166784`）。
4. L2453-2469 点数据 DMA（`n*DD` lane）+ L2471-2474 y 的批 DMA（`YN=384`）。
5. **造表** L2509-2545：8 条 `SetValue` 种子 + `for (sp=8; sp<nvu; sp<<=1) Adds(ixf[sp],ixf,sp,c8)`（c1: as=512 ⇒ `[PREP]` 6 轮）+ DD==3 时 1 条 `Cast` 出整型字节偏移表 `ixs`（v2561 的“单表”，省 6 条 `Adds`+8 条 `SetValue`）。
6. L2517-2521 DD==2 才有的两条 4096 bit 掩码 `Duplicate`（c1 无）。
7. L2547-2597 解交错：DD==3 走 3 条 `Gather`（`Gather(c0,raw,ix,0,nvu)` / `4` / `8`）+ 毒尾 `Duplicate`；DD==2 走 2 条 `GatherMask`。
8. L2621 `Tb0=min(4,4096/as)`；L2640-2646 `T3=min(4,6144/as)`，**bigB = `ceil(nq/T3)<ceil(nq/Tb0)`**；L2648-2651 换基址（`d2→oC2`、`tt→oRAW`、掩码→`oMKB`）。
9. 批循环 L2668-2900：读 y（`rawY.GetValue`，fp32 走 `MTE2_S`）→ `Adds(d2,c0,-yy0,al)` → `Mul` → `Adds(tt,c1,-yy1,al)` → `Mul` → `Add`（D3 再一轮 `tt←c2-yy2`）→ `CompareScalar`（`batchMask` 时按 4096/6144 bit 分块）→ `GatherMask`（每查询一次，压到 `cS`）→ `Muls(cS,tmpf,invTab,kk8)`。
10. L2927-2945 **魔数链**：`Duplicate(qv,qs0+1,kk8)` + 倍长 `Adds`（`sp<<=1`）+ 每轮 `PipeBarrier<PIPE_V>`（v2541 的 site③）。
11. L2947-2956 `Cast(o1i,cS)` → `Mins(ft,cS,0)`/`+1`/`Mul(ft,ft,qv)`/`-1`/`Cast(o0i,ft)`（每步夹 `PipeBarrier<PIPE_V>`）。
12. L2964-2984 `kk8==kk` 快尾：2 条 `Cast` + `V_MTE3` + 2 条 `DataCopyPad`（`out`/`out1` 各 32×8 B）+ `MTE3_V` → return。
13. L3054 `PipeBarrier<PIPE_ALL>`（只在通用尾）。

⇒ **c1 = 入口 5.40 + 体 1.29**。体 ≈ 7 查询 × 0.15 µs = 6 条算术(512 lane)/查询 + 1 `GatherMask` + 魔数链/批：`[DERIVED]` 0.0163 cycle/lane × 6 × 512 ≈ 50 cycle/查询 + 6×~34 flat ⇒ 已贴 lane 价。

### §1.3 c7（fp16 · D=3 · m≈77 · k<64）

与 c1 同路（`<3,true>`）。差别只有三处：L2549-2552 `Cast(raw,rawH,al*DD)`（fp16→fp32，1088/1536 lane）、L2553-2557 y 的 `Cast`、尾段 `PIPE_ALL`+6 条 `SetValue`。
`[PREP]` `cast3`、`bar12`（c1 `bar8`）⇒ +4 道屏障 +2 条 Cast ≈ 0.15 µs。c7 比 c1 只慢 0.52 µs（7.217 vs 6.693），其中 0.15 是 Cast 类，其余是 **`t/tbest` 口径的窗口**。

### §1.4 c8（fp16 · D=2 · bx=1 · by>1 · n≈1770 · m∈[64,128)）

入口：`fastOK` 过；L2340 `a.bx==1 ⇒ 通过`；`4 \| m·k` 时 `kAli/qa` 也过 ⇒ 进 `<2,true>`。**这一步是否成立取决于 `m·k % 4`**（`[PREP]`：`m=76,k=37` 时 `ze=2812` ⇒ thin；`m=75` ⇒ `2775%4=3` ⇒ 退 `GridScan`）。两条本地轨迹都测过：thin prep 1.423 / thick 0.976（`build/floors4/REPORT.md`）。
⇒ **c8 的真实路径有两支，判题机的 `m·k` 未知**；但 `[REAL]` `v2548`（`build/c3hunt` 血统）与 `v2564` 的 c8 = 7.187 与 floors4 的 thin 预测（floor 6.47）更接近 thick 的 floor（6.03）+体，**两支都在 6.9–7.2 量级**，无法靠读数分离。

体内（DD==2 分支，L2517-2597 + L2732-2760）：
- `as=1792`（n=1770）、`Tb0=min(4,4096/1792)=2`、`T3=min(4,6144/1792)=3`；`nq=4…7` 时 `ceil(nq/3)<ceil(nq/2)` ⇒ **bigB 真**（`nq=4` 不触发、`nq≥5` 触发）。
- prep 里的非 c1 项：L2519-2520 两条 `Duplicate(pmsk,0x5555…/0xAAAA…,128)`（4096 bit ×2）；L2565-2569 两条 `GatherMask` 解交错，**各扫 `nvu*DD=3540` lane**；L2572-2583 垃圾段投毒（≤14 条 `SetValue` + 1 道 `PIPE_ALL` + 2 条 `Duplicate`）。
- 体里：`batchMask` 用 6144 bit 容量（L2732），`q2c=bigB` 让 `GatherMask` 直接落发布行（L2805）并逐查询 `Duplicate(cS,-1,kk8)`（L2789 的 `else`）；魔数链与 c1 同形。
⇒ `[PREP]` c8 thin：vec14 / bar14 / set20 / dup4 / gmsk2 / cast2 / dcm3560（c1 n448: vec6 / bar8 / set8 / cast1 / dcm1362）⇒ **多出的 8 条向量 op + 12 条 SetValue + 2 条 Dup + 6 道屏障 ≈ 0.66–0.9 µs**，与实测差价（prep +0.49、体 +0.23）同量级。

### §1.5 c2（fp32 · D=2 · bx>1 · by>1 · m 未知 · k≤32 · `k&7!=0`）

1. 入口 `fastOK` **通过**（n≤2048、k∈[1,64]、D2、`out` 对齐）。
2. L2340 判据：`!((!a.seg)||(a.bx==1)||segA)` ⇒ `a.seg=true ∧ bx>1 ∧ segA=false` ⇒ **return false**。
3. 回落 L6347 → `RadiusTilingData` + `Process`（L5981）→ `SetTiling`（L5955-5973：`args_.seg=(bx>1)||(by>1)`、`gate322`、`probe=!gate322`、`bhead=gate322`、`qblk`）→ `RadiusRunSegs<2,…>`（L6123-6125）→ `RadiusRunRange`（L3631）。
4. `RadiusRunRange`：L3635-3637 `if constexpr (SMALL_US) { if (RadiusSmallDirect(...)) return; }` **再被判据挡一次**；L3641 `RadiusQueryCells`（`bx==1 && by==1` 才进，c2 不进）；L3646 `RadiusUbDirect`（`k<=32`… 门在 L3609 附近）；L3648 `seg && bx>1 && n>=256` ⇒ **`RadiusRunSegVec`**。
5. `RadiusRunSegVecF32`（L2268）→ 逐批 `RadiusGridScan`（L2286 → 函数体 L819）。若某批退到标量则 L3689 `RadiusScanQuery`（窗口 = `[px[b],n) ++ [0,px[b])`，L3694-3706）。
6. c2 的语义支：`gate322 = (bx>1||by>1) && (fp16||k>=64||d>=3)`，c2 = fp32/D2/k<64 ⇒ **false** ⇒ `probe=false ∧ bhead=false` ⇒ 标量支 `p0=[xb,n)`、`p1=[0,xb)`（`xb=a.px[b]`）——**不是** `[0,n)` 全扫，也**不是** probe 的三区序。这与 `build/audit202b/harness.cpp:218` 与 `tools/radius_ref.py` 的 `window=suffix` 口径一致。

---

## §2 血统逐包唯一变量（v2401 → v2564）

| 包 | 唯一变量 | 对 µs 四格 |
|---|---|---|
| v2401-c3grid | `RadiusGridScan` 的 c3 分块形态 | 无（c3 专用） |
| v2495-c3pack | fp16 `DD==2 ∧ !seg ∧ !ignSame` 的半打包预筛 + 逐点到捷表 | c8 被 `segGate`/门排除 ⇒ 无 |
| v2531-nodispatch | 删 `Process()` 里的 `RadiusGlobalCSR` 派发块（四个特化永不被 8 格选中） | 无（`ubEnd` 不变、workspace 0） |
| v2541-c1forge | ①6×8 B tiling 拆包 ②`fastOK` 前移 ③魔数链 `PiPeBarrier` 重排 | c1/c7/c8 入口 −0.24 `[MODEL]` |
| v2548-c8forge | `Tb` 放宽到 `min(4,6144/as)` + `q2c` 直压发布行（**仅 DD==2**） | c8（bigB）；`if constexpr ((DD==2)&&FP16)`（L2639）⇒ 只可能影响 c8 |
| v2552-us4all | 四条微改合并（`RadiusSmallDirect` 内） | c1/c7/c8 体 |
| v2556-us4bd12 | host：`!wide && bx<=1 && by<=1 && m∈[64,128) ⇒ cap=12`（无门） | c1 −3.8 % / c7 −1.2 % / **c8 +31 %** `[REAL]` |
| v2557-us4comb | 同一条**去掉** `bx/by` 门 | c8 9.380 ⇒ 门必须留 |
| v2558-c3route | c3 路由 | 无 |
| v2560-capon | 合并 cap 规则 + 其它 host | — |
| v2561-nettab | 单表（`ixf` 存 `j*st`）+ 5 处 `RadiusSmallDirect` 内改动 | 8/8 Pass，c8 6.873 `[REAL]`（同窗口最好） |
| v2564-nettabcap | v2561 + host `cap=12` 门（v2557 的带门版） | 现基线 |

⇒ **µs 四格里真正被改动的只有三处**：入口的 tiling 读/`fastOK` 位置（v2541）、`cap` 规则（v2556/2564）、`RadiusSmallDirect` 体（v2552/v2561）。

---

## §3 三个问题

### §3.1 (a) c2 为什么被 `RadiusSmallDirect` 拒；薄 seg 路能不能用；能省多少

**为什么拒**：单点 `const bool segA = false`（L2337，v2323 设）让 L2340 的 `(!a.seg)` 成为唯一放行 `seg` 的通道，而 c2 的 `bx>1` ⇒ `a.seg=true`。`v2136` 试过 `segA=true`（三区序 + 逐命中标量置换，代码至今还在 L2855-2918 死着），判题 **c2 全部 ≥7.10 µs**（`[REAL]`，21 发），比 `segA=false` 的 6.60–7.07 更慢 ⇒ v2323 关掉。
`v2030` 又试过**语义更窄**的放宽 `by==1 ∧ px[0]==0`（`uniWin`），判题 `[REAL]` 显示**在 c2 上没命中** ⇒ **c2 的 `by>1`**（`ops/radius/v2031-big-leap/NOTES.md` L49），且放宽本身在 c1/c7/c8 上 +0.17…+0.47 ⇒ v2031 撤销。

**薄 seg 路要什么才“对”**：`gate322=false` 时任一批的窗口是 `[xb,n) ++ [0,xb)`（`xb=px[b]`，b 随查询变）。要让向量体正确，必须把**压实后的命中表按 `nA`（第一个 `j≥xb` 的下标）旋转**；三种可行形态与价：

| 形态 | 每查询代价 | 说明 |
|---|---|---|
| A 逐命中标量置换（现有 L2894-2914） | ≤32 条 `SetValue` + 2 次二分 ≈ 280 cycle = 0.21 µs | 就是 v2136 实测 +0.45~0.65 µs 那一版 |
| B 两条 `GatherMask`（掩码先按 `j>=xb` 切成 A/B 两段再拼接） | 2×`And`(64 字) + 2×`GatherMask`(n lane) + 1 次 V→S 取 A 的长度 ≈ 250 cycle | 与“每查询一次 V→S”正面冲突 |
| C 逐核把点数组旋转一次（`xb` 在本核内单值时才成立） | 4 条 n-lane 向量 op ≈ 424 cycle（一次性）+ 末尾 `j=(p+xb) mod n` 4 条 op | **只有核内 `nq==1` 或全部查询同批时才合法** |

**能省多少（`[DERIVED]`，用 v2564 的 c2 自身读数反解）**：c2 = 6.867；入口（同形 bn=20）= 5.403 `[REAL]` ⇒ **厚路径体 = 1.46 µs**（这说明 c2 每核 **1 条查询**、`m ≈ 20`：`42` 条查询 × 逐查询 V→S ≈ 1240 cycle 会值 24 µs，与 6.87 不可能相容）。薄路径的体 = `prep 0.78` + 1 查询 0.35 + 形态 C 0.31 = **1.44**。
⇒ **净收益 ≈ 0.02 µs**。结论：**c2 的薄路径化不值得做**（这也解释了为什么 `uniWin`/`segA` 两代都在这条路上白花钱）。c2 真正的 0.44 µs 余量在 `RadiusGridScan` 的“每查询一次 V→S”上，而那是全项目已知的共因（AGENTS §0.1 末条），不是 µs 格能单独解决的。

### §3.2 (b) c8 进哪一支、为什么比 c1 慢、blockDim 各是多少

**进哪一支**：`a.bx==1` ⇒ 直接过 L2340；是否真进 `<2,true>` 取决于入口第 6 步的 `kAli` 判据 `maxNq*kpad0<=1024 && (ze&3)==0`，其中 `ze=m*k`。`[PREP]` 对 `m=76,k=37`（ze=2812，4|2812）⇒ thin；`m=75,k=37`（2775%4=3）⇒ 退 `RadiusRunRange` 的 `(!seg||bx==1) && n>=256` ⇒ `RadiusGridScan<,true>`（L3660-3668）。**判题机的 `m(c8)` 未知 ⇒ 两支都活**；两支的 floor 分别是 6.47（thin）/6.03（thick），实测 7.187 ⇒ 体 0.72/1.16。
即便走 thick，c8 也不是坏消息：`[PREP]` thick 的 prep 只有 0.976（比 thin 少 0.45），只是体从 0.47 涨到 1.16（逐查询 V→S）。

**为什么比 c1 慢（+0.494 µs，分解 `[PREP]`+推算）**：
| 项 | 行 | 价 |
|---|---|---|
| fp16 全量 `Cast(raw)` + y `Cast` | L2549-2557 | 2 条 Cast × (73+3540×0.0163) ≈ 0.19 µs |
| 两条 4096 bit 掩码 `Duplicate` | L2519-2520 | 2×(73+4096×…) ≈ 0.11 |
| 两条 `GatherMask` 解交错（3540 lane each） | L2565-2569 | 2×(73+58) ≈ 0.09 |
| 垃圾段投毒：≤14 条 `SetValue` + 1 `PIPE_ALL` + 2 `Duplicate` | L2572-2583 | 14×7.4 + 73 + 2×73 ≈ 0.21 |
| `batchMask` 6144 bit 容量下的分块 `CompareScalar` | L2732-2760 | +1 块 ≈ 0.05 |
| `q2c` ⇒ 逐查询 `Duplicate(cS,-1,kk8)` | L2789-2798 | nq×73 ≈ 0.1–0.2 |
| 18 个 c8 专属常量 | — | 0 |
⇒ 0.7–0.9 µs，与实测 +0.49（prep）+0.23（体）吻合。

**blockDim 逐格**（`[REAL]` 由 host 规则 + 判题读数）：c1 **12**、c7 **12**、c2 **19/20**（`bstar`，被 `bx>1` 排除 cap-12 规则）、c8 **19**（被 `by>1` 排除）。
`bstar` 对 m=75 ⇒ 19、m=77 ⇒ 19、m∈[64,128) ⇒ `ceil(m/ceil(m/20))` ∈ [16,20]。
**B 已定死**：用两点消元反解 `t(B)=t0(B)+P+c·batches`：v2556（B=12，batches 3）− v2552（B=19，batches 2）= −0.263 µs，而 `t0(19)−t0(12)` = 7×0.044 = 0.31 ⇒ **每批只值 0.023–0.047 µs**；最优 B ⇒ `sqrt(S/0.1)` 给 ≈11，而 B=12 已在最优点 ±1 ⇒ **B 不再扫**（B=15 的预测净 +0.08，B=8 的预测 +0.3）。

### §3.3 (c) `RadiusSmallDirect` 全指令轨迹 + 3.860→4.547→5.403→6.693 的账

轨迹见 §1.2 的 13 步。**入口四段账（`[REAL]`，都是判题读数，逐发反解；B=20 基线）**：

| 段 | 到达读数 | Δ | 机制定价 |
|---|---|---|---|
| 平台 + 发射（空核 `Process` 即 return） | 3.860 | — | `t0(20)`；`[REAL]` v2511 口径 |
| + 12×4 B tiling 读（48 B） | 4.547 | **+0.687** | 12×73 = 876 cycle = 0.64 µs `[DERIVED]` ⇒ 与 0.687 同量级；**每块 146 cycle 的“同地址冲突”来自 12–20 核读同一 64 B line**（官方原文：多核同时访问相同地址会冲突，见 AGENTS §4(e)） |
| + `fastOK` 10 谓词 + 2 次 32 位整除 + `qa` 对齐 + `RadiusCoreArgs` + 调用 | 5.403 | **+0.856** | 整除 2×~50 cycle + args 18 次栈写 + `kAli` 分支；整除是主体 `[MODEL]` |
| + 体（造表/解交错/批循环/魔数链/2 条 `DataCopyPad`） | 6.693 | **+1.29** | `[PREP]` vec6+bar8+cast1+set8+gath3+dcm1362 ⇒ 0.93 prep + 0.36 批/尾 |

**“entry→SmallDirect 之前就 +1.54 µs”的定性**：v2564 已经把 tiling 读从 12×4 B 改成 6×8 B（−0.24 `[MODEL]`），剩下的 1.30 µs 里：
① **6 次 GM 标量读 = 0.32 µs/核**（价格律，改不动：字段全要）；
② **同地址冲突**：12 核读同一 line，官方点名；唯一合法修法是让每核读**自己的** 64 B line（见 §4-P2）；
③ **2 次 32 位整除**：可被 host 预算表替掉（§4-P2）；
④ `RadiusCoreArgs`（18 字段）在栈上，`[MODEL]` 免费。
**“体 +1.29”的定性**：`[PREP]` 的 908 cycle 结构地板（造表 665 = 52 %、解交错 243 = 19 %、3 事件 144、2 `DataCopy` 146、`Cast` 73）已经把 71 % 的 prep 解释完 ⇒ **body 只剩 lane 价**（`[DERIVED]` 6 条算术 × 512 lane × 0.0163 = 50 cycle/查询 + flat ⇒ ≈0.15 µs/查询，实测正是这个数）。

**“消除每查询 V→S / 把查询铺进向量宽度”**：在 c1/c7 上**已经不存在 V→S**（薄路径全程无 V→S，`GatherMask` 的 `rsvd` 只用于判空）；**查询维无法铺进 lane**（lane = 点，铺查询就必须重排点或重排结果，见 §3.1 的 B/C 两形态，价 ≥0.25 µs/查询）。
**“Lower blockDim 8/10/12”**：12 已是实测最优（§3.2 结论）；8 的 `[DERIVED]` 净 +0.3（多 3 条查询 × 0.15 换 `t0` −0.18）；10/11 在 `[DERIVED]` 上等价于 12（`ceil(75/10)=8`、`ceil(75/11)=7` ⇒ 反升）。

---

## §4 工程计划（按“预期均分增益 / 风险”排序）

### P1（已撤销）原拟"堵 DD==3 的 bigB 别名洞"
见 §0-4 的自律纠正：`bigB` 被 `if constexpr ((DD == 2) && FP16)`（L2639）钉死，该洞不存在。**本项不作动作**。
唯一残留建议：把那三行注释（L2622-2637）里"c8 = … 每核 nq==3"的模型口径改成"nq 未知（m(c8) 未测）"，避免下一个人再据它推 c8 的批结构。

### P2 ★★ 入口：host 预算 `q0/q1` 表（四格共享，−0.07~−0.15 µs/格）
**改动**：`radius_tiling.h` 末尾加 `uint32_t q0tab[64]; uint32_t q1tab[64];`（+512 B，tiling 仍 <1 KB）；host 在 `SetBlockDim` 之后按**同一式子**填 `q0tab[i]=(m*i)/bd`、`q1tab[i]=(m*(i+1))/bd`；kernel 入口 L6286-6287 换成
`q0 = *(volatile __gm__ uint32_t*)(tiling + OFF_Q0 + (bid<<3))`、`q1 = …+4`（**每核读不同 8 B ⇒ 顺带消掉“同地址冲突”**），删 `RadiusDivT<true>` 的两次调用。
**收益**：−2 次 32 位整除（~100 cycle = 0.073 µs）+ 冲突项（`[MODEL]` 0~0.1 µs）⇒ **四格各 −0.07~−0.15 ⇒ 均分 +0.05~+0.10**（小，但零语义风险）。
**安全**：host/kernel 同一式子 + `bd<=64` 的静态断言；`bid` 越界不可能（`bid<GetBlockNum()<=bd`）；`q0tab` 只被本核读，无同步。
**验收**：`run_suite 34/34`（bn=1）、`uslean32 --bns=1,8,20,40`（102/102，覆盖 `Σnq==m` 校验）、`us4verify 25/25`。

### P3 ★★ c8：把 prep 的 0.49 µs 差价逐项砍（唯一 ≥0.5 µs 的“体”项）
按价排序（全部 `[PREP]` 计数 + L 行）：
1. **垃圾段投毒**（L2572-2583）：≤14 条 `SetValue` + 1 道 `PIPE_ALL` = 0.21 µs。
   改法：把“逐 lane 投毒”换成**掩码后置屏蔽**——`CompareScalar` 之后对掩码尾部那一字做一次带常量 `Ands`/`And`（`mk8` 末字 = `(1<<(nvu&31))-1`，一次标量 `SetValue` + 一次向量 `And`），删掉 `SetValue` 循环与那道 `PIPE_ALL`。**语义更强**（垃圾 lane 根本不会进掩码）。
2. **两条 4096 bit 掩码 `Duplicate`**（L2519-2520）：0.11 µs。改法：`pmsk` 是**常量图案**（0x5555…/0xAAAA…），可用一条 `Adds<uint32_t>` 倍长构造或干脆用 DD==2 的“前后各半”真偏移（`Gather(raw,ix,0,nvu)`/`Gather(raw,ix,nvu,nvu)`，即 DD==3 的形态）⇒ **删两条 Duplicate + 两条 GatherMask**（0.09 µs），只剩 2 条 `Gather`。
   ⚠️ 注意 v2561 的注释说 DD==2 “逐字保留父包形态”，说明历史上有人试过又回退——**改前先读 v2546/v2548 NOTES**（可能因为 `raw` 的 lane 布局对 DD==2 是 `[x0..xn)[y0..yn)` 连续，两条 `Gather` 完全等价且更便宜，值得重试）。
3. **`q2c` 逐查询 `Duplicate(cS,-1,kk8)`**（L2789，nq×73 ≈ 0.1–0.2）：改法与 v2541 的宽预填同法——`bigB` 时把 `tmpf` 的宽 `Duplicate` 保留（只多 1 条），发布行改成 `GatherMask` 落到 `tmpf` 再 `Adds/Muls` 一次搬（v2552 之前的形态）。
**预期**：c8 −0.2~−0.4 µs（6.87–7.19 → 6.7–6.9）⇒ **均分 +0.2~+0.4**；风险中（触及 DD==2 主路 ⇒ 必须 c2 也逐格看）。
**验收**：`uslean32 --bns=1,8,20,40`（DD==2 的 18 个 `sp-*` 用例 + `edge-*`）、`run_suite`、`us4verify`；`--only=n1770` 需自造（现有 `Ns` 无 1770）。

### P4 ★ c1/c7：`cap` 与 `Tb` 都不要再动（负结果，写进 NOTES 止损）
- B=12 已最优（§3.2 的消元：每批 0.023–0.047 µs vs 每块 0.044 µs）。
- `Tb` 放宽到 8192 lane（`T4`）对 c1/c7 **结构性无效**：加宽批整块被 `if constexpr ((DD==2)&&FP16)`（L2639）摘掉 ⇒ 这条线只可能作用在 c8 上（c8 deep-dive 见 P3 第 3 条）。
- c7 的 3 条 `Cast` 是 fp16 必需，合并无收益（总 lane 数不变）。

### P5 ★ c2：只做“止损记录”，不投工程
按 §3.1 的定价，薄路径净收益 0.02 µs。若仍要碰 c2，**唯一有意义的方向是 `RadiusGridScan` 的逐查询 V→S**（c2 体 1.46 µs 的主体），而它属于全项目 `q-vs` 线，必须按“每批一次 V→S”立项，不能按格立项。

### P6（禁做/已闭，避免重复投入）
`ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)`（v983 8/8 三次读数 −0.01/+0.07/+0.09，噪声）；`uniWin`/`segA`（§3.1）；FMA（v2517 六读数反向）；`blockDim` 重扫；tiling 走 `DataCopyPad`（v2513 4.547 更慢）；造表换形态（v640/v365/v370/v371 四发 RE）。

---

## §5 本地门禁矩阵（每项都得跑，且要报执行计数）

| 门 | 命令 | 能证什么 | 对 P1/P2/P3 的覆盖 |
|---|---|---|---|
| 语义 34 例 | `python -B build/v2202_suite/run_suite.py <pkg>` | 逐字节对拍（bn=1） | P2 覆盖；**P3 部分**（DD==2 有 `sp-n64/128/200/512/1024/2048-m20/42/75-d2k8`）；P1 已撤 |
| 薄路径矩阵 | `python -B build/uslean2/harness_uslean32.py <pkg> --bns=1,8,20,40` | 34×4 组 `bn` ⇒ 覆盖 `nq`/`cap`/`bigB` 的门 | P2/P3 主门；P1 仍需 bn=8,20 的 D3/n=2048 用例**并靠人读**（shim 无 UB 别名） |
| us4verify 25 | `python -B build/us4verify/run_us4verify.py <pkg>` | `o0/o1` 双写 + 32 B 粒度 | 全 |
| n2048@bn8 实测 | `python -B build/uslean2/harness_uslean32.py <pkg> --bns=8 --only=n2048` | 14/14 PASS（v2564 今日跑过，0.9 s + 12.75 s 编译）⇒ 同时否掉 `bigB` 别名猜想、证明 shim 有 UB 别名模型 | 全 |
| 反证用例 | 自造 `n=1770, m=76, k=37, f16, by=2`（run_suite 的 `Ns` 没有 1770） | c8 的真实形状 | P3 必加 |
| 输出校验 | `uslean32` 里 `Σnq == m` 与逐核 `ok` 计数 | §9-⑳ 要求 | P2 必报 |

---

## §6 一句话给决策

**四格今天的 6.69/6.87/7.22/7.19 里，5.40 是平台+入口、1.3 是贴 lane 价的体。想再往下压，只有三条真路**：
① 入口的 6 次同址 GM 读与 2 次整除（P2，−0.07~−0.15/格，零风险）；
② c8 的 prep 差价（P3，−0.2~−0.4，中风险，唯一 ≥0.5 的体项）；
③ 全项目共因“每查询一次 V→S”（c2 的 1.46 µs 体），要按 `q-vs` 立项而不是按格。
**P1（别名洞）已自查否掉，别再重复怀疑**：`bigB` 只在 `if constexpr ((DD==2)&&FP16)`（L2639）里 ⇒ 只有 c8 能走加宽批。