v809-rowdma2 —— 整行命中两次 DMA 写回，**UB 总占用零增长** + 守卫放宽到 `ignSame`。

## 相对 v799-dry 改了什么（都是为了把"税"消掉/把"触发"打开）

1. **UB 零增长**：v799-dry 把 `i32/o0row/o1row` 追加在 182272 之后（UB 末端 182272 → 189504，**+7.2 KiB**），
   判题 µs 四格一致 +4~6%。本包改放到 **`u.plane(0)`（16 KiB 起 8 KiB）那块死区**里 ——
   `RadiusCellExact` 执行时三块 `u.plane(d)` 与 `u.raw/u.halves` 都**不在用**（装填只在
   `RadiusCellGroup` 的 slab 循环里，`Exact` 只读 `u.packed(d)` / `u.dist` / `u.term`），
   下一块 slab 会重写它们。⇒ `static_assert` 末端**仍是 182272**，UB 布局与 v735 逐字节相同。
2. **守卫放宽**：v799-dry 要求 `!a.ignSame`（判题 c4/c5 若开着 `ignore_same_index` ⇒ 一次都不触发）。
   本包把自剔除搬进"干跑"：`id<0 || (a.ignSame && id==i)` 任一命中就退回标量 ⇒ **语义不变，覆盖面变大**。
3. **对齐改成运行期判定**（不再要求 `k%4==0`）：`DataCopyPad` 要求 GM 基址 32 B 对齐，
   行基址 = `&a.o0[i*a.k]`，直接判 `((uint64_t)(uintptr_t)ptr & 31u) == 0`，不满足就退回标量。

## 等价性（构造上，不依赖任何 API 语义假设）

标量循环接受集合 = `ids[0..nh)` 里满足 `id>=0 && !(ignSame && id==i)` 的前 k 个。所以：
干跑逐个读前 k 个，**全部可接受** ⇒ 它们就是标量会落盘的 k 个、且顺序相同 ⇒ 两次 DMA 逐槽同值。
任何一条不满足（含 `count!=0` 行内追加、`nh<k`、越界、对齐不过）⇒ 原标量循环原封不动。

## 唯一机制变量

`RadiusCellExact` 里的整行快路径（条件 + 两次 `DataCopyPad` 替掉 `2·k` 次标量 GM 存 + `k` 次 V→S 读）。

## 预登记判据

判题机 c4 或 c5 任一格 **≥10% 快**且 8/8 Pass、precision 1 ⇒ 机制在真机成立（+1.3 分以上）；
c1/c2/c7/c8 不许因体积掉 >2%（本包 UB 零增长、源码 +约 2.3 KB，若仍掉 ⇒ 「税」与 UB 无关而是源码字节，写进 FACTS）；
三格全平 ⇒ 「整行在一个 packet 内填满」在判题形状不成立，本条作废。


## 落盘指纹

- 血统：`v735-qcells-ncby-n`（内核 md5 `DEDA94B5A45279914314F687E144A922`，160 736 B）
- 本包内核 md5 `45A7E8FB6B41E2E4FBF04777860AE34E`，163979 B（+3243 B 源码，**UB 末端 182272 不变**）
- 生成：`build/cloud24_mk809.py`；**未发**。
