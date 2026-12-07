# v2174-add-i32-cid —— 格号只走 `Add<int32_t>` 整数阶梯（单变量）

状态：**未发**（平台 sid = 未发；本包一次都没提交过，下面所有"绿"都是**本机语义门禁**，不是平台读数）

## 0. 一句话

`Add<int32_t>` 一级的二进制移位-加阶梯取代两次 `Muls`，把 Stage 2 / Stage 4 的
`cid = cx + cy*gx (+ cz*gx*gy)` 从"3 次 UB 标量读 + 2 次乘 + 3 次浮点→整截断"压成
**1 次 UB 标量读**；全包只改 `op_kernel/radius.cpp`。

## 1. 血统

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2136-c2-thin-unlock/` |
| 父 `op_kernel/radius.cpp` | 314 012 B · md5 `f1c4236dce5f6642a1446dedff3938a3` |
| 血统根 `v2116-t29-combo` 的 `op_kernel/radius.cpp` | 295 891 B · md5 `f215457a977a5f2d7104b04cf551a31f`（只读，未动） |
| 链 | `v2174-add-i32-cid` ← `v2136-c2-thin-unlock` ← `v2125-us4-c8unlock-div32` ← `v2122-t32-clean-c3c4c5` ← … ← `v2116-t29-combo` |
| 本包 `op_kernel/radius.cpp` | 321 898 B · md5 `5f8e4c25a2af69aa1b1e41dacec3872f` · 5 855 行 |
| `op_kernel/radius_tiling.h` | 1 562 B · md5 `1036a15004028cf2b3069319c56a7618`（**与父逐字节同**） |
| `op_kernel/tiling_key_radius.h` | 3 430 B · md5 `afada4ae46bf3485043760dd0bd40bde`（**与父逐字节同**） |
| `op_host/radius.cpp` | 22 801 B · md5 `3a9117f4cbec71b55c9dc38203abcd38`（**与父逐字节同**） |
| 4 文件合计 | **349 691 B** / 上限 390 000 B |
| 换行 | CRLF=0、裸 CR=0、控制字符=0 |

## 2. 唯一变量（具体到行）

**只改 `op_kernel/radius.cpp`，只改 `cid` 的算法**（Stage 2 点直方图 / Stage 2 查询直方图 /
Stage 4 落池，共 4 个调用点）。三个伴生文件与父包**逐字节相同**（上面 md5 可对账）。

| # | 行 | 内容 |
|---|---|---|
| ① | L3493 | `static constexpr int cidIOff = (DD==2) ? oPZ : (oSB + spcap*4);` ＋ L3494 `ubEnd`（DD==3 由 181 280 → **191 520**，DD==2 仍 188 928） |
| ② | L3525-3529 | 5 张 `int32_t` 工作平面 `cidA..cidE`（各 `pblk`=512 lane = 2 048 B，`TPosition::VECCALC`） |
| ③ | L3547-3554 | 4 条 `static_assert`：DD2 别名死区 `[oPZ,oPJ)`、DD3 起于旧 `ubEnd` 之后、DD3 `ubEnd ≤ 192 512` |
| ④ | L3850-3876 | `RadiusCsrIntMulScalar(dst, src, int32_t c, len, wk)` —— **只用 `Add/Adds<int32_t>`** 的二进制移位-加阶梯：`b = 最高位-1 … 0`：`Add(alt,cur,cur,n)` 加倍、条件 `Add(cur,cur,src,n)` 累加；收尾 `Adds(dst,cur,0,n)`。**零 `Muls`** |
| ⑤ | L3878-3918 | `RadiusCsrCidInt<DD>(…)`：`RadiusCsrCidPlanesF` → 3 次 `Cast(float→int32_t)` → DD3: `d=cz*gy; b=cy+d; c=b*gx; a=cx+c`；DD2: `c=cy*gx; a=cx+c`（Horner） |
| ⑥ | L4369 / L4388 / L4610 / L4673 | 4 个旧标量调用点换成 `RadiusCsrCidInt<DD>(…)`，逐点只剩 `cid = u.cidA.GetValue(t)` |

**派工单里被本包否掉的两条前提**（先查了才动手，结论与原话相反，留档）：
1. 「`Cast(..., RoundMode::CAST_TRUNC)` 在 `v2136` 里已有用例，照抄即可」—— **否掉**：
   `v2136` 全文 `CAST_TRUNC` 0 次、`CAST_FLOOR` 0 次（`CAST_FLOOR` 只有 NOTES 里 1 处注释）；
   官方文档确证 `float->int32_t` 支持 TRUNC，但本仓**没有**这是那种写法的先例 ⇒ 本包是首次落地。
2. 「`Add<int32_t>` 未经平台验证」—— **否掉**：同一文件 L3788-3803 的 `RadiusCsrGatherTab`
   早就在用 `Add<int32_t>`（`tab = 8i / 12i` 的二维步进），是活代码，8/8 Pass 跑着。
   真正**没有**先例的是 `Cast(float -> int32_t)` 的取整档位选择，见 §3。

**为什么不是已封方向**：`FACTS.md` §0.5 第 1 条封的是
`Muls<int32_t>`（v365）／`int↔float Cast`（v371）／`ArithProgression`（v370）／`CreateVecIndex+Muls`（v640）
这**四种具体形态**，并明写"`Adds<int32>` 是活的"（`v719-tabdouble` 8/8 Pass 的反例）。
本包**一个 `Muls` 都没有**（`Muls<int32_t>` 出现 0 次，`_prefire_check.py` A3 自检也确认），
走的是 `Add/Adds<int32_t>`（本包内已有活先例：`RadiusCsrGatherTab` L3788-3803 的 `tab = 8i / 12i`）
＋ `Cast(float→int32_t, CAST_TRUNC)`（官方《Cast 支持的数据类型》表里 `float→int32_t` 明确支持，
且 `refs/others/code/op_kernel/pinv_dsl_window.h` L1498/L1585 有两次真机提交的 `Cast(…, CAST_FLOOR, 2048)` 先例）。

## 3. ⚠️ 取整模式：`CAST_TRUNC`（真机）／教训一条

- **本包真机用 `RoundMode::CAST_TRUNC`**（L3902，`#else` 支），不是 `CAST_FLOOR`。
  理由有两条，第一条是**门禁**：`build/_prefire_check.py` A3 把 `CAST_FLOOR` 列为**禁项**（见其 L100），
  本包不越门禁。第二条是**语义**：标量 golden 就是 C 的 `(int32_t)` **向零截断**，
  `TRUNC` 与它逐位同义 ⇒ 比 `FLOOR` 更贴。
- `FLOOR` 与 `TRUNC` 在本算子**等价**，因为 `RadiusCsrCidPlanesF`（L3805）已对三个坐标平面做过
  `Maxs(0.0f)` ⇒ 入参恒非负 ⇒ `floor == trunc`。这条前提是本包唯一的数值假设。
- **A3 那条禁项的出处是错的**（v1932 表说 `Cast<float→int, CAST_FLOOR>` 编译错），
  已被 `refs/others/` 里两次真机提交推翻；但**门禁没改，本包不去改它**，改用同样合法的 `TRUNC` 绕开。
- **本地盲点（必须记住）**：`build/research/2dtile/shim2dt.h`（冻结）的
  `enum class RoundMode` 只到 `CAST_ROUND`，**没有 `CAST_TRUNC`**，且它的 `Cast` 实现**忽略 `RoundMode`
  参数**（就是裸 `(int32_t)`）。所以 L3899-3903 是一个编译期分支：
  `#ifdef FPGATE_LAND`（本机）给 `CAST_RINT`（被忽略，实际 `(int32_t)`），`#else`（真机）给 `CAST_TRUNC`。
  ⇒ **本机门禁只证明"整条链路 == 标量链"，不证明取整模式选得对**，这一项标 `[UNVERIFIED]`。
- **预登记回退**：若真机报 `CAST_TRUNC` 不认识（编译错），只改 L3902 一处为 `RoundMode::CAST_FLOOR`
  并同步接受 A3 的 1 条 ERR（需 Lead 授权越门禁）——语义不变，因为入参非负。

## 4. UB 预算（没有一处越界）

| DD | 用了哪块 | 地址 | 峰值 | 上限 |
|---|---|---|---|---|
| 2 | `ppz` 死区 `[oPZ, oPJ)`（`D=2` 全程不读不写：`RadiusCsrCidPlanesF` 只有 `if (DDv==3)` 才碰 `pz`；`hblk` 8 192 float @`oPX` 正好止于 `oPZ`） | 78 848 | **188 928**（不变） | 192 512 |
| 3 | 旧 `ubEnd` 之后追加 5×2 048 B | 181 280 | **191 520** | 192 512（余 992 B） |

- `Cast` 按 **32 B（8 lane）** 粒度写，`len` 不是 8 的倍数时会多写 `(len+7)&~7 - len` lane；
  5 张平面都是满 `pblk`=512 lane ⇒ 尾巴写在本平面内，且读取只到 `t < len` ⇒ 安全。
- `cidA..cidE` 与 `ppz` 在 DD2 上**同地址**，但 `ppz` 在 Stage 2 之后才被 Stage 3 的 halo 斜坡 /
  Stage 5 的 `Duplicate(u.ppz, POISON, al)` 覆盖，那时 `cidA..E` 已经用完 ⇒ 无生命周期冲突
  （`ppz` 的另一次使用在 Stage 4 重填之前）。

## 5. 门禁（全部本机实跑，命令与读数）

| 门 | 命令 | 结果 |
|---|---|---|
| 差分四列（父/本/标量 golden）＋ 阶梯单测 ＋ 变异 | `python -B -X utf8 build/v2174_verify.py` | **PASS** |
| `_suite_vec`（29） | `python -B -X utf8 build/v2136_gates.py build/_suite_vec.py v2174-add-i32-cid` | **PASS 29/29** |
| `_suite_seg`（13） | 同上换脚本 | **PASS 13/13** |
| `_suite_cells`（8） | 同上换脚本 | **PASS 8/8** |
| `v1032_pc` 判题拓扑 `bn=40`（8） | `… build/v1032_pc.py v2174-add-i32-cid 40` | **PASS 8/8** |
| 预检 | `python -B -X utf8 build/_prefire_check.py v2174-add-i32-cid --parent=v2136-c2-thin-unlock` | **PREFLIGHT OK（err=0 warn=0）** |

### 5.1 `build/v2174_verify.py` 到底证了什么（这是本包的主门）

1. **静态红线**：4 文件 349 691 B < 390 000、伴生三文件 md5 == 父、CRLF/裸 CR/控制字符 = 0、
   `PRINTF`/`getenv` = 0、**新增行**里 `(float)(` / `Muls(` / `Duplicate(` / `Sort32` = 0、
   旧的两处逐点标量加权**全部消失**（`RadiusCsrCid(` 只剩 1 次定义、`RadiusCsrCidInt<DD>(` 4 次调用）。
2. **阶梯单测**（`gx, gy ∈ [1,32]` 全扫，远超真实 `G=12`）：
   `ladder 256/256`、`cid 24576/24576`、`teeth 9277（miss=0）`。
   逐点对照的是**标量 golden**（`RadiusCsrCid`，与内核无关的第二实现）⇒ 不是自我循环。
   `gx+1` / `gy+1` 变异**每一次都咬住**（"该不该可见"由标量自己判，`gy==1` 时 `gx` 在算术上不可见，
   不算漏牙 —— 初版就是在这里误报了 6 014 次）。
3. **三列逐字节**（判题拓扑 `bn=40`，12 个形状）：
   `G`（去掉 `RADIUS_HAVE_VEC`，逐查询标量链）＝ `P`（父包 CSR）＝ `N`（本包 CSR），
   每核 `ok=40/40`、`Σnq == m`、`unwritten = 0/0`；`r=0` 与 `r=8` 两个退化形状
   `ok=0/40`（与预期一致，整段 `(-1,-1)`）。
4. **变异列（牙齿）**：把 Horner 第二级的 `gx` 改成 `gx+1`（锚点一行、两处实例化都中），
   `c4like-d2` / `c3like-d2` **直接下标越界崩溃**、`c5like-d3` **45.7% 输出槽不同**
   ⇒ 用例矩阵对"格号算错"是敏感的，不是空转绿灯。

### 5.2 ⚠️ 冻结门禁在本机需要 `build/v2136_gates.py` 兼容包装

本机只有 MinGW g++ 15.2，把"模板体内引用未声明非依赖名"升级成硬错误，而冻结的
`build/research/2dtile/shim2dt.h` 没实现排序面（`Sort32`/`MrgSortSrcList`/`MrgSort`）
⇒ 直接跑 `_suite_vec.py v2174-add-i32-cid` 会 **B 列编不过**（**父包 `v2136` 也一样**，实测同样报错）。
`build/v2136_gates.py` 只在内存里给生成的 TU 补声明级桩，不碰任何冻结文件。上表四门都走的它。

## 6. 预期增益（**全部 `[UNVERIFIED]`**，本机无 NPU、无 CANN、无判题额度）

机制：每点/每查询的 `cid` 由「3 次 UB 标量读(≈7.4 cycle/次) + 2 次乘 + 3 次浮点→整截断」
压成「1 次 UB 标量读」。省的是**每点**的串行标量操作。

| 格 | 依据 | 预期 | 备注 |
|---|---|---|---|
| c5（D=3） | `build/c3c5_gap/DESIGN.md` §6 #1：Stage 2+4 的 `cid` 占 194 µs 的 44.1%（85.6 µs）；本包把 11 次 UB 标量访问/点压到 1 次 | −10 ~ −15 µs（−5% ~ −8%） | 收益最大；`cidCache` 为真时 Stage 4 常读缓存，收益集中 Stage 2 点+查询 |
| c4（D=2） | 同上按 2 维比例折半 | −3 ~ −5 µs（−1%） | |
| c3（D=2, fp16） | 同 c4，比例更小 | −1 ~ −3 µs | |

对账口径：`score = 100/(1+ln(t/tbest)/ln1.5)`，**必须两端各算一遍分再相减**，不许拿斜率乘跨度。
按上表上限（c5 −15、c4 −5、c3 −3）估 **均分 +0.4 ~ +0.6**，**跨在发炮门（+0.5）线上**。
⚠️ 这是模型账，不是实测；c4/c5 的实际占比若小于 `DESIGN.md` 的 44.1%，收益会同比例缩水。

**预登记判据（发炮前已写死）**：
- **保留**：c5 逐格 µs 相对同夜基线 **≤ −3%**，且 c4 **不变慢**（≤ +0.5%），8/8 Pass、精度 1.000。
- **回滚**：c5 改善 < 1.5%，或 c4/c3 任一格慢 > 1%，或任一格 WA/RE。
- **窗口校正**：c2 是窗口计，必须与 c1 一起看（本包对二者**结构上无影响**，若二者动了先查窗口）。

## 7. 风险 / 盲点（本机无法证的）

1. **取整模式**（§3）：本机 shim 忽略 `RoundMode`，`CAST_TRUNC` 的正确性只有官方文档 + `FLOOR` 的同族先例背书。
2. **真机 `Add<int32_t>` 的量产行为**：本包只有 `Add/Adds<int32_t>`，5 张平面都做过 `Adds(…,0,n)` 初始化，
   但**依赖链长度**（阶梯最深 5 级 × 每级一次 `Add`）在真机上的单价本机测不了。
3. **UB 峰值 DD3 = 191 520**：留 992 B。若真机对该 kernel 另加 1 KB 以上栈/临时，会越 192 512 自查线
   （超过它只是"超我们自律线"，不是超硬件 192 KB —— 硬件 192 KB，我们留了 992 B）。
4. `tiling_key_radius.h` 与 `op_host/radius.cpp` **一个字节都没改**，本地门禁对它们零校验力（本来也不该变）。
5. **`check_scope.py --check` 在本机会 FAIL，原因与本包无关**：工具要求分支
   `overnight/radius-overnight-1121`，而当前 checkout 在 `main`，且工作区里既有 2 万多条历史新增/改动
   （`2_roxy/TRANSCRIPT.md`、`AGENTS.md`、`README.md`、`build/**` 全是**本包之前**的状态）。
   本包自己的足迹只有：`ops/radius/v2174-add-i32-cid/{4 文件,NOTES.md}`、`build/v2174_patch.py`、
   `build/v2174_verify.py`、`build/v2174_out/`（scratch，可删）。

## 8. 附录 A（Task B）：c4 的 `al64 / spOK / nb` 真值 —— 冲突 C2 解决

**问题**：`build/c4_250us/DESIGN.md` §Q4 的模型表（L168-175）给出
`used=192 → al64=192 → as=roundup256=256 → TbB=min(16, 4096/256)=16 → nb=16 → w=4096=满`，
并据此断言 **"`nb` 已到结构上限、查询维批处理没有余量"**（L176）；
但 `build/v2117_probe_out/p2116b.log` 的实测列 `lane = 6792.9`（c4-k64）与该模型差一个量级。
**回答：DESIGN 的 `as≡256 / TbB≡16` 是错的，真值把结论反过来。**

**读数出处**：`build/v2117_probe_out/ref_c4.log`（UTF-16LE，v2117 探针，用例
`rg-c4-k64`：`n=20480 m=22272 d=2 k=64 r=0.13 f16=0`，`ok=40/40 nqsum=22272/22272 unw=0/0`）：

```
PROBE spok=290 nosok=4 batch=720
     used(spOK)=256:3  320:1  448:49  512:15  640:3  704:124  768:95
     nosok     =704:2  768:2
     tb        =12:8  13:32  23:680
sort32=410  mrgsort=3019  viol=0
```

**读法**（`tb` 与 `used` 是两个量，但都指向同一档）：

1. `tb=23` 出现 680/720 次 ⇒ **每查询 23 个 32-lane 片 = `al = 736` lane**。
2. `used(spOK)` 直方图（按 64 对齐分箱）里 **704:124 + 768:95 = 219/290 落在 704~768 档**，
   736 正好被这两个箱切开 ⇒ 两列自洽：**`used ≈ 736`**。
3. 于是 DESIGN 的公式链（其 L158-163）逐级重算：

| 量 | DESIGN（模型 A） | **实测真值** | 后果 |
|---|---|---|---|
| `used` | 192 | **≈ 736**（`tb=23`） | 差 3.8× |
| `al64 = roundup64(used)` | 192 | **736** | |
| `as = roundup256(al64)` | 256 | **768**（L4814 式） | 不是 256 |
| `TbB = min(16, 4096/as)` | 16 | **5**（4096/768 = 5.33） | 不是 16 |
| `nb = min(TbB, rowBo=32, qm-q)` | 16 | **≈ 5** | **只有模型值的 1/3** |
| `w = nb*as` | 4096（顶格） | **≈ 3 840** | 没顶格 |

**⇒ 冲突 C2 的裁决**：`DESIGN.md` 的 `as≡256`、`TbB≡16`、`nb≡16`、`w≡4096 顶格`
**全部不成立**；真实 `as ≈ 768`、`nb ≈ 5`。

**⇒ c4 有没有未被吃的 `nmax`/`spOK` 杠杆？有，而且是三条：**

1. **`nb` 不在结构上限**：`w = nb·as ≈ 3 840 < pcap 4 096`，`nb ≈ 5` 远小于 `TbB` 上限 16
   与 `rowBo=32` ⇒ "查询维批处理没有余量"的结论**作废**。真正的瓶颈是 `as` 被 `used≈736` 撑大，
   `nb` 只能到 5 ⇒ **每 5 条查询就要一次 `PipeBarrier<PIPE_ALL>` 的 V→S 停顿**（DESIGN 以为是 16 条一次）。
2. **`used` 本身可以压**：`used ≤ 3·roundup8(3·⌈n/(gx·gy)⌉)`（DESIGN L116）。
   c4 的 `n=20480`、`k=64`，若把 `gx·gy` 从 ≈430 抬到 `n/64·...`（即 `gn` 更细、每格点更少），
   `used` 可望从 736 掉到 ~256 档 ⇒ `as` 256 ⇒ `nb` 10~16 ⇒ **V→S 停顿次数 −2~3×**。
   这条**与"格数按 `n` 自适配"（`v735`/`v741` cells 臂）同源**，不是新族。
3. **`spOK` 只死了 4/720**（`nosok=4`，`al=704/768` 各 2）⇒ 批量臂覆盖率 **≈ 99.4%**，
   `nmax=1024` 这条闸对 c4 **根本不紧**（`al64=736 < 1024`，余量 288 lane）。
   ⇒ 想靠"抬 `nmax`"收益 ≈ 0；**真正该动的是 `as` 的 256 对齐**：
   `roundup256(736) = 768` 白扔 32 lane（4%），而 `TbB` 是**阶跃**函数 —— `as` 从 768 降到 512
   就能让 `TbB` 从 5 跳到 8（+60% 批量）。**这是 c4 最便宜的旋钮。**

**给 Lead 的一句话**：c4 的真值是 `al≈736 / as≈768 / TbB≈5 / nb≈5`，
所以 `DESIGN.md` §Q4 那张表与"`nb` 已顶格"的结论**必须作废**；
c4 的 `nmax` 余量有 288 lane（没用），但 **`as`→`TbB` 的阶跃**（768→512 就 +3 条/批）
是本格唯一还没试过的结构杠杆，且它与 cells 臂的"格数按 `n` 自适配"同源。

## 9. 附录 B：本包没有碰的东西

未碰 `v2136`/`v2172`/`v2173`/`v2041` 等任何冻结包、`tools/`、`data/`、`refs/`、`AGENTS.md`、
既有 `build/` 脚本；未跑任何 `git add/commit/push/reset`；`build/v2174_out/` 是可删的 scratch。
平台提交：**未发**。
