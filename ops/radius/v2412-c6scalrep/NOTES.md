# v2412-c6scalrep —— `!spOK` 臂「逐命中标量插入排序」的边际价目探针（**PASS 型仪器，不是优化包**）

> 一句话：把 `RadiusGlobalCSR` 里 **`else`（`!spOK`）臂的逐命中标量机械**（父包 L5245–L5346：
> 每命中一次 `u.hits.GetValue` + 插入排序 `rw.GetValue/SetValue` ×O(nhx·kk) + `pCN` 计数写回）
> **原封不动再跑一遍**，结果**全部丢弃**；34/34 逐字节相同是硬证。
> 判题机上的 Δµs = **这一段臂的边际价**，用来回答 lead 的收口问题：
> **c6 的 33–46 % 串行时间在不在这个标量臂里（若在，它就是全表最大单点缺陷）。**
> 门控**不加任何 `a.m`/`a.n`/`a.k` 谓词**，只靠臂自身的 `!spOK` 入臂条件 ⇒ c6 100 % 命中、c4 ≈1 % 命中，
> **天然双向对照**。预登记判据与读法见 §7（**发炮前已写死，读出不改**）。

---

## 0. 判读速览（先读这一页）

| 量 | 父包 `v2335-us4-fma` | 本包 `v2412` | Δ |
|---|---|---|---|
| c6 `总计`（40 核指令合计） | 76837 | 93416 | **+16579** |
| c6 其中 `GatherMask`（= 臂内查询数 Σnb） | 15712 | 30912 | **+15200** |
| c6 其中 `Duplicate`（= 臂内批数 B） | 8511 | 9890 | **+1379** |
| c6 其余 12 类原语 | — | — | **全 0**（逐项见 §5） |
| c6 `lane`/核 | 378923 | 413790 | **+34867** |
| c4 `总计` | 73428 | 73450 | **+22** |
| c4 `lane`/核 | 722992 | 723080 | **+88** |

**三条一句话结论（读判题之前就能写死）**

1. **`Δ总计 == ΔGatherMask + ΔDuplicate` 逐位成立**（c6：15200 + 1379 = 16579；
   c4：11 + 11 = 22），且 `ΔDuplicate = B`、`ΔGatherMask = Σnb`
   ⇒ **复跑的执行次数 = 设计里的次数**，不是"编译进去了没跑"。
2. **和 `v2411` 合起来把 `m` 精确分完（这是本包最强的一条自证）**：
   c6 `Σnb(v2411 的 spOK 臂) 32 + Σnb(本包 !spOK 臂) 15200 = 15232 == m = 15232`；
   c4 `7574 + 11 = 7585 == m = 7585`。**两条独立复跑一次不漏地把全部查询分成两半**
   ⇒ ① 两把尺子的门都精确；② c6 有 **99.79 %** 的查询走标量臂、c4 只有 **0.15 %**。
3. **`真标量` 计数器在**同一份父包代码**上三次跑出 20399 / 14914 / 20647（45.3 % / 33.1 % / 45.8 %）**
   ⇒ lead 简报里的"c6 `真标量` **33–46 %**"这个区间，**就是这台仪器自己的重复性**，不是两种机制。
   本包的 c4 读数甚至算出**负数**（`真标量 = -7048`，见 §5.2）⇒ 该计数器**只能当"有无"**，绝对量一律不报价。

> ⚠️ 因此本包的预登记预测是**两个通道分开写**的：向量通道可算（3.02 µs）、标量通道只能给区间（§6，§7 三档）。

---

## 1. 血统与文件

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2335-us4-fma`（父包 `op_kernel/radius.cpp` md5 `6c4387b2b496c7750af718932ce9b9d9`，6102 行） |
| 本包 kernel | md5 `4ba70c9a991bf9ff6be5b10a12e4cb80`，6158 行（+56 行 / +4361 B） |
| 唯一变量 | `op_kernel/radius.cpp` 里**一处**插入（§2.2），其余 3 个文件逐字节 = 父包 |
| 4 文件合计 | 372646 B（< 399 360） |
| 换行 / BOM / U+FFFD / 控制字符 | CRLF=0 / 无 / 无 / 无 |
| workspace | 0（host 未动，`GetWorkspaceSizes(1)[0] = 0` 原样，md5 与父包同） |
| 新增门 | **没有**。位置就是 `else`（`!spOK`）臂的第一句之前 ⇒ 门 = 臂自身的入臂条件 |
| 判题发炮 | **未发**（本包由 lead 决定发不发） |

---

## 2. 被复跑的那一段（**父包逐字**，行号 = 父包 raw-LF 行号）

### 2.1 整段：`!spOK` 臂（父包 L5244–L5349）

```
                    } else {
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                    uint64_t nh = 0;
                    // ===== [v2112 · QTAIL 对齐修复 ①] u.hits[0,96) 先整段铺 -1.0f =====
                    //   dst = u.hits（偏移 oHT，32 B 对齐）、长度 96 = 12*8（整 32 B）⇒ **严格合法**。
                    //   GatherMask 只写 [0, nh)，[nh, 96) 保持 -1.0f（与 spOK 臂
                    //   Duplicate(u.dd, -1.0f, w) 的既有做法逐字同构，v2091 起判题 8/8 在跑）。
                    //   ⇒ 下面 qsArm 臂里 Muls(..., -1.0f) 得到幽灵键 +1.0f、Cast 得到 payload -1，
                    //   **不再需要任何标量补尾 / V_S 等待**（那正是 v2109 撞 507035 的位置）。
                    //   qsArm 是批内不变量 ⇒ 本 if 与父包的分支结构同构，c4 / spOK 路径指令序列不变。
                    if (qsArm) {
                        Duplicate(u.hits.template ReinterpretCast<float>(), -1.0f, 96u);
                        PipeBarrier<PIPE_V>();
                    }
                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                               true, al, {1, 1, 0, 0}, nh);
                    PipeBarrier<PIPE_ALL>();
                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                    const int32_t nhx = (int32_t)nh;
                    int32_t cnt = 0;
                    if (qsArm && (nhx > 0) && (nhx <= 96)) {
                        // ===== [v2051 · TOP-2] 逐查询 96-lane 小排序：只排本条查询自己的命中 =====
                        //   = j 升序前 K 个 ⇒ 把这 `nhx` 个 j 自己排一遍就够了：
#ifdef RADIUS_PROBE
                        RadiusProbeHook(7, nhx);          // 探针：逐查询 96-lane 排序真执行（v=nhx）
#endif
                        const int32_t pad8 = (nhx + 7) & ~7;
                        cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                        const int32_t nc8 = (cnt + 7) & ~7;
                        LocalTensor<float> qkf = u.spB;                        // 键（-j），窗口 [0,128)
                        LocalTensor<int32_t> qpl = u.spB.template ReinterpretCast<int32_t>()[128];
                        Muls(qkf, u.hits.template ReinterpretCast<float>(), -1.0f, (uint32_t)pad8);
                        PipeBarrier<PIPE_V>();
                        // ===== [v2112 · QTAIL 对齐修复 ②] 毒值窗口 96 -> 128，两条标量尾 + 两次 V_S 全删 =====
                        //   父包在这里对 [nhx, pad8)（<= 7 lane）逐槽 SetValue 键/payload，前后各一次
                        //   V_S 等待。v2109 把同一段换成 Duplicate(u.hits[nhx], ...) 后 dst 起点 =
                        //   oHT + 4*nhx，nhx % 8 != 0（判题口径下约 87% 的命中数）时**不是 32 B 对齐**
                        //   ⇒ 910B 真机 ACL 507035。本包不在这里补任何东西：[nhx, pad8) 的键/payload
                        //   已由上面的 Duplicate(u.hits, -1.0f, 96) 预填好（Muls ⇒ 幽灵键 +1.0f，
                        //   Cast ⇒ payload -1），这里只需要把 [pad8, WIN) 铺 -1e30 毒值。
                        //   语义：真实键 = -j <= 0 **小于**幽灵键 +1.0f ⇒ 降序排序后前 g0q = pad8 - nhx
                        //   对全是幽灵，真实命中的**原始 j 升序**落在 [g0q, pad8)，毒值落在 [pad8, WIN)。
                        //   ⇒ Gather 的基址右移 8*g0q B（off8 与 pbase 的偏移单位都是字节：见
                        //   RadiusSortCalib 里 pbase 只取 0/4、off8[i] = 8*i，4 B = 跳过键槽）。
                        //   窗口取 128 而非 96：nhx <= kk 时 [cnt, nc8) 要读到第 2*pad8 - nhx 对，
                        //   nhx = 89..96 时 = 103 > 96（越出 96 对合并结果）⇒ 128 窗口恒有界（<= 110 < 128）。
                        Duplicate(qkf[pad8], -1.0e30f, (uint32_t)(128 - pad8));
                        Cast(qpl, u.hits.template ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)pad8);
                        PipeBarrier<PIPE_V>();
                        Duplicate(qpl[pad8], (int32_t)-1, (uint32_t)(128 - pad8));
                        PipeBarrier<PIPE_V>();
                        const int32_t g0q = pad8 - nhx;                        // 幽灵数（= Gather 基址右移的对数）
                        LocalTensor<float> qs3 = u.spA;                        // Sort32 出（4 组 * 64 lane）
                        Sort32(qs3, qkf, qpl.template ReinterpretCast<uint32_t>(), 4);
                        PipeBarrier<PIPE_V>();
                        LocalTensor<float> qm3 = u.spB[256];                   // MrgSort 出（128 对 = 256 lane）
                        uint16_t qcl[4] = {32u, 32u, 32u, 32u};
                        uint32_t qsn[4] = {0u, 0u, 0u, 0u};
                        MrgSortSrcList<float> qsl(qs3[0], qs3[64], qs3[128], qs3[192]);
                        MrgSort<float, false>(qm3, qsl, qcl, qsn, (uint16_t)15u, 1);
                        PipeBarrier<PIPE_V>();
                        Gather(rw, qm3.template ReinterpretCast<int32_t>(),
                               u.off8.template ReinterpretCast<uint32_t>(),
                               spPbase + (uint32_t)(8 * g0q), (uint32_t)nc8);
                        //   [cnt, nc8) 的 -1 已天然成立，分三种情形（逐条可查）：
                        //     ① nhx <= kk ⇒ cnt = nhx、nc8 = pad8，读到的是 [pad8, 128) 毒值槽 ⇒ -1；
                        //     ② nhx > kk 且 !kW ⇒ kk8 == kk ⇒ nc8 == cnt，**根本没有填充槽**；
                        //     ③ 仅 kW 且 kk8 > kk 会读到真实命中，才需标量补 —— 而 kW 档
                        //        （c6：n <= 8192、C = 1024）的池 al64 < 512，qsArm 门恒不成立。
                        //   ⇒ 保留这条带守卫的标量尾只为「③ 若将来可达」时不破语义，判题路径上永不执行。
                        if ((nc8 > cnt) && (nhx > (int32_t)kk)) {
                            SetFlag<HardEvent::V_S>(0);
                            WaitFlag<HardEvent::V_S>(0);
                            for (int32_t t = cnt; t < nc8; ++t) { rw.SetValue((uint32_t)t, (int32_t)-1); }
                        }
                    } else {
#ifdef RADIUS_PROBE
                    if (qsArm) { RadiusProbeHook(4, nhx); }
#endif
                    for (int32_t t = 0; t < nhx; ++t) {
                        const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));
                        if (a.ignSame && (int64_t)jj == qi) { continue; }
                        if (cnt >= (int32_t)kk) {
                            if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
                            int32_t p = (int32_t)kk - 1;
                            while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                        } else {
                            int32_t p = cnt;
                            while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                            ++cnt;
                        }
                    }
                    }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                    }   // tq
                    }   // !spOK（qsArm / 标量路各自在批内补 -1，无需批尾二次 V→S）
```

**这一段里有两个子分支**，本包只复跑**后一个**（标量插入排序）：

| 子分支 | 条件 | 本包 | 判题 c4/c6 上可达性 |
|---|---|---|---|
| TOP-2 向量路 | `qsArm && nhx>0 && nhx<=96`（`qsArm = qsWant && spCal && spLeg96!=0`，`qsWant` 要求 `al64 >= 512`） | **未复跑** | **不可达**：c6 `al64 = 64`、c4 `al64 ≈ 256`，都 `< 512` ⇒ `qsWant == false` |
| 标量插入排序 | 其余全部 | **复跑（本包靶心）** | c6 = 主路径；c4 只在 11 个 1 查询批上 |

为什么 TOP-2 路不复跑：它写 `u.spA/u.spB/u.off8`（**排池活数据**，父包 L5298–L5309 的 `Sort32`/`MrgSort`/`Gather`
都落在这里），复跑必须另开 ≥ 640 lane 的缓冲区，那是**另一个变量**；且它在 c4/c6 上**恒不可达**（上表），
复跑它对 lead 的问题零贡献。⇒ 本包对 c3/c5（`al64 ≥ 512` 且 `qn < 8` 的档）**不报价**（§9 第 4 条）。

### 2.2 插入的复跑代码（逐字，`[v2412 · SCALREP]`）

```
                    // ===== [v2412 · SCALREP] `!spOK` 臂「逐命中标量插入排序」的复跑（结果全丢）=====
                    //   门控 = **本臂自身的入臂条件**（位置即门），不加任何 a.m/a.n/a.k 谓词：
                    //     · c6：`al64 = 64 < 512` ⇒ `qsWant == false` ⇒ `qsArm == false`，`spOK == false`
                    //           ⇒ 100 % 命中 ⇒ 正向定价；
                    //     · c4：`al64 = 256 < 512` 且 `spOK == true` ⇒ 本臂 0 % 命中 ⇒ 负向对照。
                    //   落点全是死亡数据（逐字节相同的算术见 NOTES §3）：
                    //     · 压实输出 → `u.dd[tq*as)`；`CompareScalar` 之后 `dB` 已死（父包自己的 spOK 臂
                    //       就在同一位置 `Duplicate(u.dd, -1.0f, w)` 整段重铺），下一批距离链再铺一遍；
                    //     · 排序工作区 → `u.tmp[tq*kk8)`（`tB`，距离链之后死亡）；
                    //     · `pCN[qi] = cnt` 同址同值（幂等）。
                    //   未复跑：`qsArm` 的 TOP-2 向量子路径（它写 `u.spA/u.spB` = 排池活数据，
                    //   要复跑必须另开≥640 lane 缓冲；且判题 c4/c6 上 `al64 < 512` ⇒ 恒不可达）。
                    {
                        Duplicate(u.tmp.template ReinterpretCast<int32_t>(), (int32_t)-1,
                                  (uint32_t)(nb * kk8));
                        PipeBarrier<PIPE_V>();
                        for (int32_t tq2 = 0; tq2 < nb; ++tq2) {
                            const int64_t qi2 = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq2));
                            uint64_t nh2 = 0;
                            LocalTensor<int32_t> hit2 =
                                u.dd[(uint32_t)(tq2 * as)].template ReinterpretCast<int32_t>();
                            GatherMask(hit2, u.ppj.template ReinterpretCast<int32_t>(),
                                       u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq2 * as) / 32)],
                                       true, al, {1, 1, 0, 0}, nh2);
                            PipeBarrier<PIPE_ALL>();      // V→S：压实列表与 `nh2` 可见（与真臂同构）
                            LocalTensor<int32_t> rw2 =
                                u.tmp.template ReinterpretCast<int32_t>()[(uint32_t)(tq2 * kk8)];
                            const int32_t nhx2 = (int32_t)nh2;
                            int32_t cnt2 = 0;
                            if (!(qsArm && (nhx2 > 0) && (nhx2 <= 96))) {
                                for (int32_t t2 = 0; t2 < nhx2; ++t2) {
                                    const int32_t jj2 = (int32_t)RadiusBitsToFloat((uint32_t)hit2.GetValue((uint32_t)t2));
                                    if (a.ignSame && (int64_t)jj2 == qi2) { continue; }
                                    if (cnt2 >= (int32_t)kk) {
                                        if (jj2 >= rw2.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
                                        int32_t p2 = (int32_t)kk - 1;
                                        while (p2 > 0 && rw2.GetValue((uint32_t)(p2 - 1)) > jj2) {
                                            rw2.SetValue((uint32_t)p2, rw2.GetValue((uint32_t)(p2 - 1)));
                                            --p2;
                                        }
                                        rw2.SetValue((uint32_t)p2, jj2);
                                    } else {
                                        int32_t p2 = cnt2;
                                        while (p2 > 0 && rw2.GetValue((uint32_t)(p2 - 1)) > jj2) {
                                            rw2.SetValue((uint32_t)p2, rw2.GetValue((uint32_t)(p2 - 1)));
                                            --p2;
                                        }
                                        rw2.SetValue((uint32_t)p2, jj2);
                                        ++cnt2;
                                    }
                                }
                            }
                            pCN[(uint32_t)qi2] = (float)(int32_t)cnt2;
                        }
                        PipeBarrier<PIPE_ALL>();          // 复跑的 S 写/读 全部收口后再进真臂
                    }
```

插在 `} else {`（L5244）与 `for (int32_t tq = 0; tq < nb; ++tq) {`（L5245）之间 ——
**这一行就是"臂的门"**，所以整块代码不需要任何新谓词。

---

## 3. 为什么 34/34 逐字节相同（**结构性证明**，不是"跑了一遍没炸"）

| 复跑写入的东西 | 谁把它抹掉 / 为什么等价 |
|---|---|
| `Duplicate(u.tmp→int32, -1, nb*kk8)` | `u.tmp`（=`tB`）只被距离链当临时量（父包 L5134 `tB = u.tmp`、L5148–L5159 `Adds/Mul/Add`），**链后即死**；`w = nb*as` ≤ `pcap = 4 096` 是父包既有不变量，`nb*kk8` 是父包 L5215 对 `u.row32` 用过的同一个长度 ⇒ 不越界 |
| `GatherMask` 压进 `u.dd[tq*as, …+al)` | `as ≥ al`（父包 L5124）⇒ 不越槽；`CompareScalar`（L5213）之后 `dB` **已死**，**父包自己的 `spOK` 臂就在同一位置用 `Duplicate(u.dd, -1.0f, w)` 把整个 `u.dd` 重铺**（L5221）⇒ 这是父包自证过的死区；下一批距离链再整段重铺 `[0, w)` |
| 标量读 `hit2.GetValue(t2)` / `rw2.GetValue/SetValue` | 全部落在上面两块死区里；`rw2` = `u.tmp[tq*kk8]`，父包此后只在**互斥分支**里再碰 `u.tmp`（L5376 的 halo 臂、L5587 的汇总段），两者都不在本批路径上 |
| `pCN[qi2] = (float)(int32_t)cnt2` | `qi2` 取自同一份 `u.qif`（复跑没动它）、输入全同 ⇒ `cnt2 == cnt` ⇒ **同址同值**（幂等重写） |

**死区算术（逐字来自父包布局）**

- `u.dd` = `[oDD, oTM)` = `[111 616, 127 840)` B = 16 224 B = **4 056 float**；父包 `pcap = 4 096` 是它的容量口径，
  槽宽 `as ≥ al`、`nb*as = w ≤ pcap` ⇒ 复跑的 `al` 长写入**永远落在父包自己写过的同一槽内**。
- `u.tmp` = `[oTM, oMK)` = `[127 840, 144 064)` B = 16 224 B = **4 056 float**，同一个不变量。
- 父包在**同一个 `while (q < qm)` 批次里**、`!spOK` 臂之后紧接着 `PipeBarrier<PIPE_ALL>()`（L5350）
  再进整行写回；随后 `q += nb` 回循环头、距离链第一句就重铺 `u.dd`/`u.tmp` 的 `[0, w)`。
  ⇒ 复跑写进去的东西**一个 lane 都活不过一批**。
- 该 `if (real > 0) { … }` 块在 L5375 关闭，**块内 `u.dd`/`u.tmp` 无后续读者**；
  其后 `else if (real > 0 && useHalo)`（L5376）是**互斥分支**，L5509 起的 `u.dd` 用法是
  `DataCopyPad(u.dd, gCN[q0], …)` **从 GM 重新装载**（不依赖旧内容）。⇒ 没有跨阶段残留。
- `al ≤ nmax = 1 024`、`nb ≤ TbB ≤ 16`、`kk8 = rst`、`w ≤ pcap` 全是父包既有不变量，复跑一个字都没放宽
  ⇒ **没有新的越界面**（与 `v2403`/`v2411` 同一套论证）。

---

## 4. 口径表：**复跑了什么、跳过了什么**

| `!spOK` 臂的构件 | 本包处理 | 依据 |
|---|---|---|
| ① 每查询 `qif` 标量回读（`u.qif.GetValue(q+tq)`） | **复跑** | 逐查询串行机械的入口 |
| ② `GatherMask(u.hits, …)` 压实（把命中点号压成紧凑表） | **复跑**（落点换成 `u.dd` 死槽） | 臂内的唯一向量 op |
| ③ `PipeBarrier<PIPE_ALL>()`（V→S） | **复跑** | 每查询一次，串行化的实际代价 |
| ④ 逐命中 `hits.GetValue` + 插入排序 `rw.GetValue/SetValue` | **复跑**（**本包靶心**） | c6 的 33–46 % 就声称在这里 |
| ⑤ `pCN[qi] = cnt`（GM 标量存） | **复跑**（同址同值） | 每查询一次 GM 写 |
| ⑥ TOP-2 向量路（`Sort32`+`MrgSort`+`Gather`） | **跳过** | `al64 ≥ 512` 才可达；c4/c6 恒不可达（§2.1） |
| ⑦ 批尾整行写回（`Cast` + flag + `DataCopyPad`） | **跳过** | 已由 `v2411-c4hitrep` 单独复跑定价（未发） |
| ⑧ 距离链 / `CompareScalar` / 点 DMA / 建表 / 池排序 | **跳过** | 已有专包或已闭线 |

---

## 5. 自证：Δ 全表

### 5.1 逐原语（确定性计数器，可直接当证据）

| 原语 | c4 父 | c4 本包 | Δ | c6 父 | c6 本包 | Δ |
|---|---|---|---|---|---|---|
| `Adds` | 27391 | 27391 | 0 | 39602 | 39602 | 0 |
| `GatherMask` | 7585 | 7596 | **+11** | 15712 | 30912 | **+15200** |
| `Duplicate` | 7871 | 7882 | **+11** | 8511 | 9890 | **+1379** |
| `Add` | 9998 | 9998 | 0 | 6162 | 6162 | 0 |
| `Mul` | 2368 | 2368 | 0 | 3004 | 3004 | 0 |
| `CmpScalar` | 1064 | 1064 | 0 | 1382 | 1382 | 0 |
| `Gather` | 5148 | 5148 | 0 | 888 | 888 | 0 |
| `Sub` | 1607 | 1607 | 0 | 562 | 562 | 0 |
| `Maxs` | 1527 | 1527 | 0 | 402 | 402 | 0 |
| `Mins` | 1527 | 1527 | 0 | 402 | 402 | 0 |
| `Muls` | 2334 | 2334 | 0 | 164 | 164 | 0 |
| `MrgSort` | 3721 | 3721 | 0 | 32 | 32 | 0 |
| `Sort32x4` | 1167 | 1167 | 0 | 8 | 8 | 0 |
| `Cast` | 120 | 120 | 0 | 6 | 6 | 0 |
| **`总计`** | **73428** | **73450** | **+22** | **76837** | **93416** | **+16579** |

- `Δ总计`（c6）= 16579 = `ΔGatherMask` 15200 + `ΔDuplicate` 1379 **（零余项）**；
  `Δ总计`（c4）= 22 = 11 + 11 **（零余项）**。
- **物理含义**：`ΔDuplicate = 1379` = 进入臂的**批数 B**（每批一句 `Duplicate`）；
  `ΔGatherMask = 15200` = 臂内**查询总数 Σnb**（每查询一句）。
  ⇒ 反解几何量：`B/核 = 34.475`、`Σnb/核 = 380.00`、`nb 均值 = 11.022`（与形状普查的 `nb̄ = 11.02` 独立吻合）。

### 5.2 `真标量` 通道：**只能当"有无"，且本包当场证明它不可当价**

| 读数 | c4 | c6 |
|---|---|---|
| 父包 `真标量`（次/核） | 2229 | 20399 |
| 本包 `真标量`（次/核） | **-7048**（**负数** ⇒ 算术上不可能） | 20647 |
| 父包 `真标量` 占实测 | 2.2 % | 45.3 % |
| 本包 `真标量` 占实测 | -6.8 % | 45.8 % |

`真标量 = get + set − gl`，其中 `gl`（`Gather` 铺的 lane 数）是**从另一个计数器扣的**，三个量都是
非原子 `[LOCAL COUNT]`。**本包 c4 直接算出 −7048 次** ⇒ 这条减法在 `!spOK` 臂多跑一遍之后**连符号都不保**。

⇒ 纪律（`DOCTRINE_1204.md` §4 carrier #25）在此**被本包自己复核了一次**：
`真标量` 只能回答"**这一臂是不是标量臂**"（c6 45.8 % vs c4 -6.8 %，方向明确），
**绝不能拿它的绝对量当价**。lead 简报里的 `33–46 %` 区间，正是三次同码读数
（20399 / 14914 / 20647 = 45.3 % / 33.1 % / 45.8 %）的散度，
**不是**两种机制的区别。

### 5.3 与 `v2411` 的 `m` 分区对账（**本包最强的一条**）

| 格 | `m` | `v2411` 复跑到的 Σnb（`spOK` 臂） | 本包复跑到的 Σnb（`!spOK` 臂） | 和 | 判 |
|---|---|---|---|---|---|
| c4 | 7585 | 7574 | 11 | **7585** | = `m` ✓ |
| c6 | 15232 | 32 | 15200 | **15232** | = `m` ✓ |

两个包各自独立、门控不同、代码不同，却把全部查询**一次不漏地分成两半** ⇒
① 两把尺子的门都精确（没有漏跑、没有重跑，也没有跑到别的格）；
② c6 走标量臂的查询占 **99.79 %**、c4 占 **0.15 %**（这就是"天然双向对照"的定量版）；
③ **顺手纠正 `v2411` §5 的一处归因**：它把 c4 缺的 11 条写成"走 halo 臂"，但本包在这 11 条上量到了
`GatherMask`/`Duplicate` 各 +11 ⇒ 它们是走 **`!spOK` 臂**；`m` 分区精确闭合
（7574 + 11 = 7585）同时说明 **c4/c6 的 halo 臂在这两个判题形状上一条都没走**。

---

## 6. 价目：两个通道分开报

### 6.1 向量通道（**可算**，确定性）

`Δlane`（c6）= **+34867 /核**。按 lane 模型 `GatherMask` 每查询吃 `al` lane、`Duplicate` 每批吃 `w = nb*kk8` lane：

| 项 | 算式 | lane/核 |
|---|---|---|
| 复跑 `GatherMask` | Σnb/核 380.00 × `al`(64) | 24320 |
| 复跑 `Duplicate` | B/核 34.475 × `nb̄`11.022 × `kk8`(24) | 9120 |
| 小计（模型） | | **33440** |
| 实测 `Δlane` | 日志逐位 | **34867**（残差 +4.1 %，**反解 `al` 加权均值 67.8**） |

⇒ 向量通道 = 34867 × 0.156 = **5439 cycle/核** = **3.02 µs**（÷ 1802 cycle/µs）。
**这是本包 Δ 的物理下限**：即使标量通道完全免费，判题机上也该看到 ≥ 3 µs。
（残差 +4.1 % 说明有一部分 cell 的 `al64` 是 128 档而非 64 档，与"`al64 ≤ 512` 的稀疏池"自洽。）

### 6.2 标量通道（**不可算**，只能给区间）

这一臂的标量工作量 = **父包这一臂自己的标量工作量**（同一段代码、同一份输入、同一条路径 ⇒ 逐字同构）。
§5.2 那三个**同码**读数（父包 / `v2411` / 本包）给出区间 `[110364, 152788]` cycle/核：

```
标量通道 ∈ [110364, 152788] cycle/核 ÷ 1802 = [61.2, 84.8] µs
⇒ 预期 Δ_c6 ≈ 向量 3.02 + 标量 [61.2, 84.8] = **[64.3, 87.8] µs**
```
（上界 87.8 µs 占 c6 基线的 47.7 %，比 lead 简报的 46 % 上端略高
—— 因为它是"三次读数里最大那次 + 向量地板"，而**这个数来自一个自己会漂 12 个百分点的计数器**，
所以它只是登记的预期，不是证据。）

### 6.3 价值折算（四步法：比值 → ÷0.405465 → +1 → 100÷）

`v2396` 窗：c6 基线 184.054 µs、`tbest` 30.991 µs ⇒ 现 5.94×、18.54 分。

| 情形 | 省 | c6 余 | 倍数 | 单格分 | 单格 + | 均分 + |
|---|---|---|---|---|---|---|
| 删整段（含向量地板） | 87.8 µs | 96.2 µs | 3.11× | 26.35 | **+7.81** | **+0.98** |
| 只兑现标量通道 | 84.8 µs | 99.3 µs | 3.20× | 25.83 | +7.29 | +0.91 |
| lead 简报的 33 % 档 | 33 % | 123.3 µs | 3.98× | 22.70 | +4.16 | +0.52 |

（lead 简报写"单格 +7 分、均分 +0.88"；按上式逐格复算是 **+7.3 ~ +7.8 分 / 均分 +0.91 ~ +0.98**，
差在 `tbest` 取值与是否扣向量地板。**报账以本表为准**，因为每一步都能复算。）

### 6.4 继承 `v2411` 的 c6 写回单价：**Tag `[待验]`**

`v2411` 的 c6 列 Δ 只有 35 条（`spok=2` ⇒ 样本 = 3 个 `spOK` 批），据此反解

```
单次写回发射价 = 4.73 × Δ_c6(µs)   [cycle/次]      ← 4.73 = 1 802 ÷ (15 232 / 40)
```
**`[待验]`**，且它成立的前提是"`v2411` 的块 B（批尾整行写回）真的在 c6 上跑了" ——
自证只有"c6 列 Δ 非零、样本 = 3 批"这一点（§5.3 那条对账把 32 条 `GatherMask`
记在 c6 的 `spOK` 臂上，说明块 B 在那 3 批里确实跑过，但**样本极小**）⇒ 该单价**不许当 c6 的常数**。
本包不给它加减任何东西，只把它原样带过来。

---

## 7. 预登记判据（**写于发炮之前，不可改**）

### 7.1 lead 的否证开关（逐字保留）

> 若判题机读出 **c6 `Δ ≤ +5 µs`** ⇒ "33–46 % 的标量读数"不可信（非原子计数器又一次骗人）
> ⇒ **`真标量` 整族从决策链里永久剔除**。

### 7.2 我把它落成三档（**注意 +3 µs 是向量通道的地板，不是 0**）

| 档 | c6 读数 | 结论（写死） |
|---|---|---|
| A | **Δ ≥ +40 µs** | 标量臂确实占 ≥ 22 % ⇒ **全表最大单点缺陷成立** ⇒ 立刻建"砍掉它"的建设性包（**必须成对减**，见 §9 第 1 条） |
| B | **+5 < Δ < +40 µs** | 标量机械**真实但被高估 ≥ 2×**（S 与 V 有重叠）⇒ 方向保留、钱按实测重估，`真标量` 的绝对量永久降级 |
| C | **Δ ≤ +5 µs** | **lead 的否证开关命中** ⇒ `真标量` 整族永久剔除；且结论变成"c6 的串行时间不在逐命中标量排序里" ⇒ 串行机械假设**整体需要重写**（下一个怀疑对象是池排序/建表/点扫描） |

**为什么阈值是 +5 而不是 +1**：本包自己的向量通道地板就有 **3.02 µs**（§6.1）。
⇒ `Δ ∈ [+3, +5]` **不算标量成本**，只是复跑本体在跑；把它读成"标量很便宜"是错读。
这一条是**发炮前**写的，防的是事后把 `+4 µs` 说成"标量几乎免费"。

### 7.3 双向对照表（**c4 是负对照，也是门的自检**）

| 观测 | 结论（写死） |
|---|---|
| c6 落 A **且** c4 `Δ ≤ +2 µs` | 门精确 + 标量读数成立 ⇒ 建建设性包 |
| c6 落 C **且** c4 `Δ ≤ +2 µs` | 门精确 + 标量读数证伪 ⇒ 剔除 `真标量` 族 |
| **c4 `Δ > +2 µs`** | **门漏了**：c4 只进臂 11 次（11/40 = 0.275 查询/核），2 µs 折合 13105 cycle/查询 —— 物理不可能 ⇒ 复跑跑到了臂外 ⇒ **整包读作负结论**，先查插入点 |
| c6 `Δ ≈ 0`（连向量地板都没有） | 复跑**没执行**（编译期被优化掉/没上机）⇒ 先查 `Δ总计` 是否 +16579；若不是，本包 `[INVALID]` |

### 7.4 判题后必写的三条

1. 原始 `Δµs`（c4/c6；并给按 `v2396` 窗 +3 % 修正的版本，**判档用未修正值**）；
2. 落在 §7.2 哪一档、§7.3 哪一行；
3. `Δ_c6` 与向量地板 3.02 µs 的差 = **标量通道的实测价**（这是本包唯一的"新知识"）。

### 7.5 预登记的"撞车"预言（lead 要求，**必须留在这里**）

`v2411` 预登记 c4 ∈ **[+19.4, +37.8] µs**（逐命中机械 + 写回）；`v2403-recheckrep` 预登记 c4 ≈ **+20 µs**（距离链）。
**两者数值撞在一起，但量的是完全不同的两段** —— 这不是设计错误，是**必须预登记的巧合**：

> 若两发**都**落在 +20 µs 附近 ⇒ 两段之和 ≈ 40 µs，
> 而 lead 的价目桶是 **`27 350 cycle/批 × 26.32 批/核 = 719 852 cycle/核 ≈ 399 µs`（≈ c4 的总时长）**，
> ⇒ 40 µs 只占 **10 %**，其中任何一段**再加一遍都不崩** ⇒
> **结论：那个"每批 27 350 cycle"的桶装的是"能重叠的发射"（流水余量），不是逐项相加的主成本。**
> 这条**现在写死**：事后若真读到两个 ≈+20 µs，不许说成"巧合/同一个机制"，也不许说成"发现了主成本"。

---

## 8. 与 `v2394-c4stage5` 的恒等式（lead 要求的强制自检，**含先验警告**）

`v2394-c4stage5` **已于 2026-12-04 10:55 发过炮**，它跳过整个阶段 5/6。记

```
T_base − T_2394 = T_stage56                （定义，T_base 取同窗口基线）
T_stage56 ≥ Δ_v2411                        （v2411 只复跑 stage56 的子集）
T_stage56 ≥ Δ_v2412(若真能在 c4 上量到)      （本包在 c4 上进臂 11 次 ⇒ 贡献 ≈ 0，不构成约束）
```

- **先验警告（写死，防误读）**：`v2394` 的运行期门是 **`a.n ∈ [16384, 24576) ∧ n != 16385`**。
  c4 的 `n = 24 025` 落在这个窗口**内** ⇒ 门**应当**在 c4 上成立。
  ⇒ **若 `v2394` 的 reads 里 c4 是 `WA` / 空读数，那是"空炮"而不是"阶段 5/6 免费"**：
  **先看 `status`，再看数字**；`T_stage56 = 0` 这种读数在任何解释之前都必须先排除空炮。
- 反证条件（沿用 `v2411` §8）：若 `T_2394 > 150 µs`（序言+收尾 > 36 %），则"四段切片各 2.4 %"这套读数体系
  与 `v2403`/`v2411` 的**本机估算**都必须重新解读。

---

## 9. 不许外推的地方（写死，防止下一班误用）

1. **别把 Δ 直接当"删掉就省这么多"**：复跑价是**边际**价。真删这一段会级联 —— `cnt` 从哪来？
   下游 `Cast`/整行写回依赖 `u.row32` 的内容。⇒ 建设性包**必须成对减**（删段 + 补 `cnt` 来源），
   **本仓已经因为"直接删段落"级联炸过，不许再来一次**。
2. **别把 c4 的读数当 c4 的价**：c4 只进这一臂 11 次 / 11 批（0.15 %）⇒ c4 的 Δ 只能当**门的自检**。
3. **别用 `真标量`/`get+set`/`gl`/`spok`/`gmsk`/`dc` 报账**：全是非原子 `[LOCAL COUNT]`。
   本包 c4 的 `真标量` 算出**负数**是硬证据（§5.2）。只许用 `总计` / `lane` / 逐原语 / PASS / 真实 µs。
4. **别把本包的 Δ 用到 c3/c5**：那两档 `al64 ≥ 512`，`qsArm` 可能为真 ⇒ 臂内还有 TOP-2 向量路（§2.1），
   而本包**没有复跑它** ⇒ 对 c3/c5 是**低估**，且低估量未知。
5. **别从 Δ 里反解"每命中一次"的单价**：Δ 是**整臂一价**（含 `qif` 回读、压实、V→S、插入、`pCN`）。
   要拆"每次命中"必须再造一个只复跑插入排序的包；本包不做这个分解，也不许事后用 `/nhx` 除出来。
6. **`kk8`/`al`/`w` 的均值是反解值**，逐批波动 ±30 % 以上（§6.1 的残差 +4.1 % 就是它的影子）。

---

## 10. 门禁原始输出（**四道全绿**）

### 10.1 ① `run_suite.py v2412-c6scalrep` ⇒ 34/34 PASS

```
================================================================================================================
[v2202_suite] v2412-c6scalrep —— g++ 整文件编译 + 朴素全量扫 golden 逐字节对拍
  shim :build/v2202_suite/shim_sort.h
  golden: tools/radius_ref.py  单批(bx=by=1) 用 closed-attr-global-scan（= 朴素全量扫，题面契约）；
           多批按 `build/v2187_verify.py::cell_of` 由**判题读数反解**出的同一套规则取格：
           bx>1 ⇒ wrap-attr-global-scan（全量池、扫描序从 ptr_x[b] 起绕回）；
           by>bx ⇒ wrap-...+beyondclamp（b>=Bx 的查询钳到末个 x 批）。
================================================================================================================
编译: OK  9.27 s  (_v2412-c6scalrep.exe)
单元自检: PASS  (0.38 s 编译 + 0.14 s 运行)
csr-c4-d2k64-f32         b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0    173 ms
csr-c4-d2k64-f32         b40 PASS  closed sort32=237   mrg=1013  calib=40   spOK=117  poolG=117  csr=40    65 ms
csr-c4-n24k              b40 PASS  closed sort32=478   mrg=1672  calib=40   spOK=358  poolG=358  csr=40    94 ms
csr-c4-m1600             b40 PASS  closed sort32=460   mrg=916   calib=38   spOK=346  poolG=346  csr=40    75 ms
csr-c5-d3k64-f32         b40 PASS  closed sort32=232   mrg=1073  calib=29   spOK=87   poolG=87   csr=40    64 ms
csr-c5-d3k64-f16         b40 PASS  closed sort32=212   mrg=1024  calib=28   spOK=72   poolG=72   csr=40    63 ms
csr-c5-d3k64-ign         b40 PASS  closed sort32=230   mrg=1131  calib=31   spOK=75   poolG=75   csr=40    68 ms
csr-c3-d2k64-f16         b40 PASS  closed sort32=348   mrg=2099  calib=40   spOK=228  poolG=228  csr=40    60 ms
csr-k32-d2-f32           b40 PASS  closed sort32=266   mrg=968   calib=40   spOK=146  poolG=146  csr=40    57 ms
csr-k16-d2-f16           b40 PASS  closed sort32=369   mrg=1530  calib=40   spOK=249  poolG=249  csr=40    55 ms
csr-c6-k12-n8k           b40 PASS  closed sort32=838   mrg=1294  calib=38   spOK=724  poolG=724  csr=40    74 ms
csr-c6-k10-n6k           b40 PASS  closed sort32=644   mrg=1130  calib=40   spOK=524  poolG=524  csr=40    66 ms
rej-d3-m512              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     81 ms
rej-kw-m512              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     69 ms
c1-d3k8-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     46 ms
c1-d3k8-f32              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     46 ms
c3-d2k64-f16             b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     34 ms
c4-d2k64-f32             b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     54 ms
c5-d3k64-f16             b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     47 ms
c6-d2k8-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     33 ms
c7-d3k8-f16              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     28 ms
c7-d3k8-f16              b40 PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     29 ms
k5-d2k5-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     29 ms
ign-same-d2k16           b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     51 ms
dense-d3k64-f16-fullk    b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     39 ms
dense-d2k8-f32-fullk     b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     35 ms
nohit-d2k8-f32           b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     32 ms
r0-d2k8-f32              b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     31 ms
bigpool-d2k64-f32        b1  PASS  closed sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     61 ms
c8-d2k8-f16-by2          b1  PASS  wrap+ sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     31 ms
c2-d2k8-f32-bx2by2       b1  PASS  wrap sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     36 ms
c2-d2k8-f32-bx2by2       b20 PASS  wrap sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     36 ms
k64-d3-f32-seg           b1  PASS  wrap sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     42 ms
c8-ign-d2k8-f16-by2      b1  PASS  wrap+ sort32=0     mrg=0     calib=0    spOK=0    poolG=0    csr=0     41 ms
----------------------------------------------------------------------------------------------------------------
用例 34/34 PASS
排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个
最强一发: csr-c3-d2k64-f16         Sort32 348 次 / 185920 proposal；MrgSort 2099 次 / 505920 proposal
单元自检(Sort32/MrgSort 语义, 绕过 kernel): PASS  编译 0.38 s + 运行 0.14 s
总编译 9.66 s + 总运行 1.99 s
RESULT: PASS
```

### 10.2 ② 逐字节相同（`--keep` 34 个 dump，父子逐文件比）

```
[v2335-us4-fma] 用例 34/34 PASS | 排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个 | RESULT: PASS
  父包 dump 已存 34 个 → build\v2412_base_out
[v2412-c6scalrep] 用例 34/34 PASS | 排序链覆盖: Sort32>0 的用例 11 个；MrgSort>0 的用例 11 个；RadiusSortPoolG>0 的用例 11 个 | RESULT: PASS
  本包 dump 34 个
------------------------------------------------------------------------------------------------
  逐字节比较：34 个 dump，不同 0 个
RESULT: BYTE-IDENTICAL —— v2412-c6scalrep
```

### 10.3 ③ `laneprobe.py v2412-c6scalrep`（c4/c6 逐原语；父包同窗读数见 `build/v2412_parent_lp.txt`）

```
[shim] 算术 8 处 +     ++g_n_gath;   // /     ++g_n_vec; ++g_n_cmp; /     (void)srcMode; ++g_n_vec /     ++g_n_vec; ++g_n_cvi; / ArithProgression + TXT 4 处
[build] D:\cann_gcc_2026_mfg\build\v2202_suite\_out\_lane_v2412-c6scalrep.exe  (517971 B)
case                         ok             lane        vec lane/vec    lane/n lane/(q*n)
c4-n24025-m7585-k64-f32      PASS       28923220      46661    619.9   1203.88     0.1587
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=1047 spok=1047 dc=143501 gmsk=6202
    [逐原语指令预算] 总计 73450 条（全局，40 核合计）
      Adds                  27391   37.3%     685 条/核
      Add                    9998   13.6%     250 条/核
      Duplicate              7882   10.7%     197 条/核
      GatherMask             7596   10.3%     190 条/核
      Gather                 5148    7.0%     129 条/核
      MrgSort                3721    5.1%      93 条/核
      Mul                    2368    3.2%      59 条/核
      Muls                   2334    3.2%      58 条/核
      Sub                    1607    2.2%      40 条/核
      Maxs                   1527    2.1%      38 条/核
      Mins                   1527    2.1%      38 条/核
      Sort32x4               1167    1.6%      29 条/核
      CmpScalar              1064    1.4%      27 条/核
      Cast                    120    0.2%       3 条/核
    [标量账] gl=2307444  get=1077486 set=948030 dcCalls=551
      每核 get+set=50638 次（374720 cycle @7.4）; 扣掉 Gather 铺的 2307444 lane 后 真标量=-7048 次 = -52157 cycle = 占 实测的 -6.8%
      每核 DataCopyPad=13.8 次（按 1317 cycle/2K-lane 块访问 ≈ 18142 cycle = 2.4%）
    => 每核 lane=723080 指令=1167 ; lane*0.156=112801 cycle vs 实测 763875 cycle/核 => 向量占 14.8% ; 每指令 654.8 cycle（其中 lane 工作 96.7）
c6-n5184-m15232-k17-f32      PASS       16551600      32949    502.3   3192.82     0.2096
    [LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=2 spok=2 dc=100831 gmsk=9488
    [逐原语指令预算] 总计 93416 条（全局，40 核合计）
      Adds                  39602   42.4%     990 条/核
      GatherMask            30912   33.1%     773 条/核
      Duplicate              9890   10.6%     247 条/核
      Add                    6162    6.6%     154 条/核
      Mul                    3004    3.2%      75 条/核
      CmpScalar              1382    1.5%      35 条/核
      Gather                  888    1.0%      22 条/核
      Sub                     562    0.6%      14 条/核
      Maxs                    402    0.4%      10 条/核
      Mins                    402    0.4%      10 条/核
      Muls                    164    0.2%       4 条/核
      MrgSort                  32    0.0%       1 条/核
      Sort32x4                  8    0.0%       0 条/核
      Cast                      6    0.0%       0 条/核
    [标量账] gl=1018752  get=1042669 set=801975 dcCalls=480
      每核 get+set=46116 次（341259 cycle @7.4）; 扣掉 Gather 铺的 1018752 lane 后 真标量=20647 次 = 152790 cycle = 占 实测的 45.8%
      每核 DataCopyPad=12.0 次（按 1317 cycle/2K-lane 块访问 ≈ 15804 cycle = 4.7%）
    => 每核 lane=413790 指令=824 ; lane*0.156=64551 cycle vs 实测 333265 cycle/核 => 向量占 19.4% ; 每指令 404.6 cycle（其中 lane 工作 78.4）
```

### 10.4 ④ 不动既有包 / 规模 / 卫生

```
git status --porcelain --untracked-files=no -- ops/radius   ->  (空)
kernel CRLF=0  BOM=0  U+FFFD=0  控制字符=0
4 文件合计 372646 B  <  399 360 B
workspace = 0（op_host 未改，md5 与父包同）
无 FMA、无 (float)(<无符号表达式>)、无 PRINTF/getenv、无 SyncAll 新增
v2403-recheckrep / v2411-c4hitrep 的 kernel md5 未动（7063eb1ced004a81fafcb344262a9783 / 845b5242bf2ade555e55a8dec0938a75）
```

---

## 11. 复现

```
python -X utf8 -B build/v2412_build.py build      # 幂等生成（md5 已钉）
python -X utf8 -B build/v2202_suite/run_suite.py v2412-c6scalrep
python -X utf8 -B build/v2412_byteid.py           # 父子 34 dump 逐字节
python -X utf8 -B build/laneprobe.py v2412-c6scalrep
python -X utf8 -B build/v2412_notes.py            # 本文件（数字全从上面四份日志解析）
```
