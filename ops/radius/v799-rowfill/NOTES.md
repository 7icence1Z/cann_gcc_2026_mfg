v799-rowfill —— v799 的**修正版**：整行命中写回向量化 + `-1` 补齐项挡板。

## 坏槽根因（推导 + 待真机确认）

`RadiusCellGroup` L2114-2116：
```
int end = used+(int)count;
used = (end+7)&~7;                                  // 必须上取整：下一 slab 的 u.packed(d)[used] 要 32 B 对齐
for (int j=end; j<used; ++j) { u.packed(3).SetValue(j,-1.0f); }
```
`RadiusCellExact` 的 `GatherMask(u.hits, u.packed(3), u.mask, true, (uint32_t)used, ...)` 扫的是前 `used` 个 lane，
**包含补齐 lane**；补齐 lane 的掩码位来自 `u.dist` 的脏 lane，可能为 1 ⇒ 命中列表的**尾部**掺进 `-1`。
原标量循环 `if (id<0) continue;` 挡掉了它；v799 的快路径直接取前 k 个 ⇒ 偶尔把 `-1` 当 id 写下去。

箱子读数（v799 本体，`ab24_c4_fp32_20000_6000_64_2` 稠密 r=2.0）：v735 `618.4` → **`171.5 µs（−72%）**，
`mismatches=7/768000`；c5 稠密 `584.3` → **`195.3（−67%）**，`5037/652800`。稀疏档 `381.8 → 369.0`（−3%，PASS）。

## 修正（1 次标量 V→S 读，成本可忽略）

补齐项**必在尾部**（GatherMask 按 lane 序出数）⇒ 只要**第 k-1 个**不是 `-1`，前 k 个就全是真命中：
```
&& ids.GetValue((uint32_t)((int)a.k-1)) >= 0.0f
```

## 唯一变量（相对 v735）

① `RadiusCellUB` 尾部 +3 个张量（`i32` 1 KiB / `o0row` / `o1row` 各 2 KiB，仍在 192 512 B 内：上界 187 392）；
② `RadiusCellExact` 的整行填满快路径（`!ignSame && count==0 && nh>=k && k<=256 && k%4==0 && ids[k-1]>=0`）
   ⇒ `Duplicate(int32)`+`Cast(i64←i32)` 铺 `o0` 行、前 k 个 id 两次 `Cast` 加宽成 int64 铺 `o1` 行、两次 `DataCopyPad`；
   任一条不满足 ⇒ 原标量循环原封不动（fail-closed）；
③ `#if defined(FPGATE_LAND)` 门禁 shim 补丁（逐字抄 v580 L1209-1223；真机不编）。

## 预登记判据

箱上 `ab24_c4_fp32_20000_6000_64_2`：`mismatches=0` 且比 v735 快 **≥25%** ⇒ 发炮；
c5 稠密同判据；`r=0.126`/`r=0.1` 不许慢 >2%；`c6b`/`c3h`（不走 cells 臂）不许慢 >3%（+2.9 KB 体积税）。
若判题机上仍不动 ⇒ 「整行在一个 packet 内填满」这个前提在判题形状上不成立，本条作废并写进 FACTS。


## 落盘指纹

- 血统：`v735-qcells-ncby-n`（内核 md5 `DEDA94B5A45279914314F687E144A922`，160 736 B）
- 本包内核 md5 `56465DCC5CE8D304528DE5B808E5C5BE`，163729 B（+2993 B）
- 生成：`build/cloud24_mk799c.py`；**未发**。
