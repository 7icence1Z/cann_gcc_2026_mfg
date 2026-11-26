# v860-probe-hitstore2x —— 给「每次命中的两次标量 GM 写」定价（仪器炮）

## 血统
- 血统包：`ops/radius/v848-clamp-gridpair`（134 104 B，md5 `1E7E00167D5DD706CEC44EC74213F31D`，判题 32.76）
- 本包：`134 535 B`，md5 `8820D1CC21C80F5A140E81754A1D4125`，`CRLF=0`，`_suite_vec` **29/29 PASS**
- **唯一变量**：`op_kernel/radius.cpp` 的 `RadiusCellExact` 命中段（原 L1620-1621）
  `a.o0[i*k+count] = i; a.o1[i*k+count] = id;` **原样再写一遍**（同地址同值，幂等）。

## 要回答什么
`FACTS.md` §12.24 已把 c4 的 `F ≈ 1445 cycle/查询` 里能直测的项钉住（压实 88 + `GetValue` ~34 + 屏障 ~2），
**还剩 ~880 cycle 没有解释**。两个候选，差距 4 倍，必须二选一：

| 候选 | 预期量 | 若成立，修法 |
|---|---|---|
| **A. 命中段标量落盘**（每命中 1×`GetValue` + **2×标量 GM 存**） | 命中数 `H≈64`（`k=64`）⇒ `H × (7.4 + 2×存价)` | **`v809` 的整行 DMA 落盘路径推广到全部查询**（`Duplicate`+`Cast`+2×`DataCopyPad`），一次删掉全部标量存 |
| **B. 窄向量固定税**（`al≈256` lane 的 5 条指令各 ~60 cycle 启停） | ~300 | **query-tile**：8 查询 × 256 lane = 2048 满宽，固定税摊 8 倍 |

**本炮直接量 A**：把那一对存原样多写一遍 ⇒ 同窗口 Δ(c4) = 一次全量标量存的价格。
- `Δc4` 大（≥ +10%）⇒ **A 成立**，`v809` 路径推广是第一优先，收益上限 = `Δc4`（因为整行 DMA 能把 2×H 次存换成 2 次 `DataCopyPad`）；
- `Δc4` 小（≤ +3%）⇒ **A 不成立**，880 cycle 归 B，query-tile 是唯一杠杆。

## 等价性
`a.o0[idx] = i; a.o1[idx] = id;` 连写两遍：同地址、同值、无中间读者 ⇒ 最终内存逐字节相同。
`_suite_vec` **29/29 PASS** 已证语义（含 `r=0`、全命中、`ign` 开/关、多批、`packed`）。

## 边界
- 只新建本包目录；未改任何既有包 / `data/ tools/ docs/ refs/ handoff/ours/ .secret/ AGENTS.md`。
- 判题 sid：见 `build/shotlog.tsv`。
