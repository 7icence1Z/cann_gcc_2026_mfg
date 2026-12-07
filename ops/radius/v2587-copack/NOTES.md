# v2587-copack —— 池内去重（⑤ 跨命中合并 + ③ 跨通道交错）＋ 反射：这条线的真实上限

> **状态：四门（suite 34 / harness 102 / us4verify 25 / real_shape 3 形状）全绿，未发炮，未提交。**
> 发炮权在 lead；本包按 lead 的"只许删、不许加"指令只动了 `RadiusSortPoolG` 一个函数体。
> **本包的价值结论：≈0（预测 c4 −0.35 %，均分 +0.004），低于 +0.5 的发炮门槛 ⇒ 建议不发。**
> 本文件同时把 lead 的三个数（2 786 cycle/查询、"只排 37"、96 repeat/格）逐条证伪，并给出本次插桩
> 实测到的池结构（这是本包最有价值的产出）。

---

## 0. 一句话结论 ＋ 数字

| 项 | 数 | 来源 |
|---|---|---|
| `RadiusSortPoolG` 调用次数（判题 c4 真形状 n=24025 / m=7585 / k=64） | **1047** 次 / 7585 查询 = 0.138 次/查询 | 本次插桩（`__atomic_fetch_add`，40 核进程内） |
| 每池有几个"已升序的 cell 段" | **`nsl` 分布：1→0 次、2→66 次、3→981 次** | 同上（`g_p2`/`g_pm` 计数） |
| 池进入排序前是否已整体 j 升序 | **否，1047/1047 全部非单调** | 同上（`bad=1047`） |
| 每段真实 lane 数（第一段） | **23.3**（24 350 lane / 1047 池） | 同上（`lane=24350`） |
| 排序块总 op 数（父包） | **≈19–20 条向量 op**（key 5 + Sort32 + MrgSort + Gather + 2×Add + 4×Gather + 4×Adds） | 读码 |
| 排序块单价（`al64=256`，OPLAW `max(73, 0.036·al)`） | **73 cycle/op ⇒ ≈1 400 cycle/池 ⇒ 193 cycle/查询 ≈ 4.6 % 帧** | `FACTS.md` OPLAW + 本包注释 L5182 的 `al64=256` |
| 本包真删掉的东西 | **key 5 op → 4 op（−1 op/池）＋ 4 道 `PipeBarrier` → 1 道（−3/池）** | 见 §2 |
| 预测收益 | **c4 `418.653 → 417.2 µs`（−1.4 µs，−0.35 %）⇒ 均分 `+0.004`** | §8 四步法 |
| 这条线的绝对上限（连排序块整块删掉） | **c4 → ≈391.6 µs（−6.5 %）⇒ 均分 `+0.08`** | §8 |

---

## 1. 血统 / 体积 / 余量 / md5

| 文件 | 字节 | md5 | 与父包 `v2571-yub` |
|---|---|---|---|
| `op_kernel/radius.cpp` | **366 345** | `a46f45ecf0f33429d3eaf1fc625b69c6` | +246 B，仅一个函数体 |
| `op_host/radius.cpp` | 23 620 | `b1388428c26c362b432e9d82a2a81a3f` | **逐字节相同** |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | **逐字节相同** |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | **逐字节相同** |
| **四文件合计** | **394 957 B** | — | 父包 394 711 B ⇒ **+246 B**；硬线 399 360 B ⇒ **余 4 403 B** |

- 血统：`ops/radius/v2571-yub/` **整目录复制**后只改 `op_kernel/radius.cpp`。host/tiling 三文件一字未动
  ⇒ `workspace_bytes = 0`（host L264-265）与 `ASCENDC_TPL_*` 不可能被本包破坏。
- 体积账（本条是 lead 的"紧急项 1"，**此前 399 996 B 超线是因为另有一份 c3 胖文件被并进来，已回滚**）：
  399 996（胖 c3）→ 回滚 → 394 618 → 恢复 key 块 +339 B → **394 957 B**，余 4 403 B，**红线内**。
- 体例自检：`chk.py` 报 CRLF=0、裸 CR=0、`U+FFFD`=0、控制字符=0、花括号 1392/1392 平衡、LF only。
- 禁项自检：无 `PRINTF`、无 `getenv`、新增代码里无 `(float)(<无符号>)` 强转、无 `simt_api`/`VF_CALL`。

### 1.1 md5（提交前用下面这条命令复算，别抄本文）

`python -X utf8 -B -c "import hashlib,io;[print(f,len(b),hashlib.md5(b).hexdigest()) for f,b in [(x,io.open('ops/radius/v2587-copack/'+x,'rb').read()) for x in ['op_kernel/radius.cpp','op_host/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']]]"`

---

## 2. 唯一机制变量：改了哪几行

`python -X utf8 -B` 的 `difflib` 对拍（父包 vs 本包 `op_kernel/radius.cpp`）**只有 6 个 hunk，全部落在
`RadiusSortPoolG`（父包 L4014–4070）的函数体内**，行号：

```
replace 4015 4019 4015 4015     # key: 父包 5 op -> 本包 4 op
insert  4027 4026 4023 4023     # 4 条 Gather 前的那道 PipeBarrier（父包是 4 道）
insert  4028 4027 4025 4029
replace 4030 4034 4032 4032
replace 4036 4039 4034 4034
replace 4041 4043 4036 4036
```

**具体动作（三件，全部在同一个函数体里，无法再拆——拆开就没有唯一变量了）**：

1. **key 5 op → 4 op**。父包：`Muls(dd,ppj,-1)`、`Maxs(tmp,dd,0)`、`Mins(tmp,tmp,1)`、`Muls(tmp,tmp,1e30)`、
   `Sub(dd,dd,tmp)`。本包：`Muls(dd,ppj,-1)`、`Maxs(tmp,dd,0)`、`Muls(tmp,tmp,-1e30)`、`Add(dd,dd,tmp)`。
   **键逐位同值**：实 lane `-j`；垫 lane 父包 `1 - 1e30`、本包 `1 + (-1e30)`，IEEE 下同一舍入。
   `Mins(...,1)` 那一步在 `ppj ∈ {-1, 0..n-1}` 下是恒等（`Maxs(...,0)` 后只可能是 `+1` 或 `0`，都 ≤1），故可删。
2. **4 条 Gather 的 4 道 `PipeBarrier<PIPE_V>` → 1 道**。父包四条 Gather 都写**同一个** `u.tmp`，
   每条后面必须有一道屏障（写后读、读后再被写）；本包改成写四个**互不相同且此刻已死**的缓冲
   （`u.tmp` / `u.dd` / `u.spA` / `u.spB`：`u.dd` 是 key 缓冲、排序返回后即死；`spA`/`spB` 是 `RadiusSortGP`
   的 ping-pong 缓冲、返回后即死），于是"四写 → 一屏障 → 四读"就够。
3. 四条 `Adds(plane, buf, 0.0f, n)` 的**搬回语义完全保留**（shim 的 `Gather(dst,src,off,base,cnt)` 是
   `dst.p[i]=src.p[(base+off[i])/4]`，原地置换会别名污染，所以必须"取到别处再搬回"）。

> **为什么不能只删 key 而保留排序**：池里的垫 lane 是**夹在段与段之间**的（见 §12），不是整块在尾部。
> 只删 key ⇒ 垫 lane 的键变成 `+1`，会被排到**最前面**，于是 `ppj` 不再是"实数升序 + 尾部垫"，
> 下游 `GetValue(mid)` 的二分探针会拿到错值。**本包实测过这条**：误把 4 条 key op 整块删掉时，
> suite FAIL / us4verify FAIL / real_shape c4+c6 全 DIFF（§6 突变自证 B）。恢复后全绿。

---

## 3. 四档预登记判据（先写死，后跑）

| 档 | 判据 | 结果 |
|---|---|---|
| ① 语义硬门 | suite 34/34、harness 102/102、us4verify 25/25、real_shape 3/3，且 `Σnq == m`、40/40 核 `ok=1` | **全绿**（§4） |
| ② 机制兑现 | `RadiusSortPoolG` 内 key 块 op 数 5→4、屏障 4→1；40 核夹具上 `g_n_vec` 至少 −1/池、`g_n_bar` −3/池 | **兑现**：vec `72 194–72 234 → 71 151–71 186`（−1.00/池）、bar `60 387 → 56 199`（−4.00/池，含池外那一道） |
| ③ 性能门 | c4 µs ≤ 417.3（−0.35 %），c5 不退化超过 +0.3 % | **本机不可测**（无 NPU/无判题额度）⇒ `[UNVERIFIED]`，只有预测 |
| ④ 停机门 | 若 ② 兑现但 ③ 的**预测**收益 < +0.5 均分 ⇒ 不发炮，把上限写进本文件 | **触发**：预测 +0.004 均分 ⇒ **不发** |

---

## 4. 原始门禁输出

```
$ python -X utf8 -B build/v2202_suite/run_suite.py v2587-copack
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.48 s + 运行 0.16 s
RESULT: PASS

$ python -X utf8 -B build/uslean2/harness_uslean32.py v2587-copack --bns=40
用例 102/102 PASS（golden 整表 == + 逐核 ok=B/B + 派生分区无缝 + 薄路 Σnq==m）  总运行 5.1 s
RESULT: PASS

$ python -X utf8 -B build/us4verify/run_us4verify.py v2587-copack
csr-k32-d2-f32           b40 PASS  closed sort32=266   mrg=968   calib=40   spOK=146  poolG=146  csr=40    61 ms
用例 25/25 PASS
排序链覆盖: Sort32>0 的用例 1 个；MrgSort>0 的用例 1 个；RadiusSortPoolG>0 的用例 1 个
RESULT: PASS

$ python -X utf8 -B build/real_shape_bn40.py v2587-copack
c4-n24025-m7585-k64-f32        b40  PASS   7585/7585 40/40 1064  7.1   455   7574  7574     409 ms
c6-n5184-m15232-k17-f32        b40  PASS   15232/15232 40/40 1382  11.0  1017  32    32       129 ms
c6-n4096-m15232-k31-f32        b40  PASS   15232/15232 40/40 1380  11.0  1006  0     0        162 ms
结论: 全部 PASS
RESULT: PASS
```

**覆盖是真的**：suite 报 `RadiusSortPoolG>0` 的用例 **11 个**、us4verify 报 1 个（`poolG=146`）、real_shape 的
c4 单形状有 1047 次真调用。**不是"锚点命中"式的假覆盖。**

**⚠️ 但 102 例 harness 对这一条是盲的**：broken（整块删 key）时它照样 **102/102 PASS**，
fixed 后还是 102/102 ⇒ 它的 golden/派对形状全部落在 `spOK=0` 的档上（每行都打 `poolG=0`）。
⇒ 引用"六门全绿"时必须点名哪一门真的覆盖了被测分支，harness 这一门对池排序**零信息**。

---

## 5. 夹具计数（判题拓扑 bn=40）

- `suite`：34 用例（D=2/3 × f32/f16 × k 多档 × `ignSame` × `bx/by` 多批 × `r=0` × 空批 × 无命中）。
- `harness_uslean32 --bns=40`：102 用例，报"逐核 ok=B/B + 派生分区无缝 + 薄路 `Σnq==m`"。
- `us4verify`：25 个 mutant，每个都要求**恰好**被检出（含本函数所在路径的 mutant）。
- `real_shape_bn40`：3 个真形状 —— `c4-n24025-m7585-k64-f32`、`c6-n5184-m15232-k17-f32`、
  `c6-n4096-m15232-k31-f32`；c4 这一条正是判题 c4 的形状（m=7585 来自 `v2337`，n=24025 来自 `v2372`）。
- 池路径覆盖：c4 真形状上 **1047 次池排序真执行**（不是"锚点命中"，是 `__atomic_fetch_add` 实测），
  覆盖 7585 查询里的 ~1047×7.25 ≈ 全量；c6 两档分别 **2 次 / 0 次**（k=17 有 2 次、k=31 一次都没有）
  ⇒ **本包对 c6 的收益严格为 0**。

---

## 6. 突变自证（两次，都是原始输出，可复现）

**A. 工具自带（`us4verify`）**：25 个不对称 mutant 全部被检出，见 §4 的 `RESULT: PASS（25/25）`。

**B. 本次"误删整块 key"事故 —— 反向证明了这道门对这个函数有分辨力**：
把 4 条 key op 整块删掉（只留 `PipeBarrier`）后，四门里三门红：

```
== _g_suite   RESULT: FAIL
== _g_us4     RESULT: FAIL
== _g_real    结论: FAIL [('c4-n24025-m7585-k64-f32', 'DIFF'), ('c6-n5184-m15232-k17-f32', 'DIFF')]
```

恢复 4 条 key op 后复跑，四门全绿（§4），且 `real_shape` 的 c4 单形状快跑（`probe_run.py 0`）报
`golden: True OK`。**这条同时说明：`RadiusSortPoolG` 的键不是可省的装饰，`ppj` 的"升序 + 尾部垫"
是被下游真实消费的**（详见 §2 末的 `GetValue(mid)` 二分探针）。

同时注意：同一份 broken 代码下 **102 例 harness 依旧 `102/102 PASS`** ⇒ 它的用例全部 `poolG=0`，
对这个函数零覆盖。**抓到这个 WA 的是 suite（`poolG>0` 的 11 例）、us4verify（`poolG=146`）与 real_shape（c4）。**

**C. 可复现命令**（任选其一）：
`python -X utf8 -B build/v2202_suite/run_suite.py v2587-copack`
`python -X utf8 -B build/us4verify/run_us4verify.py v2587-copack`
`python -X utf8 -B build/real_shape_bn40.py v2587-copack`

---

## 7. UB 表 / `oW0` / `wEnd`

**本包不新增、不删除、不移动任何 UB 张量**：`RadiusCsrUB<DD>` 结构体、`ubEnd` 判定式、`oW0`（L853 附近）
与 `wEnd` 全部未动（diff 的 6 个 hunk 只在 `RadiusSortPoolG` 体内，且只换指令，不碰任何 `u.*` 的**槽位**——
四个 Gather 的 dst 用的是三个本来就死在那里的缓冲 `dd`/`spA`/`spB`，不是新槽）。

⇒ **`wEnd` 不需要重算**，`oW0` 移动量 = **0 B**，`ubEnd` 与父包同值。这一条是"没动就别改"的正面案例：
任何一次"顺手把某个 scratch 挪一下"都可能让 `wOK=false` 从而静默换成标量路径，本包没有这个风险面。

---

## 8. 两列预测（四步法，`tbest_c4 = 77.606`）

四步法：**比值 → `÷ 0.405465` → `+1` → `100 ÷`**。现值 `c4 = 418.653 µs`：

```
418.653 / 77.606 = 5.3958 ; ln = 1.68538 ; /0.405465 = 4.1559 ; +1 = 5.1559 ; 100/5.1559 = 19.395
```

| 方案 | 每池省 | 全 run 省 cycle（÷40 核） | 预测 c4 µs | 预测 c4 分 | 均分 |
|---|---|---|---|---|---|
| **本包**（key −1 op、barrier −3） | 1×73 + 3×1.04 = **76 cycle/池** | 1047×76 = 79 572 → 1 989 cycle/核 ≈ **1.46 µs** | `417.2` | `19.43` | **+0.004** |
| 上限（把整个排序块删掉，**不可行**，见 §11） | 19×73 = **1 387 cycle/池** | 1047×1 387 = 1.45 M → 36 300 cycle/核 ≈ **25.9 µs** | `392.7` | `20.00` | **+0.076** |

（时钟按 1.365 GHz 折算 `[UNVERIFIED]`：本机无 NPU，只有 cycle 账。）

**两列的另一列（"如果不做会怎样"）**：不做 ⇒ c4 维持 418.653、均分不变；做错（如 §6B 的误删）⇒ 3 个格直接 WA
⇒ c4/c6 各归 0 ⇒ **均分 −2 以上**。所以这条线的**下行风险是上行收益的 25 倍以上**。

---

## 9. 逐格表

| 格 | 池排序是否真跑 | 预测 Δµs | 依据 |
|---|---|---|---|
| c1 D=3 f16 | 不进 cells 臂（`CELLS=40` 只在 c4/c5/c6 档）⇒ **0** | 0 | 路由：`RadiusRunRange` |
| c2 | 0 | 0 | 同上 |
| c3 D=3 f16 ms | 可能进（`al64≥512` 才有 `qsWant`），**未测** ⇒ `[UNVERIFIED]` | ≤ 同比例 | §11.3 |
| **c4** | **真跑 1047 次** | **−1.5** | §8 |
| c5 | cells 臂，**调用次数未测**（`ab_pool.py` 只测了 c4/c6） | 同 c4 量级 `[UNVERIFIED]` | — |
| c6 k=17 / k=31 | **2 次 / 0 次** | **−0.0 / 0** | 实测 |
| c7 / c8 | 0 | 0 | 路由 |

**没有任何一格达到 +150 cycle/查询**（本包 = 0.55 cycle/查询；整块删掉也只有 193 cycle/查询）⇒ 按用户
"≥150 cycle/查询才建包、至多发一发"的规则，**本包不应发炮**。

---

## 10. 装不下 / 未装的块（带字节数）

| 块 | 字节 | 结论 |
|---|---|---|
| c3 lean（`build/copack/_in/c3/radius_lean.cpp`，369 068 B，`RadiusHalfArith ∧ RadiusHalfCmp` 门 + `NB=4096` + `wslot=1024`） | **+2 969** | **能装下**（394 957 + 2 969 = 397 926 ≤ 399 360，余 1 434 B），但**没装**：① 是别人（c3 臂）的机制，本包只允许一个唯一变量；② 它要重算 `wEnd`/`oW0`（`ubEnd` 88 640 → 162 624），风险面与本包正交；③ 它自己预测只值 **+0.05 均分**（c3 −5.36 µs），与本包同量级 ⇒ 留给 lead 单独决策。 |
| 胖 c3（`_in/c3/radius.cpp`，370 293 B） | +3 194 | **装不下**：399 996 B（超线 636 B），已回滚。 |
| c4c5 臂 | — | **无法装**：`_in/c4c5/` 只有 `counter_v2571-yub.txt` + `SPEC.md`，**没有 `radius.cpp`**。 |
| ② 跨格合池 | — | **未做**：父包本来就是"一格一池"，真做需要重写格组循环 ⇒ 不是"删重复"而是新算法，超出本包。 |
| ④ 跨级交错 | — | **已闭**（`v1004-mix` +5.4~13.8 %、`v887` = 0）。 |

---

## 11. 三条反证（lead 给的数，逐条重算）

### 11.1 "2 786 cycle/查询" 是三次重复计数

lead 的算式是 `9.54 op × 4 repeat × 73 cycle`。三处不成立：

1. **73 已经是"整条 op"的价，不是"每 64 lane 一次 repeat"的价**。OPLAW 是
   `po(al) = max(73, 0.036·al)`，交点 `al ≈ 2 028` 才是"按 lane 计价"的开始；`al=256` 处 `0.036×256 = 9.2 < 73`
   ⇒ **每条 op 就是 73 cycle**，没有"×4 repeat"这一层。
2. **9.54 op/查询是整条距离链的价**，不是池函数的价；池函数只服务 cells 臂的那部分查询。
3. **池函数是按"池"调用的，不是按"查询"**：c4 上 1047 次 / 7585 查询 = **0.138 次/查询**。

量级核对：2 786 cycle/查询 × 7585 查询 ÷ 40 核 ÷ 1.365 GHz = **387 µs**，而 c4 整帧只有 **418.653 µs**
⇒ 照这个数，池排序一项就吃掉 92 % 的帧 —— 但它只对 13.8 % 的查询触发，**自相矛盾**。
按"每 op 73 cycle"重算：19 op/池 × 1047 池 = 19 893 op ≈ 1.45 M cycle ÷ 40 核 ≈ **25.9 µs ≈ 6.2 % 帧**，
这才是这条线的真实量级。

### 11.2 "只排 37" 是把两个不同对象当成一个

- **37 是"每条查询的命中数 `h`"**（判题 c4 的 `h=37`，来自 `v1290-qtile8` 的实测）；
- **排序长度是"本池的候选数 `al64`"**：`al64 = (used+63) & ~63`（`radius.cpp` L5151），`used` 是 `nsl` 个
  cell 各自 64 对齐后的**并集**。判题 c4 上作者自己的注释就写着 `al64 = 256`（L5182）；
- 两者关系是 `37 × 7.25 查询/池 ≈ 268` 个"需要被服务到的候选"，与 `al64=256` 同量级，**根本不是 37**。
- 反过来，若真按 37 排，`h=37` 时一条查询就要排一次 ⇒ 7585 次排序，比现在的 1047 次**多 7 倍**。

### 11.3 "96 repeat/格" 与实测 `nsl` 结构

| 量 | lead 的数 | 实测/读码 |
|---|---|---|
| 每格 key op repeat | 20 | **5 op × 1 次调用 = 5**（`al=256` 是**一条** op，不是 4 条） |
| 每格排序总 repeat | 96 | **≈19**（op 数，每条 73 cycle） |
| 每查询摊销 | 13.5 | **0.138 池/查询 × 19 op = 2.6 op/查询** |
| 换成 cycle | 2 786 | **≈193 cycle/查询（4.6 % 帧）** |

### 11.4 附带证伪："若池已单调就能整块删" —— 池**不单调**，而且是结构性的

实测 `bad=1047/1047`：池不是"一个 cell 的升序切片"，而是 **`nsl`（2 或 3）个各自升序的 cell 段
依次拼接**，段与段之间还夹着最多 7 个垫 lane。所以那个排序**不是 no-op，它是一个 3 路归并**；
"整块删"一定 WA（§6B 已用事故证明了删 key 都不行）。

---

## 12. 本次插桩量到的池结构（本文件最可复用的部分）

探针：`build/copack/probe_nsl.py` / `probe_nsl2.py`（临时改本包，跑完立刻 `restore` 并用 `chk.py` 核 md5/字节）。

```
c4-n24025-m7585-k64-f32, bn=40:
  PM call=1047 n1=0 n2=66 n3=981 nm=0 bad=1047 lane=24350
```

读法：
- `call=1047`：池排序真执行次数（与 `ab_pool.py` 早先的 1047 一致，互相独立）；
- `n1/n2/n3/nm`：池内 cell 段数 = 1/2/3/≥4 的次数 ⇒ **永远 ≥2，2 段 66 次、3 段 981 次**；
- `bad=1047`：按 `ppj` 检查"池是否整体严格 j 升序" ⇒ **一次都没有**；
- `lane=24350`：**第一段**的真实 lane 总数（遇到第一个垫 lane 就停）⇒ 平均 **23.3 lane/段**；
  这与 `n=24025 点 / 1047 池 ≈ 22.9 点/池` 互相印证 ⇒ **一格约 23 个点、池 = 3 格 ≈ 70 个真 lane**，
  再按 64 对齐/段 ⇒ `al64 = 3×64 = 192~256`，正好对上 L5182 的 `al64=256`。

---

## 13. 复现清单

```
python -X utf8 -B build/copack/chk.py v2587-copack                     # 体例 + 字节账
python -X utf8 -B build/v2202_suite/run_suite.py v2587-copack          # 34
python -X utf8 -B build/uslean2/harness_uslean32.py v2587-copack --bns=40   # 102
python -X utf8 -B build/us4verify/run_us4verify.py v2587-copack        # 25
python -X utf8 -B build/real_shape_bn40.py v2587-copack                # 3 形状
python -X utf8 -B build/copack/probe_nsl2.py patch && python -X utf8 -B build/copack/probe_run.py v2587-copack 0 ; python -X utf8 -B build/copack/probe_nsl2.py restore
```
