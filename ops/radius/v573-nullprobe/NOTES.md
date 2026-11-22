# v573-nullprobe —— 空核探针（只量「判题机上最小合法核」的用时）

## §1 血统与唯一变量

- **血统**：`ops/radius/v561-bare`（`route` 于 2026-11-22 18:0x 交付的 9.8 KB / 169 行极简核），
  整目录复制后只改两处。`radius_tiling.h` / `tiling_key_radius.h` **逐字节未动**。
- **唯一变量 ①（内核）**：`op_kernel/radius.cpp` 整个替换为 25 行空核 ——
  读完入参地址后 **立即返回**，不读 tiling、不读输入、不写输出、不碰 UB、不申请 workspace。
  `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 与 `REGISTER_TILING_DEFAULT(RadiusTilingData)`
  **保留**（前者定 AIV-only，后者是编译期登记；缺后者框架胶水报
  `no matching function for call to 'radius_0_tilingkey'`，2026-11-22 真机 `BUILD_RC=2` 实测）。
- **唯一变量 ②（host）**：`blockDim` 从 v561-bare 的**恒 1** 改回 **`min(AIV 核数, m)`**，
  即 `v550-seghalf` 在判题机上真实使用的配置。理由：要量的是**我们真正付的那笔启动费**，
  不是 `blockDim=1` 的特例。

## §2 为什么这么发（用户指令，2026-11-22 18:1x）

`route` 在本机量到「9.8 KB / 250 行极简核」= **15.40 µs**（device event，6 对 × 20 reps，单 block）。
**用户判断这个数仍然太高**（榜首 c1 = 5.313 µs），要求写一个**更极简的**直接上平台：
**只要判成 `Wrong Answer`（不是 `Compile Error`、不是 `TLE`），平台就回传用时。**

判据：本包输出缓冲保持平台预填值（`0`）⇒ 八格必然 `Wrong Answer` ⇒ **八格用时同时回来**，
一发换八个数据点。这八个数就是「判题机 + 本 ABI + 本 blockDim」下**最小合法核**的成本，
前面所有关于「框架地板」的推断都以它为**硬上界**。

## §3 读数怎么用

1. **若某格 ≤ 6 µs** ⇒ 「判题机地板 ≈ 9.163 µs」这条（`v471` 空核读数）作废，
   我们此前认为「µs 格物理不可为」的结论一并作废 ⇒ 那些格上的差额**全是我们的结构税**，
   `scratch-floor` / `route` 的 `v562` 立刻成为主线。
2. **若某格 ≈ 9~10 µs** ⇒ 地板确认 ⇒ 只剩 c1/c7 的 5~8 µs 结构税可打（判题口径见 `route` 报告）。
3. **若某格 ≈ 15~16 µs** ⇒ 连「空核」都要 15 µs ⇒ 本机与判题机同量级，`route` 的 15.40 是**平台属性**，
   我们改成「极简骨架 + 满并行」也拿不到启动侧收益，只能拿「真活」侧收益。
4. **ms 格（c4/c5/c6）的空核读数**同样有价值：它给出这三格的**固定开销份额**，
   用来判断「把算法换掉」的天花板。

## §4 风险与退路

- **风险 A：`Compile Error`**。极低 —— 全部是宏与 `(void)` 强转；`REGISTER_TILING_DEFAULT` 与
  AIV-only 声明逐字抄自 v561-bare（该包真机 `BUILD_RC=0`）。
- **风险 B：`TLE`**。不存在 —— 本核零工作。
- **风险 C：平台对「全空输出」不回传用时**。有反例：`v538-whyprobe2` 在 c2 上 `Wrong Answer` 且回传
  `447.200 µs`；`v313-headfirst` 的 c4 也是 `WA` 且回传 `135753.644 µs`。
- **退路**：若真判成 `Compile Error`，把 `REGISTER_TILING_DEFAULT` 换回 v561-bare 原文件、
  只把 `RadiusRunRange` 的循环体删空再发（第二顺位探针）。

## §5 判题读数

**第 275 炮，sid 6b02c22c85ad43bbe09bf341，2026-11-22 18:2x 发出。**
上传体积：kernel_cpp 3138 B / host_cpp 9622 B / 	iling_h 1562 B / 	iling_key_h 322 B
（内核 3138 B ≈ 2.4 KB 源码，是历史最小，比 561-bare 的 9.8 KB 再小 4 倍）。
**判据**：八格应全 Wrong Answer（输出保持平台预填 0）且**回传用时**；若判 Compile Error 则按 §4 退路重发。
