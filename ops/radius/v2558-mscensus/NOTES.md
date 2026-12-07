# v2558-mscensus —— 纯指针，不是包

本目录**不含**任何可提交文件（没有 `op_kernel/`、没有 `op_host/`、没有 `*_tiling.h`）。
它是三格车道普查（c3 / c5 / c6）的**指针**，防止下次有人从头再数一遍。

- 正文：`build/mscensus/REPORT.md`
- 仪表：`build/mscensus/lanecensus.py`
- 原始 dump：`build/mscensus/LANE_v2552.txt`（`[LOCAL]`，不是判题读数）
- 模板与分母裁决：`build/c4census/REPORT.md`；c4 校准：`build/c4pool/LANE_v2502.txt`

## 三句话

1. **路由纠错**：现行代码下 c3 与 c6 都走 `RadiusGlobalCSR`（c3 = `<2,true>`、c6 = `<2,false>`），
   **不是** `AGENTS.md` §0.4 那张 `v940` 表写的 GridScan / UbDirect。c5 走 `RadiusQueryCells`（任务表对的）。
   c6 ≠ UbDirect 的判据是"m 无关"的：`UbDirect` 只能在 `m<1024` 被调用，最多吃 61 % 机身预算，而判题要 100 %。
2. **c3 的 `m` 是唯一还没定的路由输入**：`op_host/radius.cpp` L107 的 `m>=512` 是 c3 进不进 CSR 的唯一闸门。
   代码里 `[v2118]`（`radius.cpp` L4399-4400）对 c3 的判题机 −12.8 % 是在 `RadiusGlobalCSR` **内部**取得的
   ⇒ 反证 `m(c3)>=512`；时间反解自洽点在 `m≈585`。**仍标 `[未测]`**，探针见正文 §6（1 发 host-only）。
3. **桶的真相**：c3 = 52 % UB 标量 / 28 % 向量；c5 = 44 % 标量 + 52 % 向量（fp16 价，唯一闭口的格）；
   c6 = **95.3 % UB 标量**（43 495 次/核）。⇒ **`v2553-c6plus` 打的是 GM 写回桶，c6 的病在 UB 标量桶，打错了桶。**
4. **`AGENTS.md` §0.3 的「c5 `m≈5.1e3`」要作废**：判题 µs 反证 —— `m=5.1e3` 时 c5 走 CSR（本机 `csrok=40`），
   而 CSR 在 c5 上单查询 5 594 cycle，`m=5.1e3` 只给 2 634 ⇒ 2.1 倍装不下。`m(c5) ∈ (625, 2600]`，c5 必在 cells 臂。
   c5 的 CSR 卡在容量闸上**只差 18 个查询**（需 `m≥2 518`），放开 `radius.cpp` L4440 的 `qsMin` 可降到 2 498 —— 但收益未测，先别发。

## 不要拿它当证据的地方

- 全部数字是 `[LOCAL]`（shim 插桩 + 仓内单价），**没有一次判题读数**。
- 仪表看不见裸 `__gm__` 指针的标量读写 ⇒ 「GM 标量 73 cycle」那一腿在正文里一律是静态账。
- `build/c4pool/LANE_v2502.txt` 里那句「真标量 = get+set − Gather」**减错了**：`shim2dt.h` 的 `Gather`/`GatherMask`
  是 `dst.p[i]=src.p[i]`，不经过 `GetValue/SetValue` ⇒ 不需要减。正文 §1.3 第 2 条给了完整反证
  （c4 减完 2 180/核，与独立静态账 55 860 差 6 倍）。
