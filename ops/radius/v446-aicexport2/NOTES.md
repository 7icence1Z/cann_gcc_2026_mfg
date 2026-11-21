# v446-aicexport2 —— v445 的编译错误修好 + 判定原语降级到已验证集合

> 血统：`ops/radius/v445-aicexport`（**Compile Error**，原因见 §1）。
> 本包 sid：**未发**（发完回填）。

## 1. v445 的 Compile Error 根因：**是我自己的拼接 bug，不是 API 不对**

我把探针块内联进 `radius.cpp` 时，替换区间取的是
`// ===== [v441] probe body inlined …` 到 `}  // namespace radprobe` **的末尾**，
结果**连 namespace 的收尾大括号一起删掉了** ⇒ `namespace radprobe` 从未闭合 ⇒ 整份文件语法坏 ⇒ CE。

⇒ 教训（写进纪律）：**内联探针必须逐字校验 `namespace radprobe {` 与 `}  // namespace radprobe` 成对**，
且包内 `grep -c` 两条都要等于 1。本包已核：`{` 1 处、`}` 1 处。

## 2. 唯一变量（相对 v445）

1. **补回 `}  // namespace radprobe`**。
2. `AivFill` 的 `Duplicate` + `DataCopy(GM<-UB)` + `TPosition::VECCALC` → **标量 `GlobalTensor<float>::SetValue` 循环**（2048×2 次）。
   理由：v445 的 CE 已经证明「新原语 = 未知风险」，而标量 GM 写是本仓内核**在 AIV 上跑了 200 多炮**的原语。
3. `AivGate` 的 int8 `GetValue` → **int32 按 4 字节读**，一个 word == `0x10101010` 记一次命中（1024 个 word，命中 < 1000 ⇒ 判负）。
   同理：int32 读是热路径原语。
4. `kWsB` 32768 → 24576（A/B 各只铺 2048 个 float = 8 KB，导出窗仍占 `[0, 16384)`，三者不重叠）。

AIC 臂与 v445 **一字不差**：`DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad` 64×64×16
→ `Fixpipe<int8_t,float,CFG_ROW_MAJOR>` + `QF322B8_PRE`；**AIC 侧 0 处 `__gm__` 标量读/写**（`wsF[` / `wsI[` 均 0 命中）。

## 3. 判读

| 台面 | 结论 |
|---|---|
| **8/8 Pass** | AIC 的 DMA + Mmad + int8 Fixpipe **真的执行** ⇒ cube 三态方案开工（`build/research/cube3/DESIGN.md`，c4 → ~460 µs） |
| **Wrong Answer** | 有两种：① AIC 链没跑完；② AIV 的 `1.0f` 铺垫输给了 AIC 的读取（跨核无同步，§4）。用 `v447` 区分：把判据换成「导出窗相对预铺值发生了变化」而不是「码必须等于 0x10」 |
| **Runtime Error** | 那这条链在这台机器上就是不通的，且**不是标量访问的锅**（v444 已排除那种解释）⇒ cube 线止损 |

## 4. 风险

`AivFill`（AIV 核 0，2×2048 次标量写 ≈ 40 µs）与 `AicBody` 的 nd2nz 读取之间**没有跨核同步**。
AIV 侧是纯标量写、AIC 侧要先起 DMA，正常时序下 AIV 先落地；若输掉，读到垃圾 ⇒ 码不是 0x10 ⇒ **WA（假阴性，不会假 Pass）**。

## 5. 台面结果

sid `6b0135a885ad43bbe0436300`：**Compile Error**。同一个拼接 bug 未修全。
