# v718-spbuild —— 建表段二分探针（只建表，立刻退回父本路径）

> **sid：未发**
> 血统：`ops/radius/v717-spfix`（= 本包的唯一父本，内核 md5 `9A7F65ECA2781B3FA902BFF004A02CDC`、170 214 B）
>   → 逐级上溯 `v648-finegate`（现纪录）md5 `3C07DBB271F83C47E8C01EF950782F44`、145 732 B
> 本包内核：`op_kernel/radius.cpp` = **171 170 B**、md5 **BC580300BA2177A111D20057AC8CDDFA**、CRLF **0**、2722 行
> 与父本**只差一个 hunk（10 行）**：`L2227` 一条恒真的 `return false` + 9 行注释。

---

## 1. 唯一变量：把「建表段」与「扫描/写回段」切开

```
    // ---------------- 6.5 [v718 · 建表探针] ----------------
    if (curt.GetValue((uint32_t)0) >= 0) { return false; }     // L2227
```

- 位置：**第 6 段（点重排：计数排序 pass A → 前缀和 → pass B → 游标一致性复查）全部执行完、**
  **第 7 段（逐查询扫格 / 位图 / 有序取出 / 写回 `out`）一句都不执行**的地方（L2220-2227）。
- 到这条 `return false` 为止**已经真实执行**的动作（真机上必然发生）：
  `Duplicate` 整面投毒（L2079-2080）、GM 全点集读入 + 2×`Gather` 解交错（8 次分块）、
  包围盒 4×`WholeReduceMax`/16 块 + `Muls`/`Duplicate(fB[pf])`、
  常量表 `n/2` 次 `int64 SetValue`、`nc × ceil(n/CH) = 512` 对 `CompareScalar`+`GatherMask`（pass A 写 `hl`、pass B 写 `sidt`）、
  前缀和/容量闸、游标一致性复查。**一个 UB 块都没少写，一个屏障都没少。**
- 为什么这条判断不是"被编译器删掉的死码"：读数取自 UB（`curt`，由 pass A/B 的 `SetValue` 写入），
  编译器证不出它是常量 ⇒ 整段建表不会被 DCE 掉；而 `curt[0] ≡ 0`（第 0 格段的基址）⇒ 条件恒真 ⇒ **恒返回 false**。
- 后果：`RadiusSpatialScan` 返回 false ⇒ 调用点（L2357）落回父本 `RadiusGridScan` ⇒ **输出逐字节等同 v648，无收益**。
  本包**不是**候选包，是一次**读数工具**。

---

## 2. 预登记判据（一发定生死，二选一）

| c6 status | 结论 | 下一步 |
|---|---|---|
| **Pass**（precision 全 1） | RE 在**第 7 段**：`Gather(fB/x1all, tabu[cst])`、`CompareScalar(LE)`、`GatherMask(hl, sidt[cst], …)`、位图标量 RMW、`RadiusPut` 写回 | 只重写第 7 段（优先怀疑 `GatherMask` 的 dst/src 与 `Gather` 的偏移表基址），**不动建表段** |
| **Runtime Error** | RE 在**第 6 段及以前**（建表段），或与"执行到哪句"无关（UB 布局/编译期/资源） | 下一发把建表段再切两半：`v719` = pass A 之前 `return false`（只留投毒+读入+包围盒+常量表） |

**辅助读数（同样预登记）**
- v718 的 c6 µs **必须 > 413.536**（v648 的 c6）：本包在基线之上**多做了一整段建表**。
  若读数 **< 413 µs** ⇒ 说明建表段在 `-O2` 下仍被折叠/或者臂根本没进 ⇒ 该发的 Pass 不能当"建表段安全"的证据，
  必须回查（先看 `n` 是否落在 `[1024,8192]`，再看闸）。
- c4/c5/c7 应与 v648 同窗口（本包只多了 25 438 B 源码、闸在入口）⇒ 预期 ≤ +1%。

---

## 3. 本地验证（只证语义/可编译）

| 门禁 | 读数 |
|---|---|
| `python -X utf8 -B build\_suite_vec.py v718-spbuild` | **PASS (0 / 29)**（A 列标量链 vs B 列；本包在臂内恒返回 false ⇒ 两列都落到父本路径，语义必然一致，这条门禁实际只证"能编译 + 闸外行为不变"） |
| 与父本 diff | 1 个 hunk / 10 行（`build\_v718_make.py` 打印 `diff hunks lines 13`，含 hunk 头） |

⚠️ 本包**故意**没有"阳性点火"证据：它永远不写回。不要用 `--tamper` 那套去期待 A≠B。
它的价值只在真机的 **Pass / RE** 二值。

---

## 4. UB 账单

与父本 `v717-spfix` **完全相同**（探针不申请任何 UB）：`ubEnd = 152 576 B`（149.0 KB，闸 192 512 B）。
体积 +956 B（注释 + 一条判断 + `curt[0]` 的一次 `GetValue`）。

---

## 5. 边界自检

- 新增目录只有 `ops/radius/v718-spbuild/**`；包内只有 `op_kernel/radius.cpp` + `NOTES.md` 与父本不同。
- CRLF = 0；`data/ tools/ docs/ refs/ handoff/ours/ AGENTS.md` 与其它 `ops/radius/*` 未改。
- 本包**不参与竞速**，读数只用于分因；发完这一发不必再发同配置。
