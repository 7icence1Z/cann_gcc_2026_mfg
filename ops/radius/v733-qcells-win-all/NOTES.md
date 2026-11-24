# v733-qcells-win-all —— 查询窗口 8192 → 65536（每格的点扫描 3 遍 → 1 遍）

- 血统：`v732-qcells-nc80`，md5 `BF69EC400DE17BBD73E7B9B90A57F960`（80 格、块 512，均分 **33.01** / c4 757.915 / c5 367.914）
- 本包 md5 **`FF68EDCA2061094BCFB3E86D87A11241`**，**160 549 B（Δ = +254 B）**，CRLF 0
- 探针：`v733x-probe-win`，md5 `2E07B0F08D6405BACEE97C37D7AAC32F`，`_suite_vec` **PASS 29/29**

## 机制（v732 的读数与代码结构对出来的，不是模型）

`RadiusQueryCells` 的主循环（v732 的 L2190-2200）：

```cpp
for (int cell=0; cell<nc; ++cell) {                 // nc = 80
    ...
    for (int64_t epoch=0; epoch<a.m; epoch+=8192) { // ← 窗口
        int size = RadiusCellRows(a,u,epoch,length,bin,width,cuts);   // 本格在这一窗口里的查询
        for (int first=0; first<size; first+=512)
            RadiusCellGroup<DD,FP16>(a,u,epoch,first,...);            // ← 每次把**全部 n 点**扫一遍
    }
}
```

`RadiusCellGroup` 里三段：算这一块的包围盒 → **逐 slab 扫全部 n 点做盒判并压实候选** → 送 `RadiusCellExact`。
⇒ **每格的点扫描遍数 = 窗口轮数 = ceil(m / 8192)**：

| 用例 | m（估计） | 旧窗口轮数 | 旧点扫描 | 新窗口轮数 | 新点扫描 | 每格查询数 |
|---|---|---|---|---|---|---|
| **c4** | 22000 | **3** | **240 遍** | 1 | **80 遍** | 275（≪8192 ✓） |
| **c5** | 5100 | 1 | 80 遍 | 1 | 80 遍（不动） | 63 |
| c6 | 17900 | 3 | 240 遍 | 1 | 80 遍 | 223（不进臂） |

而 8192 **并不是张量的尺寸**：`RadiusCellRows` 里 `plane/dist/term/work/mask/cut/stride` 全部按
`u.slab = 2048` 条查询的 slab 分配，`u.rows`（8192 项）只是跨 slab 的**累加器**，装的是「本格在这一窗口里的查询下标」，
而每格真正属于它的查询只有 `m/nc = 275` 条 ⇒ 8192 纯属历史常量。
⇒ 把它抬到 65536，c4 的 240 遍点扫描降到 80 遍（−67%），代价只有包围盒从「窗口内查询的并集」变成「整格查询的并集」（略大）。

## 唯一变量（两行，第二行是保护闸）

```
  if (a.m<512 || a.m>65536 || a.n<1024 || ...) { return false; }        // 闸：m 超窗口就不进臂
- for (int64_t epoch=0; epoch<a.m; epoch+=8192)  { int length = a.m-epoch<8192  ? ... : 8192;  }
+ for (int64_t epoch=0; epoch<a.m; epoch+=65536) { int length = a.m-epoch<65536 ? ... : 65536; }
```

`a.m > 65536 ⇒ return false` 是 fail-closed：退回逐查询标量链（**通用路径还在**，不是 shape 硬编码）。
`u.rows` 容量余量：`m/nc ≤ 65536/80 = 819 < 8192` ✓ 永不溢出。

## 预期增益 + 预登记判据

v732 的 c4 = 757.915（F 项 + 240 遍扫描 + 精确）。若扫描占 ~380 µs ⇒ 降到 127 µs ⇒ **c4 ≈ 505 µs（−33%）**。
c5 不变（367.914，它本来就只有 1 轮）⇒ 逐格 16.28 → ~20.4（+4.1）⇒ 均分 **+0.50**（≈33.5，够到 #7 = 33.26 与 #6 = 33.41）。

| # | 判据 | 结论 |
|---|---|---|
| 1 | **c4 < 620** | 「窗口 × 点扫描」模型成立 ⇒ 点扫描这条线基本榨干（剩 F 与精确）⇒ 转「按空间重排点」 |
| 2 | c4 ∈ [620, 700] | 部分兑现（整格包围盒变大吃掉了些）⇒ 保留本包，试 `nc=120` 收窄盒 |
| 3 | **c4 > 740 或 c5 > 385** | 模型错（窗口不是主因）⇒ 回滚 v732，这条线封 |
| 4 | c1/c2/c7/c8 变 > 4% | 只有 +254 B 的体积税，先看 `c2`（窗口计：v732 那发 6.910 是好窗口） |
| 5 | 任一格 WA/RE 或 `precision_ratio != 1` | 本发作废（尤其 c4：整格包围盒第一次跨轮，`u.rows` 里第一次装下 >512 条查询） |

## 复现

```
python -X utf8 -B build\_mk_v733.py
python -X utf8 -B build\_trim_v733.py
python -X utf8 -B build\_suite_vec.py v733-qcells-win-all    # ⇒ PASS 29/29
python -X utf8 -B build\_suite_vec.py v733x-probe-win        # ⇒ PASS 29/29（臂真跑）
```

## 本包 sid

未发（2026-11-24 06:19:35 窗口）。
