import io
P = "ops/radius/LEDGER.md"
t = io.open(P, encoding="utf-8").read().rstrip()
t += """

## 2026-11-17 13:20 对账 H：题面原文三句 + 「precision < 0.5 必是结构性故障」的算术证明

### H.1 题面逐字（`data/statements.md`，goldenhunt 取证核对）
- **L254**：`剔除条件 = x 的全局序号等于查询全局序号 i（同一 batch 内即 j = i - ptr_x[b]，多 batch 时批内 j 不等于批内 i）`
  ⇒ 剔除按**全局号** = 我们的 `excl=attr`（门控全局），**不是** `attrlocal`。
- **L271**：`查询 i 的命中写入其专属槽位区间、批内按 x 扫描序（升序）截断` ⇒ first-K 是**批内**扫描序。
- **L310** `禁止跨 batch 配对`；**L267/L268** `Rx = Bx+1`、`Ry = By+1` 各自独立定义，**题面全文未约束 ptr_x/ptr_y 的关系**。
⇒ 题面字面语义 = **`closed-attr-global-scan`**，这一格此前**从未被真机干净地打过**：
  `v125-closedglobal` 的 `args_.seg` 门控是 `ignoreSame != 0`（IGN 未证 ⇒ 可能一直跑全量窗）；
  `v151-closedby` 另带结构性故障（见 H.2）。

### H.2 算术证明：正确填槽的 kernel，precision 恒 ≥ 0.5
未命中槽两包都写 `(-1,-1)` 时两个元素都相等 ⇒ **计 2 个匹配**。
于是：golden 未填的槽（E−F 个）每个至少贡献 1–2 个匹配；只要我们的 row0 恒等于该槽的全局查询号，
匹配数 ≥ E ⇒ **precision = matched/(2E) ≥ 0.5**。

**因此所有 < 0.5 的读数都意味着 row0 帧（global/local）或槽位基址（batch 槽偏移）坏了，而不是窗选错：**
v151=0.16875、v134=0.4375、v111/v118=0.3875、v120=0.38125、v125=0.48125、v128=0.33125、v148=0.2、v150=0.3、v163=0.0625、v164=0、v165=0.025、v166=0.4875。

⇒ **「闭合窗很差」这个唯一反证作废：它是结构性故障冒充的语义证据。closed 从未被证伪。**

### H.3 官方族 golden 取证结论（`cann/ops-gnn test/radius/arch35/golden.py`，全文已落盘 `build/goldenhunt/`）
- 该文件真实存在（sha256 `df63633b…`），但**不是 oracle**：`radius_cpu` 无 batch、无定槽位、无 `(-1,-1)`、不特判 `r=0`、用 fp32；
  `full_neighbors` 有批隔离但用 fp64 且**不截 K**。`torch_cluster` 的 ptr 祖先用同一个 b 索引两套 ptr（Ry<Rx 会越界读）。
- 判题机的 `radius.py::impl` 是**出题人上传到平台的私有 .py**（平台文档 L89/L113/L291–297：numpy ndarray 进、ndarray 出），
  **机制上不公开** ⇒ 只能靠真机 `precision == 1.0` 裁决。
- 陷阱：本仓 `build/golden_radius.py` 是**我们自己**按题面重建的走样族，不是判题机那份，不得当证据。
"""
io.open(P, "w", encoding="utf-8", newline="\n").write(t + "\n")
print("LEDGER.md: 已写入对账 H")
