# v789-segdiag

- 血统：`v784-utable32`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `52462C8DC3A54B61A4D61DDCC441291F`，+4101 B），host / tiling 一字未动。
- **唯一变量**：`RadiusRunRange` 的标量 seg 循环之前，为 `bx>1` 形状加一条带闸的 `RadiusGridScan`；臂返回后由新增的 `RadiusSegFix` **按 probe 语义逐槽重建整行**（三区探针：头 = 全局升序前 ch 个，尾 = `[xbe,n) ++ [0,xb)`）；`cnt==k` / `cnt>64` / `a.bhead` 三种情形交回 `RadiusScanQuery` 原样重扫。
- 为什么不是已闭方向：已闭的都是**臂内**机制（写回攒批、预填、成对读、偏移表）；本包改的是**派发**。
- 依据：`[判]` c4 631.9 / c6 387.5 µs，每点 ~31/~42 ns（标量）vs c3/c5 ~2.6 cycle/点（向量）；`[机]` 同形状单批 23.28 µs vs 2 批 746 µs（32×）；`[机]` v787（闸里多写了 `!a.probe`）j4s2 = 749.7 µs = 没进臂。
- 预登记判据：① `_suite_vec` 29/29（含多批/probe 用例，逐字节对拍）；② 真机 `j4s2`（m=28,k=64,n=20480,D=2,fp32,2 批）从 746 µs 降到 **< 100 µs**；③ 判题 8/8 Pass、precision 全 1 且 c4、c6 双降（c4 631.9 → 期望 < 200）。
- 未发（等发炮）。
