--- L2165-2229 ---
// ===== [v1942 · 本包唯一机制变量] 单遍干净分组的「零 V→S」收尾快路 =====
//
// ## 它修的是什么
//   两条**真机读数**把靶子钉死了：
//   ① `v1938-cells-l2sub`（sid `6b0ad44385ad43bbe068c581`）把 c4/c5 的候选长度砍掉 61%~92%，
//      实测却**慢了 +9% / +12%** ⇒ `RadiusCellExact` 的瓶颈不是 `al` 向量吞吐，而是**每查询的固定延迟**。
//   ② `v1930-us4-novs`（sid `6b0ad07285ad43bbe05d75ff`）判题 **8/8 Pass**，证明 `GatherMask` 往
//      `-1` 预填的 UB 缓冲做过压实之后，**尾部未命中的空槽不会被脏写** ⇒「预填 `-1` + `GatherMask` +
//      向量造 `o0` + 定长 `Cast` + `DataCopyPad`」这一整套零 V→S 形态在 Atlas A2 上合法。
//   本函数把 `RadiusSmallDirect` 里那套形态搬进 cells 臂的**精确复核**位置。
//
// ## 父包 `RadiusCellExact` 每查询付的固定延迟（都在 V→S 串行链上）
//   ① `GatherMask` 的两个 `selv/nh` 是 `uint64_t&` 出参 ⇒ 编译器必须 `PipeBarrier<PIPE_ALL>()` 两次
//      （L1600/L1601）才能读它；② `float last = ids.GetValue(wr-1)` 是**标量回读向量写过的 UB**
//      （每查询一次真 V→S，且读它就是要把 V 管排空）；③ `a.ignSame` 时再逐查询一次二分（`ids.GetValue`
//      × log2(h)）；④ 夹缝 `[wr, wr8)` 最多 7 对 `SetValue`；⑤ `u.counts` 每查询一次 `GetValue`
//      （L1584）与一次 `SetValue`（L1636）；⑥ 组尾还要 `nq` 次 `counts.GetValue` 的补 -1 循环（L1768-1771）。
//
// ## 本函数（只在「**首遍干净** 且 本组就是收尾 flush」时被调用，见 `RadiusCellGroup` 的门）
//   逐查询只剩向量指令，**0 次 V→S、0 次 `PIPE_ALL`、0 次逐槽 `SetValue`、0 次 `counts` 读写**：
//     ① `Duplicate(u.work, -1.0f, kk)`            —— 尾部空槽的 `-1` 来源（复用已死的 `u.work`）
//     ② `GatherMask(u.work ← u.packed(3), mask, true, used, ...)` —— 压实（`selv` 只作引用左值，永不读）
//     ③ `Cast(u.i32tie[q*kk] ← u.work, CAST_ROUND, kk)`          —— `o1` 行（命中 → 点号 j，空槽 → -1）
//     ④ `o0` 行的 64 lane **浮点魔数**（0 V→S、0 次第二次全宽 `GatherMask`）：
//          `Mins(t,u.work,0)` ⇒ j≥0 → 0、j=-1 → -1
//          `Adds(t,t,1)`     ⇒ 命中 → 1、空槽 → 0
//          `Muls(t,t,(float)(i+1))` ⇒ 命中 → i+1、空槽 → 0     （i+1 ≤ 65537 < 2^24 ⇒ 逐位精确）
//          `Adds(t,t,-1)`    ⇒ 命中 → i、空槽 → -1
//          `Cast(u.cvtie[q*kk] ← t, CAST_ROUND, kk)`
//     ⑤ 组尾（每 8 条一次）3 条宽 `Cast`（`i32tie`/`cvtie` → int64 两行） + 每查询 2 次 `DataCopyPad`，
//        与父包 v1720 的落盘形态逐字同
//   ⇒ 因为**一整行 `0..k` 都被写满**（含尾部 `-1`），`RadiusCellGroup` 的尾补 `-1` 标量循环可以整段跳过。
//
// ## 为什么不是已封方向
//   `AGENTS.md` §0.7 第 9 条 (d) 记的是「`D1+D2` = 预填 `-1` + 常量长度 `DataCopyPad` 在**逐命中跨行
//   重排 `(i,id)` 对**时已判负（`v838` +8.4 µs）」。本包**不跨行重排**：每查询的 `(i, id)` 都落在它
//   自己的 `kk` 槽里，向量只做「同一行内的压实 + 填空」，正是 `v626-vecfill` 能成、`v838` 不能成的那个
//   区别。§0.5 第 5 条「`Cast`+bulk `Copy` 取出」关的是**逐命中**取出，本包恰恰是把它整段删掉。
//   §0.1 末段把「逐命中取出 ≈0.7 µs」判为**当前实现的性质**、并要求把每查询一次的 V→S 降下来 —— 本包
//   就是那件事在 **cells 臂**上的同构做法（v1930 已在 `RadiusSmallDirect` 上做到并判题 8/8）。
//
// ## 边界（老实说）
//   ~~`a.ignSame != 0` 一律走父包原路~~ —— **v1961 已放开**：新增的零 V→S 向量剔除段（见下）把
//   「按压缩后位置删一个 lane」换成「把那条 lane 的 `d2` 推到必不命中」，既不回读 `selv`、也不碰
//   `And/Select`。补偿门是一条 fail-closed 的数值界（见 `RadiusCellGroup` 的 `fastOk` ①′）。
//   中途 flush 过的组（`cleanSinglePass == false`）仍整组回原路 —— 那种组里 `u.counts` 已非全 0，
//   快路的 `count == 0` 前提不成立。
//
// ## [v1961 · 本包唯一机制变量 A] `ignSame == 1` 的零 V→S 自身剔除
//   逐查询在 `CompareScalar` **之前**插六条本仓全部真机跑过的向量 op（`Adds/Mul/Mins/Adds/Muls/Add`）：
//     `t = (j - i)^2` → `Mins(t,1)` → `t -= 1` → `t *= -1e30` → `d2 += t`
//   `u.packed(3)` 里存的就是点号的 float 精确值（`j < 2^24`；`a.n <= 0x1000000` 由 `RadiusQueryCells`
//   的入口闸钉死），`i` 是查询全局号（`a.m <= 65536`）⇒ `j - i` 与 `(j-i)^2` 在 float 里逐位精确。
//   ⇒ `j == i` 的 lane：`0 → 0 → -1 → +1e30` ⇒ `d2 >= 1e30f > r2`（门已保证 `r2 < 1e28f`）⇒ 必不命中；
//      `j != i` 的 lane：`>=1 → 1 → 0 → -0.0f` ⇒ `d2 + (-0.0f)` **逐位不变**（含 `+0 + -0 = +0`）；
//      padding 哨兵 `j == -1.0f`（`i >= 0`）：`(-1-i)^2 >= 1` ⇒ 同样加 `-0.0f`，它本就巨大的 `d2`
//      （`packed(d) = 1e30f` ⇒ `d2 = 2e60`）一个 bit 不动，哨兵永远不命中。
//   顺带把「按位置删 lane」这条死路整个绕开：掩码 bit 序（LSB-first，`v653-bitscan` 已证）不用管，
//   `selv` 不用回读 ⇒ 本段与父包那条逐查询二分（`ids.GetValue` × log2(h)）的成本差是**量级差**。
//
// ## [v1961 · 本包唯一机制变量 B] 批写宽度按 `kk` 放大
//   五个 tie 缓冲各 512 lane ⇒ 每批只允许 `rem*kk <= 512`。父包一律 `qb = 8`：`kk=8` 时 `Cast`
//   只跑 64 lane（浪费 7/8 宽度），且每 8 条查询就付一次 `PipeBarrier<PIPE_ALL>` + 一轮 `MTE3_V`。
//   `512/kk` 是这条容量约束的**精确上界**，c4 的 `k ∈ {8,16,24,32}` ⇒ `qb = 32 / 32 / 21 / 16`
//   （8 那条被 `rowI[32]` 钳到 32；`kk=64` 仍是 8，与父包逐位同）⇒ `Cast`/屏障次数按 `kk` 成比例下降。

--- L2241-2290 ---
    // ===== [v1977 · 本包唯一机制变量] 零拷贝 T 查询批：`DD` 通用（c4 的 D=2 ＋ c5 的 D=3）=====
    //   [v1971] 已证 `RadiusCellExactFast` 的价 ∝ **每查询的向量 op 发射轮数**（两条真机反证：
    //   `v1938` 砍 `al` 反而慢、`v1961` 去掉逐查询 V→S 只换到 ~0），并把 `Tb` 条查询铺进同一轮 op
    //   拿到 c4 的 1.54×。但三条实现细节把它锁死在 c4：
    //     ① `canB` 硬编码 `DD == 2`（`bp0/bp1` 借用了 `DD==2` 时死的 `packed(2)`）；
    //     ② `tt <= 2048`（`Tb = 2048/al`）⇒ c5 的 `al = 1664..2048` 直接 `Tb == 1`、`canB == false`；
    //     ③ 「同一轮 op 的 lane 要连续」逼它先把 `packed(0/1/3)` 各铺 `Tb` 份到 `bp0/bp1/bpI`
    //        （每组 `3*Tb` 条 `Adds` 恒等拷贝），再逐维 `Duplicate(qcB) + Sub`。
    //   本包把「铺 lane」这一步整个删掉：`Adds(dst[t*al], u.packed(d), -ys_d, al)` **直接**算 `x_d - y_d`
    //   写进批缓冲的第 `t` 个切片 —— `Sub` 与 `qcB` 一起消失（`Adds` 就是 `Sub` 的标量形态）：
    //     旧：每批 `DD*(Tb + 2) + 1` 条（`Tb` 条 `Duplicate` + 1 条 `Sub` 每维）+ 每组 `3*Tb` 条拷贝
    //     新：每批 `DD*Tb + 2*DD - 1` 条 + 0 条拷贝
    //   ⇒ UB 需求只剩 **2 块 4096-float**（`dist` 作 `dB`、`term` 作 `tB`；`tt = Tb*al <= 4096`），
    //   `Tb = min(4, 4096/al)`：c5 的 `al = 1664..2048` 稳稳 `Tb = 2`，c4 的 `al <= 1024` 也从
    //   `Tb = 2` 升到 `Tb = 4`。**UB 布局一字节未增**（`static_assert` 一个字都没动）。
    //   逐段核过的死区（`RadiusCellExactFast` 全程无人写，见 §UB 表）：
    //     `u.dist` [104K,120K) 4096 float —— 本函数原来的 `d2` 暂存，改成整批切片
    //     `u.term` [120K,128K) 4096 float —— 同上（后半 [128K,136K) 是 `u.halves`，`Load` 结束即死）
    //     `u.plane(2)` [32K,40K) 8192 B —— `iT1B` 的新家（`plane(d)` 只在 `RadiusCellLoad` 与候选建表
    //       循环里写，收尾调用 `ExactFast` 时全部结束；`o0tie/o1tie` 在 `plane(1)`、`i32/o0row/o1row`
    //       在 `plane(0)`，都不碰这里）。`iT1B` 只要 `qb*kk <= 512` lane，8 KiB 绰绰有余。
    //   ⚠️ 压实槽仍在 `u.work[0, qb*kk) <= 512`（`GatherMask` 的逐查询预填防护不变），
    //      ⚠️ 自身剔除的暂存**不能**放 `u.work[0..)`（那会冲掉第一对已压实的槽）。
    // ===== [v2009 · 机制变量 1] `canB` 解锁到 `DD == 3`（c5）=====
    //   v1991 把 `DD == 3` 与 `nc = 80` **绑成一个变量**（两个改动同时进），`nc = 80` 把格循环
    //   翻倍、又把 `DD == 3` 的批处理一并抹掉了。在 `nc = 40`（c5）上 `DD == 3` 的锁没有任何理由：
    //     ① `iT1B` 的新家是 `u.plane(2)` [32K,40K) 8192 B —— `plane(2)` 只在 `RadiusCellLoad`
    //        （DD==3 的解交错目标）与 `RadiusCellGroup` 的候选建表循环里被写/读，**收尾调用本函数时
    //        全部结束**；本函数只读 `u.packed(0..3)`（`packed(0)` 起点 40K，与 plane(2) 不重叠）
    //        ⇒ 借 `plane(2)` 铺 `iT1B`（`rem*kk <= 512` lane，8 KiB 绰绰有余）对 `DD == 3`
    //        与对 `DD == 2` **同样安全**。
    //     ② 距离链与 `ignSame` 链里除了 `DD` 循环次数，一个 `DD` 相关的量都没有
    //        （`packed(d)` 逐维可用、`packed(3)` 是点号列，与 `DD` 无关）。
    //   ⇒ 每批 `DD*Tb + 2*DD - 1` 条宽 op 服务 `Tb` 条查询：c5 的 `al = 1984`（`Tb = 2`）从
    //     「每查询 ~11 条向量 op + 11 道屏障」降到「每批 11 条 + 6 道」，与 v1977 在 c4 上拿到的
    //     1.54× **同一机制**（`RadiusCellExactFast` 是 issue-bound，不是 lane-bound）。
    //   ⚠️ 判据：`DD == 2` 的整段行为逐位不变（同一个 `canB` 表达式只多了一个或项）。
    // ===== [v2009 · 机制变量 2] 批内 `CompareScalar` 合并成一条 =====
    //   父包（v1977 / v2006）在批内**逐查询**发 `CompareScalar(u.mask, dB[t*al], ..., al)`，
    //   即每批 `Tb` 条比较 + `Tb` 道 `PIPE_V`。掩码位图是**连续 bit** ⇒ 只要批内切片步长换成
    //   `as = ceil256(al)`，每片起始 bit 就是 256 的倍数 ⇒ 掩码字节偏移 `t*as/8` 恒为 32 B 倍数
    //   （`GatherMask` 的掩码基址硬要求），于是可以**一条** `CompareScalar(u.mask, dB, ..., tt)`
    //   算完整批，再用 `maskU[t*as/32]` 当第 `t` 条查询的掩码视图（`t*as/32` 是字的整数倍）。
    //   容量：`tt = Tb*as <= 4096` bit = 512 B = `u.mask` 的**全部**容量（`capacity/8`，见 §UB 表）。
    //   代价：`Mul`/`Add` 的 lane 数从 `Tb*al` 升到 `Tb*as`（c5 1984→2048 = +3.2%、
    //   c4 576→768 = +33%），换掉 `Tb-1` 条比较与 `Tb-1` 道屏障；`as == al` 时**零代价**。
    //   批宽不降才换步长：`TbS = min(4, 4096/as) >= Tb`（c4 `as = 768`: 4 >= 4 ✓、
    //   c5 `as = 2048`: 2 >= 2 ✓）；不满足时整批复位成父包的 `t*al` 步长 + 逐查询比较。
    //   等价性：位 `t*as + b` ↔ lane `t*as + b`（b < used <= al）；间隙 lane `[al, as)` 的位
    //   永远不被 `GatherMask` 读（它只读该片前 `used` 个 bit）⇒ 间隙里的 inf/nan 残值无害。
