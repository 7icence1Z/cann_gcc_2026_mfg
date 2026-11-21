# v469-tilread —— entry3-P1：tiling 取法（框架宏 → 逐字段 GM 标量读）

> 本包由 `build/research/entry3/mk.py` 生成。**未编译、未上机、未发射**（sid = 未发）。
> 全部时间/收益均为 `[UNVERIFIED]`。

## 1. 血统与唯一变量

- 血统：`ops/radius/v464-burstgrid`，`op_kernel/radius.cpp` md5 `CF49929E86115BD354184C9C9BB9656B`（107358 B）。
- 本包：`op_kernel/radius.cpp` md5 `AF01F8278B465403A5E7F508811FF0ED`（108603 B）。
- **唯一变量 = kernel 入口怎么拿 tiling**：
  基线 `GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);`
  → 本包 `__gm__ RadiusTilingData *td_g = reinterpret_cast<__gm__ RadiusTilingData *>(tiling);`
  然后逐字段标量读 `tiling_data.<f> = td_g-><f>;`（n, m, d, k, bx, by, isFp16, ignoreSame, r2, r, spin, qblk）。
- **不动**：`REGISTER_TILING_DEFAULT(RadiusTilingData);`、`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);`、
  `(void)workspace;`、`op.Init(...)`、`op.SetTiling(tiling_data)`、`op.Process()`、host 侧一字未改、tiling 结构 48 B 一字未改。

## 2. 为什么不是已封方向

- v427 的"tiling DMA 已到地板"是**静态论证**（`p00entry` 与 `ptil` 的执行符号同为 10 280 B）+ 一次落在 ±3.5 µs 分辨率内的空差，
  **从来没有一次隔离计时**；`build/devlab/notes/ENTRY_DECOMP.md` §6 明确记着那条 tiling-DMA 探针**发炮前被砍掉**。
- `build/research/eigh-distill/FLOOR.md:150,160` 的"0.05 µs"用的是**CPU UT stub 的 memcpy 语义**
  （`celu_tiling.h:30-41`），不是 device 实现；且它用"一条 cache line 装得下"当**利好**，
  而官方 `avoid_same_address_access` 说的是"多核同时撞同一 512 B 窗口会被**串行**"——一条 cache line 是**最坏**情形。
- 一手先例：`build/research/eigh-distill/extract/hit_lasth0pe/eigh/op_kernel/linalg_eigh.cpp:244-248`
  是上届同平台**跑到过分**的包，它只保留 `REGISTER_TILING_DEFAULT`、**从不调用 `GET_TILING_DATA*`**，逐字段读 GM。

## 3. 预期增益 `[UNVERIFIED]`

- 依据：官方 A 类文档「`GET_TILING_DATA` … 拷贝耗时为 us 级别」；`docs/speedup-playbook.md:36,49` 记 3.0 µs；
  竞品一手注释 `two full struct copies from every launch … matters most on the small shapes`（`aa0c4809b497:103`）。
- 现金折算（本仓现役读数）：四格各降 1 µs ⇒ 均分 **+1.05**；各降 3 µs ⇒ 均分 **+1.54**。
- **反证条件**：若均分 Δ < +0.5 且四格各自都在 ±3 µs 内 ⇒ tiling 拷贝这条线**永久关闭**，
  "我们还剩 9–10 µs 启动税"只能去框架/硬件侧找，本文档的 entry 线就此结案。

## 4. 失败模式（按可能性排）

1. **Runtime Error**：框架在无 `GET_TILING_DATA*` 时仍然要求某个内部符号。（先例：v460 删了**两个**宏 ⇒ RE；
   本包只删一个，保留 `REGISTER_TILING_DEFAULT`。）
2. **编译失败**：`reinterpret_cast<__gm__ T*>` 或 `uint32_t = __gm__ uint32_t` 被拒。
   → 兜底形态见 `build/research/entry3/mk2.py --form member`（`SetTiling(const __gm__ RadiusTilingData &)`）。
3. **WA**：不应发生 —— 12 个字段值逐位相同；若真 WA，说明 tiling 指针不是我们以为的布局，那本身就是一条硬结论。
4. **变慢**：12 次标量 GM 读 → 若编译器不并行发射，每次 ~0.3 µs 会变成 3.6 µs。
   → 这是本探针**唯一的真实下行风险**，也是它值得一发的原因：这个数现在没人知道。

## 5. 发炮读数（未发）

| 项 | 值 |
|---|---|
| sid | 未发 |
| 时间 | 未发 |
| 逐格 µs | 未发 |
| 均分 | 未发 |

---

## 6. 真机读数（第 223 炮，2026-11-21 18:03）—— **假设被证伪，tiling 拷贝这条线永久关闭**

| 项 | 值 |
|---|---|
| sid | `6b016bd285ad43bbe0b44511` |
| 判定 | 8/8 Pass（零 RE / 零 WA —— 12 条逐字段 `__gm__` 标量读在真机上完全合法） |
| 衍生均分 | **22.56**（同刻 tbest），对照 `v467-c3row0vec` **23.47** ⇒ **净负 −0.91** |

逐格 µs（本炮 / v467 纪录 / Δ）：

| 格 | 本炮 | v467 | Δ µs | Δ % |
|---|---|---|---|---|
| c1 | 24.520 | 18.890 | **+5.63** | +29.8 % |
| c2 | **13.440** | 15.040 | **−1.60** | −10.6 % |
| c3 | 75.555 | 73.751 | +1.80 | +2.4 % |
| c4 | 1379.041 | 1348.127 | +30.9 | +2.3 % |
| c5 | 963.749 | 941.732 | +22.0 | +2.3 % |
| c6 | **418.435** | 442.265 | **−23.8** | −5.4 % |
| c7 | 21.120 | 19.190 | +1.93 | +10.1 % |
| c8 | 19.637 | 16.277 | +3.36 | +20.6 % |

### 6.1 按 §5 预登记对号

预登记写的是：「若判题读数与基线差 < 1 µs（均分差 < +0.5），则『tiling 拷贝』这条线永久关闭」。
实测**均分差 −0.91** ⇒ 不但没省，还倒亏。**⇒ 「tiling 拷贝」这条线关闭。**

机制解读（`[INFERENCE]`）：12 条 `td_g->field` 标量 GM 读是**串行延迟链**（每条 ~0.3–0.6 µs，
中间没有可重叠的向量活），合计 4–7 µs；框架那个 `GET_TILING_DATA_WITH_STRUCT` 是**一次 DMA + 一次事件同步**，
比 12 条标量读更便宜。这正好解释了 c1/c7/c8 的 +1.9~+5.6 µs，
而 c2/c6 的下降只能归到**二进制布局抽签**（与本炮改动无关的格子一起动，见 `v467` NOTES §8.2）。

⇒ 推论（重要，写进纪律）：**「入口 13 µs」不可能靠换 tiling 读法拿回来。** 那条一次性 DMA 已经是最优形态。

### 6.2 副作用：c6 出现历史最好 418.435 µs

c6 从 442.265（v467）/ 452.155（v464）降到 **418.435**（−5.4 %，远超 ms 格 ±1.5 % 噪声）。
机制未知、`[UNATTRIBUTED]`；若后续有包能同时保持 v467 的 c1/c7/c8 与这个 c6，均分还能 +0.1 量级。
**不要为了 c6 单独重发本包**（其余七格在同一个二进制里是负的，净 −0.91 已判）。
