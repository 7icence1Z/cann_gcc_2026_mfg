# v2081-t14-combo —— 三正交改动合并（c5 `wcap` 解耦 / Stage-3 树归约 / c6 全快组零压实）

- **sid: 未发**
- 血统：`ops/radius/v2072-t11-combo`（干净基准，c4 = **439.072 µs**）
- 本包唯一改动文件：**`op_kernel/radius.cpp`**（其余 3 个上传文件与父包**逐字节相同**）
- 改动数：**3 处**，彼此**正交、零冲突**（不同函数、不同 UB 槽、不同 tiling key 分支），
  逐条论证见 §2；之所以不拆成三发，见 §2 末「为什么不能拆」。

---

## 1. 文件与 md5

| 文件 | 父包 `v2072-t11-combo` | 本包 `v2081-t14-combo` | 是否改动 |
|---|---|---|---|
| `op_host/radius.cpp` | 19091 B `44E286F74326B895D7503961BCE630D6` | 19091 B `44E286F74326B895D7503961BCE630D6` | **否** |
| `op_kernel/radius_tiling.h` | 1562 B `1036A15004028CF2B3069319C56A7618` | 1562 B `1036A15004028CF2B3069319C56A7618` | **否** |
| `op_kernel/tiling_key_radius.h` | 3430 B `AFADA4AE46BF3485043760DD0BD40BDE` | 3430 B `AFADA4AE46BF3485043760DD0BD40BDE` | **否** |
| `op_kernel/radius.cpp` | 251421 B（4917 行）`1337561687C56A50C35BCB28A1CBDA5A` | **257509 B（4993 行）** `3D61135B4DE5A4AAFD3750DFF4198086` | **是** |

- 4 个上传文件合计 **281 592 B** < 399 360 B 上限；`op_kernel` 单独 257 509 B < 390 KB。
- 换行：4 个上传文件 **`\r\n == 0`**（纯 LF，Windows 生成后已二进制校正）。
- `workspace`：host 侧 `currentWorkspace[0] = 0;`，kernel 侧 `(void)workspace;` ⇒ **严格 0**。
- 禁 API 扫描：`Muls<int32>` 0 / `CAST_FLOOR` 0 / `Select(` 0 / `Duplicate<int64_t>` 0；
  全部 `(float)(...)` 均经 `(int32_t)` 中转或操作数本身有符号（**AICore 禁 unsigned↔float**，AGENTS §4⑦/⑱）——本包**未新增任何 `float` 强转**。

### UB 余量

| 结构体 | 父包 `ubEnd` | 本包 `ubEnd` | 说明 |
|---|---|---|---|
| `RadiusCsrUB<2>`（c4/c6，DD=2） | 188 928 B | **188 928 B（不变）** | `wcap == pcap == 4096` ⇒ 布局零位移 |
| `RadiusCsrUB<3>`（c5，DD=3） | 171 520 B | **179 712 B（+8 192）** | 两份 `wcap` 缓冲各 +1024 float |
| `RadiusUbDirect<2,false>` | `uEnd` 183 808 / `uEndT` 185 856 | **不变** | 改动只是**少跑指令**，不搬槽位 |

三处均 < 192 512 B（`188*1024`）；DD=3 留 **12 800 B** 余量，`RadiusUbDirect` 留 6 656 B。

---

## 2. 三处改动（逐行）

### 改 1 —— c5（DD=3）CSR `wcap` 解耦：`TbB: 1 → 2`

**位置**：`RadiusCsrUB<DD>` 结构体（`pcap` 之后）+ `RadiusCsrRunRange<DD,...>` 的 Stage-5。

- 新增 `static constexpr int wcap = (DD == 2) ? 4096 : 3072;`（DD=2 时 `wcap == pcap` ⇒ **100% 逐字节等价**）。
- `oDD = oPJ + pcap * 4` **保持不变**（命中池仍按 `pcap` 开）。
- `oTM = oDD + wcap * 4;` / `oMK = oTM + wcap * 4;`（父包是 `pcap`）。
- `dd` / `tmp` 两个 tensor 的长度 `pcap` → `wcap`。
- Stage-5 `laneB = (int32_t)RadiusCsrUB<DD>::wcap;`（父包 `pcap`）。
- `rowBo = (pcap / 2) / kk8` **按指令保持 `pcap`**（不是 `wcap`）。
- 配套 `static_assert`（5 条）：`RadiusCsrUB<2>::wcap == pcap`、`<3>::wcap >= pcap`、`<3>::wcap == 3072`、
  `<3>::ubEnd == 179712`、`<3>::ubEnd + 4096 <= 192512`、`<3>::mskB * 8 >= wcap`、`<3>::oPJ + pcap*4 == oDD`。

**为什么快**：`TbB = wcap / as`，c5 判题档 `as ∈ {1280, 1536}`（fp16 / fp32）⇒ `TbB: 1 → 2`。
外层批量从 1 条查询/轮变成 2 条 ⇒ `Mul/Add/CompareScalar/Duplicate` 与 `GatherMask` 的**轮数减半**（每轮 lane 数不变）。
`laneB` 同步从 2048 放宽到 3072，仍被 `mskB * 8 = 4096` bit 兜住：`nh <= al <= pcap = 2048`，`w = nb*as <= TbB*as <= laneB`；
`gp <= HALO_GP = 1361 ⇒ gpA <= 1368 <= 3072`。

### 改 2 —— Stage-3 直方图归约：`5 × 8 = 40` 条串行 `Add` → 5 棵并行树

**位置**：`RadiusSortPoolG` 的 `gPH` 循环（≈L3875）与 `gQH` 循环（≈L3976），两处同型。

- 父包：对本核 `bid` 之前的 8 个伙伴块逐个 `Add(..., 8 次)`，共 `5 组 × 8 = 40` 条**串行依赖** `Add`。
- 本包：先在 8 个伙伴块中**只把含 `a.bid` 的那一块**预累加进 `hrow`（互斥且完备，覆盖 `bid ∈ [0,39]`），
  再做 3 条并行树归约 `Add(hblk[0], hblk[0], hblk[4*C], 4*C)` / `2*C` / `1*C`（每次后接 `PipeBarrier<PIPE_V>()`），
  最后 `Add(cAcc|qAcc, ..., hblk[0], C)`，若 `b2 + 8 <= a.bid` 再 `hrow += hblk[0]`。
- 宽度：`4*C / 2*C / C` = 4096/2048/1024（DD=2）、4000/2000/1000（DD=3），**均为 8 fp32 的倍数** ⇒ 32 B 粒度合法。
- **等价性**：直方图是 fp32 里存的小整数计数（< 2²⁴）⇒ `+` 精确、无舍入 ⇒ 结合律成立 ⇒ 树归约**逐位相同**。
- 代价：依赖深度从 40 降到 3+1，`Add` 条数从 40×C 降到 4×C（C=1024 ⇒ 40 096 → 4 096 lane-Add）。

### 改 3 —— c6 `RadiusUbDirect<2,false>` 全快组零压实写回

**位置**：`RadiusUbDirect<2,false>`，预扫之后。

- 新增常量行号模板 `tmplC`（512 int32 = 2048 B，复用**已死的** `uIXC` 槽；`ixc` 最后一次读在 L2812–2813，
  载入循环 L2818 结束）：先 `Duplicate` 清零，再逐行 `Duplicate(tmplC[r*kk32], r, kk32)`
  ⇒ `tmplC[r*kk + s] = r`。紧凑跨步 `kk32`（不是 `kpad`）；填充跨度 `16*kk32 <= 496 <= 512`。
- 判定：`const bool allFast = (fastMask == ((1u << (uint32_t)gn) - 1u));`（`gn <= GRP = 16` ⇒ 移位安全）。
- **省掉的指令**：父包无条件 `Adds(rowI, tmpl, qg, gn*kpad)` + `PipeBarrier` + `GatherMask(pk32,rowI)`；
  本包只在 `!allFast` 时执行。全快组直接
  `Adds(pk32, tmplC, (int32_t)qg, gdma8)` + `PipeBarrier<PIPE_V>()` + `Cast(pk64, pk32, CAST_NONE, gdma8)`，
  因为全快组「槽 `s = r*kk + t` 的行号恒为 `qg + r`」⇒ 平移模板即压实结果。
- `if (!allFast)` 也包住了整段**逐条慢路**循环（原来只逐条 `continue`，仍要 16 次标量分支）。
- 尾巴：`*p0 = allFast ? (qg + (int64_t)r) : (int64_t)rowI.GetValue((uint32_t)(r * kpad + t));`
  —— `!allFast` 分支与父包**逐字相同**。

---

## 3. 三处为什么不能拆（正交性论证）

1. **改 1 只动 `RadiusCsrUB<DD>` 的槽位表 + `RadiusCsrRunRange` 的 Stage-5**；改 2 只动 `RadiusSortPoolG`
   的直方图归约；改 3 只动 `RadiusUbDirect`。三者**无共享常量、无共享 UB 槽、无共享循环**。
2. **互斥的 tiling key 分支**：改 3 只在 `RadiusUbDirect<2,false>`（c6 档，`n < 8192 ∧ k <= 32 ∧ k%8 != 0`）；
   改 1 只在 `RadiusCsrRunRange<3,...>`（c5 档）；改 2 在两条 CSR 路径上。
   ⇒ 同一个编译单元里三条路都在，但**任一用例只可能走其中一条**（路由 `RadiusRunRange` 先 cells、再 UbDirect、再 CSR）。
3. **DD=2 上改 1 是恒等变换**（`wcap == pcap`）⇒ 不改变 c4/c6 的任何字节级行为（已用 md5 + 逐字节对拍验证，§4）。
4. 拆开发射会把「同一份 kernel 的编译产物/UB 布局」重复计三次体积税（AGENTS §5 第 5 条：加代码会惩罚没碰的 shape），
   而这三处**各自的收益格子不重叠**（c5 / c4+c5 / c6）⇒ 合并成一发才能一次读到三格。

---

## 4. 门禁（全部本地，**只证语义/覆盖，不证性能**）

命令：`python -X utf8 -B build/gate_v2081.py`（各步亦可 `--only=unit|prefire|csr|ub` 单跑）

| 步骤 | 结果 |
|---|---|
| `--only=unit`（`Cast`/UB 布局单测与前缀 TU） | **160 组，`bad=0` ⇒ PASS**；含 `RadiusCsrUB<3>::ubEnd == 179712` 静态断言 |
| `--only=prefire`（`build/_prefire_check.py`） | 裸跑 `(0 err / 0 warn)`；`--parent=ops/radius/v2072-t11-combo` 差分 `新增/改动 96 行` ⇒ **PASS（可发）** |
| `--only=csr`（A/B 逐字节，40 核，34 用例） | **PASS 34/34**；`PART max_q == ceil(m/40)` 全 27 例命中 |
| `--only=ub`（`RadiusUbDirect<2,false>` A/B，40 核，23 用例） | **PASS 23/23** |

### 覆盖率证据（不是"跑绿了"而是"真跑了"）

- **改 3**：插桩计数 `ALLF=2899`（全快组次数）、`AFWB=2899`（零压实写回次数）⇒ **一一对应**；
  `SLOWG=1885`（慢组仍走父包路径）。`A==B` 与 `I==B` 在 23 例上全 True ⇒ 零压实写回**逐字节正确**。
- **改 3 尾巴**：`TAIL=0 / TAILF=0`。**这不是覆盖缺口，是死代码**，结构证明：
  `fastMask` 的位只可能由两段预扫点亮（loop1 除 `qb+8<=gn`、loop2 除 `qb+4<=gn`）⇒ `allFast ⟹ 4 | gn`；
  而 `gtot = gn*kk`、`gdma = (gtot>>2)<<2` ⇒ `4 | gtot ⇒ gdma == gtot ⇒ 尾巴为空`。
  该前提已实测：`AFN4`（全快组里 `gn % 4 != 0` 的次数）= **0**。
  `!allFast` 的尾巴那一支与父包逐字相同 ⇒ 零风险。
  （另注：`q1 = min(q1, mm)` 夹断理论上可造出 `gn % 4 != 0`，但 `mm % 8 != 0` 的形状在路由层就进了别的臂 ——
  实测 `m ∈ {1231,1321,1323,1325,1327}` 时 `RadiusUbDirect` 本体未进入（`ALLF=SLOWG=0`），故无法构造。）
- **改 1**：`RadiusCsrUB<3>` 的 `wcap/oTM/oMK/ubEnd` 由 `static_assert` 钉死；c5 用例（`D=3, n=61440, m=5120`）
  走 `RadiusCsrRunRange<3,...>`，`TbB = 3072/as = 2`（`as ∈ {1280,1536}`）由算术保证（`static_assert` 亦钉住）。
- **改 2**：`gPH`/`gQH` 归约在 34 例中的 30 例真跑（`mrgsort/池路径计数 > 0`），`A==B` 逐字节相同 ⇒ 树归约等价。

### 用例矩阵（34 例，判题形状覆盖）

- **c4 档**（`D=2, fp32, k=64, n=20480/16384, m ∈ {22272, 8192, 6144, 4096}`，`r ∈ {0.04,0.05,0.12,0.126,0.15,0.30,0.35,0.50}`）
- **c5 档**（`D=3, n=61440, m=5120`，fp16 与 fp32 各一，`r=0.10`）
- `d3-k128` / `nofit` / 8 个真 CSR `k%8!=0`（`k ∈ {7,9,15,17,25,31}`，`rst=16/24/32` × `r=0.1/0.126/2.0`）/ 4 个 fail-closed
- `skew-x31`(hot=2) / `qcell-dom-d2,d3`(hot=3) / `qbimodal-d2`(hot=4)
- **c1/c2/c3/c7/c8 回归**：`ignSame=0/1`、`seg=0/1` 全组合，20/40 核拓扑

---

## 5. 预登记判据（发炮后按此判）

1. **c4 不得退化**：`439.072 µs` 为基线，允许 ≤ +0.4 µs（改 1 在 DD=2 是恒等变换，改 2 只减指令 ⇒ 预期 ≤ 0）。
2. **c5 应兑现**：`TbB: 1→2` 预期 −8% ~ −15%（同 v663 的 `NB 2048→4096` 量级，那发 c5 实测 −10.1%）。
   **反证条件**：若 c5 < −3% 且 c4/c6 无变化 ⇒ 机制未兑现，回滚改 1 保改 2/3。
3. **c6 应兑现**：全快组省 2 道（`Adds`+`GatherMask`）+ 16 次标量分支/组，预期 −3% ~ −8%。
   **反证条件**：c6 ≥ −1% ⇒ 归因于 `n < 8192` 太小、指令数占比低。
4. **任何一格 RE/WA ⇒ 立即回滚**（尤其 c6：改 3 动了 `pk32/pk64` 与 `tmplC` 的别名，UB 越界只会在真机暴露）。

---

## 6. 已知盲点（本地门禁**查不出**的）

1. **32 B 写粒度**：`Adds(pk32, tmplC, qg, gdma8)` 的 `gdma8` 是 `(gdma+7)&~7` ⇒ 8 fp32 对齐；
   `DataCopyPad(g0[qg*kk], pk64, {1, gdma*8, 0,0,0})` 的 `gdma` 是 4 的倍数 ⇒ 32 B。
   ⚠️ 但 `tmplC` 的跨步 `kk32` **不是** 8 的倍数（`kk=11 ⇒ 11`）—— `Adds` 是**连续**读 `tmplC`，不跨步，故不触雷；
   若日后改成跨步读 `tmplC`，必须先把 `kk32` 收边到 8。
2. **`(float)(<unsigned>)` 禁转**：本地 shim 不实现该编译器语义 ⇒ 只能靠 prefire 的静态扫描 + 人工核（已核，零新增）。
3. **`tiling_key_*.h` 零校验力**：本包该文件未改，无风险。
4. **排序模型**：本地 shim 的 `Sort32/MrgSort` 是 v1932 的"真机 8/8 Pass"桩，只证语义。

---

## 7. 结论

- 三处改动正交、零冲突；`op_host` / 两个 `.h` 与父包**逐字节相同**（md5 已列）。
- 四道门禁全绿（160 组单测 / prefire 0 err / CSR 34 例 / UbDirect 23 例），且**覆盖率有插桩实证**。
- 全包 **281 592 B**、LF-only、`workspace = 0`、无禁 API、无 unsigned↔float。
- **sid: 未发**；`11:02:00 +08:00` 窗口已就绪，随时可发。
