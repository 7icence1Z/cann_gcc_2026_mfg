# v2557-c4scalar —— 删掉「格号平面逐点标量拷贝」（c4 标量线收口炮）

## 0. 一句话

父包在阶段 2 把向量链算出的格号写在 `u.cidA`，再**逐点/逐查询标量 `SetValue` 拷一份**进 `cidP` 平面
（c4 实测 **31 610 次/批 = 4.17 次/查询**）。本包把向量链的**产出平面直接指到 `cidP` 的目标段**
（给 `RadiusCsrCidInt` 加一个 `dstA` 视图参数），那段标量拷贝整段消失 —— **净删代码、零新增 UB、零新增向量 op**。

> ⚠️ 本包的主要作用不是涨分，而是**给「c4 的标量到底能不能删」这条线一个预登记过的收口读数**。
> 配套的普查报告（Step 0）证明：c4 的「每查询 294 次 UB 标量访问」里 **250.7 次是本机 `FPGATE_LAND`
> `Cast`/`MulAddDst` 桩的 `SetValue` 循环伪影**，真标量只有 **51.0 次/查询 ≈ 9.3 %**。
> ⇒ 标量整族删除的**硬上限 = +9.3 %**，而其中 54 % 是数据相关的散射（本质标量，删不掉）⇒ **可达 ≈ 1 %**。
> 详细读数：`build/c4scalar/REPORT_SCALAR.md`。

## 1. 血统

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2523-c4dbl`（= `v2552-us4all` 的 merge base，纯净血统） |
| 父包 kernel | 349 317 B / 6 215 行 / md5 `4FA010AEFF5DC90DEC3D899BEBF56E37` |
| 父包其余三件 | `op_host/radius.cpp` 22 801 B `3A9117F4CBEC71B55C9DC38203ABCD38`；`radius_tiling.h` 1 562 B `1036A15004028CF2B3069319C56A7618`；`tiling_key_radius.h` 3 430 B `AFADA4AE46BF3485043760DD0BD40BDE` |
| 本包 kernel | **349 631 B / 6 218 行 / md5 `3A0292C90A7BF014F611FA1F54DA87C3`** |
| 本包其余三件 | **与父包逐字节相同**（md5 同上） |
| 四件合计 | 377 424 B（父包 377 110 B ⇒ **+314 B**，< 390 KB） |

唯一变量（具体到行，行号为本包最终字节）：
1. `op_kernel/radius.cpp` L4060–4076：`RadiusCsrCidInt` 增加第 10 个参数 `const LocalTensor<int32_t> &dstA`，
   函数体内 `LocalTensor<int32_t> a = u.cidA;` → `a = dstA;`（**产出平面可指**）。
2. 同文件 L4524–4527：新增 `qidBase = cidBase + roundup8(npt)`（查询段起点 32 B 对齐），
   `cidCache` 容量判据加 `+8`（垫层）。
3. 同文件 L4562–4567（点侧）/ L4581–4586（查询侧）：`cidR = cidCache ? cidP[base] : u.cidA`
   → 传 `cidR` 给 `RadiusCsrCidInt` → 逐点标量**只读** `cidR`（原来的 `if (cidCache) cidP.SetValue(...)` 删除）。
4. 同文件 L4802 / L4867 两处 fail-open 重算调用补 `u.cidA` 实参（语义不变）；
   L4876 附近查询侧读取偏移 `cidBase + npt` → `qidBase`。

## 2. 为什么不是已封方向

- **不碰**：空间索引族、query-tile、写端攒批、8 槽行写、`MulAddDst`、fp16 打包、blockDim、`NB`、屏障数量、造表。
- **不新增**任何向量 op / 屏障 / DMA / UB 字节：向量链的 op 数与 `len` 逐字不变，只改最终 `Adds/Add` 的 dst 视图。
- **纯删除**：删掉的是一段逐元素 `SetValue`；新增的只有 1 个 `int32` 加法、1 个视图构造、1 个参数。
- 与 `v838`（`D1+D2` 常量长度向量写，判负 +8.4 µs）**形态无关**：本包不做任何"按行重排 (i,id) 对"的向量化。

## 3. 预登记判据（发炮前先写死）

基准 = `v2552-us4all` 13:42:33 那一发的 **c4 = 424.223 µs**（不是 c4census 的 `v2502` 421.185）。
`tbest(c4) = 77.606 µs`。

| 判据 | 结论 |
|---|---|
| `c4 ≤ 360 µs`（−15 %） | 赢，标量线继续 |
| `360 < c4 < 400` | 保留，继续挖标量 |
| `\|Δc4\| ≤ 3 %`（即 411.5 ~ 437.3） | **「标量不是可删的」，关线** |
| 任一格慢 > 5 % | 回滚（点明是哪格） |

**本包自己的预测（[UNVERIFIED]，未发炮）**：Δ = −4.17 次/查询 × 7.4 cycle/次 = **−30.9 cycle/查询**；
c4 每查询机身 = 424.223 µs × 1.814 GHz ÷ 189.6 查询/核 ≈ **4 056 cycle** ⇒ **−0.76 % ≈ −3.2 µs**（单格），
均分 **+0.009**。预期落在「`|Δ| ≤ 3 %` ⇒ 关线」那一支。
⚠️ 代码体积税：本包 **+314 B**（AGENTS §5-5：`+59 B` ≈ 0，`+2.5 KB` ⇒ 未碰的格慢 2~4 %）；
314 B 落在"≈0"一侧，但**它的符号可能与 −0.76 % 相抵** ⇒ 实际读数很可能就是噪声级。

## 4. 门禁读数（全部在本机跑完，包已成最终字节）

| 门 | 结果 |
|---|---|
| `build/v2202_suite/run_suite.py v2557-c4scalar` | **34/34 PASS**（`RESULT: PASS`；编译 15.13 s + 运行 2.28 s） |
| ↳ CSR 臂覆盖 | **11 条用例 `csr=40`**（40 核全进 `RadiusGlobalCSR`）：`csr-c4-d2k64-f32`、`csr-c4-n24k`、`csr-c4-m1600`、`csr-c5-d3k64-f32/f16/ign`、`csr-c3-d2k64-f16`、`csr-k32-d2-f32`、`csr-k16-d2-f16`、`csr-c6-k12-n8k`、`csr-c6-k10-n6k`，全 PASS |
| `build/uslean2/harness_uslean32.py v2557-c4scalar --bns=40` | **102/102 PASS**，逐核 `ok=B/B`、`Σnq == m` 全部 `==m`、`薄路 call=40` |
| `build/c4scalar/site_probe.py v2557-c4scalar`（c4 判题外形、bn=40、PC 级原子计数） | `ok=PASS`；**Σ站点 = 355 232 = 46.83 次/查询**（父包同机同参 **386 842 = 51.00**） |
| ↳ **删掉那个站点的真实执行计数** | **31 610 次/批 =（24 025 + 7 585）= 4.17 次/查询**，与"每批点数 + 查询数"**逐位相等** ⇒ 删的正是它，且 c4 上 100 % 命中（`cidCache=true`） |
| ↳ 新路真实执行计数 | 阶段 4 读 `cidP` 的点侧 24 025 + 查询侧 7 585 = **31 610 次/批**（`ok=PASS` 意味着新路写对了：若向量链没写进 `cidP`，阶段 4 读到的就是父包残留，golden 必不相等） |
| `build/halfgate/run_suite_half.py` | **本血统编不过**（`RadiusChainBatch<half>` 的 `CompareScalar` 掩码类型 `half` vs `float`，机器生成的 TU L2331/L4339）——**与本包改动无关，零鉴别力**，不记 FAIL/回归 |

c4 的 `bn=40` 修后站点表（前 9 名，`/query`）：

| 行 | kind | count | /query | 归属 |
|---|---|---|---|---|
| 4808 | GET | 24 025 | 3.17 | 阶段 4 点散射：`raw.GetValue(...x)`（同址出现 2 个站点） |
| 4811 | GET | 24 025 | 3.17 | 同上 y |
| 4839 | GET | 24 025 | 3.17 | 阶段 4 点散射：读 `cidP` 格号 |
| 4851 | SET | 24 025 | 3.17 | 阶段 4 点散射：游标 `cAccI.SetValue` |
| 4565 | SET | 24 025 | 3.17 | 阶段 2 直方图 `cAcc.SetValue` |
| 4567 | GET | 24 025 | 3.17 | 阶段 2 直方图 `cAcc.GetValue` 与 `cidR.GetValue`（两站点同址） |

⇒ 点侧散射 + 直方图（8 个点侧站点 = 25.4 次/查询）**就是剩下的大头 54 %**，它们是
`cAcc.SetValue(cid, cAcc.GetValue(cid)+1)` / `pSX.SetValue(pos, x)` 这种**数据相关散射**，
切削它们需要换算法（散射→聚集），不在本包范围。

## 5. 突变自检（新路必须有牙）

| 突变 | 结果 |
|---|---|
| **新路写出底址 `+1`（槽位错一位，非对称）**：`cidR = cidP[cidBase + pb0 + 1]` | **`ok=FAIL`**，246 899 token 不符（`q0[s0] got(-1,-1) gold(0,800)` 等）⇒ **变红，新路有牙** |
| ~~`qidBase += 1`（写读两边同步偏移）~~ | **`ok=PASS`**（`build/c4scalar/MUT_v2557_sym.txt`）—— 不是门禁漏检，而是**对称偏移语义等价**（写读都用同一 `qidBase`）⇒ **只有非对称破坏才算突变**，本包已按非对称形态复测 |

突变包用完即删（`ops/radius/v2557mut-c4scalar` 已不存在），不留在仓库里。

## 6. 风险（按量级排）

1. **32 B 对齐（真机 `ACL 507035`，本机 hostsim 不查）**：向量写按 32 B 落盘、不按 `calCount` 截断。
   本包把向量写的 dst 从"固定平面首址"改成"平面内偏移"，所以：`cidP` 基址 `oDD = oPJ + pcap*4`（16 KB 整数倍 ✓）、
   `cidBase = (gp+7)&~7` ✓、点段 `pb0 = k·pblk`，`pblk = 512`（8 的整数倍）✓、
   查询段 `qidBase = cidBase + roundup8(npt)` ✓ ⇒ **全部 8 个 int32 = 32 B 对齐**；
   并且给 `cidCache` 判据加了 `+8` 垫层，让点段尾部溢出（≤ 7 个 int32）落在垫层里而不是压到查询段首。
   **残余风险**：本机无法验证真机粒度行为 ⇒ 若真机报 507035，首选把垫层从 8 加到 16、或退回"写 `u.cidA` 再拷"。
2. **`cidCache` 阈值右移 8**：`npt+nq+8 <= pcap-cidBase`。对判题外形无影响（c4: 790 ≪ 4096；c5: 1 562 ≪ 2 048）；
   即使某外形被推过阈值，走的也是**同语义**的 fail-open 重算（父包已存在并天天在跑）⇒ 只影响性能不影响正确性。
3. **体积税 +314 B**：可能吃掉本包 −0.76 % 的大部分。这是**本包最可能的真实读数**（噪声级）。
4. **它买不到赢分支**：即便按满额兑现也只有 −0.76 %，离 −15 % 差 20 倍。这条线的天花板由 §0 的普查定死。

## 7. 复现命令

```
python -X utf8 -B build\v2202_suite\run_suite.py v2557-c4scalar
python -X utf8 -B build\uslean2\harness_uslean32.py v2557-c4scalar --bns=40
python -X utf8 -B build\c4scalar\site_probe.py v2557-c4scalar   # PC 级标量站点表（原子计数）
python -X utf8 -B build\c4scalar\site_probe.py v2523-c4dbl      # 同机同参基线
```
（`site_probe.py` 会把 `FPGATE_LAND` 的 `Cast`/`MulAddDst` 桩换成直通，否则表里会多出 190 万次假访问；
这个替换本身就是 Step 0 的发现。）

## 8. 完整报告

`build/c4scalar/REPORT_SCALAR.md`（归因账、候选 A–E 判决、Δµs/Δ均分、字节税、给主线的建议）。

## 9. sid

**未发**（本包没上过判题机；本文所有 Δ 都是 `[UNVERIFIED]`）。
