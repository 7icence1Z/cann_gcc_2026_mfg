// ===== [v1980] 掩码位扫描的 ctz：`v653-bitscan` L1460-1469 `RadiusF2Ctz` 的逐级同构写法 =====
//   本仓真机 8/8 Pass 的唯一一手口径（`v653-bitscan`，掩码 LSB-first 即在该发证实，§0.7 第 4 条）。
//   全部是 `uint32_t` 的移位与按位与：**无内建函数、无循环、无浮点** ⇒ 不触发 AICore 的强转禁令。
//   只在 `x != 0` 时调用（调用点由 `bits != 0` 保证）。
__aicore__ inline int32_t RadiusSplitCtz32(uint32_t x) {
    int32_t b = 0;
    if ((x & 0x0000FFFFu) == 0u) { b += 16; x >>= 16; }
    if ((x & 0x000000FFu) == 0u) { b += 8;  x >>= 8; }
    if ((x & 0x0000000Fu) == 0u) { b += 4;  x >>= 4; }
    if ((x & 0x00000003u) == 0u) { b += 2;  x >>= 2; }
    if ((x & 0x00000001u) == 0u) { b += 1; }
    return b;
}
//   64 位版：低 32 位非零 ⇒ 直接那 32 位的 ctz；否则高 32 位的 ctz + 32。整数↔整数，合法。
__aicore__ inline int32_t RadiusSplitCtz64(uint64_t x) {
    const uint32_t lo = (uint32_t)(x & 0xFFFFFFFFull);
    if (lo != 0u) { return RadiusSplitCtz32(lo); }
    return 32 + RadiusSplitCtz32((uint32_t)(x >> 32));
}

// ===== [v1980 · 本包唯一机制变量] 架构 D：管道裂解（向量只留距离 + 整批 `CompareScalar`）=====
//
// ## 唯一变量
//   只改 `RadiusCellExactFast`（及其进入闸 `fastOk`）。`op_host/radius.cpp`、`radius_tiling.h`、
//   `tiling_key_radius.h` 与 `v1977-cells-t2-d3` **逐字节相同**（md5 见 NOTES.md），
//   `RadiusCellExact` / `RadiusCellRows` / `RadiusCellGroup` 的其余逻辑不动。
//
// ## 与父包 v1977 `RadiusCellExactFast` 的差别（四个构件整段删除）
//   父包每查询都要付：`Duplicate(work,-1,kk)` → `CompareScalar` → 逐查询全宽 `GatherMask`
//   （两个 `uint64_t&` 出参 ⇒ 每查询两次 `PipeBarrier<PIPE_ALL>()`）→ `Cast` 三段（o0 魔数链 + o1 行）
//   → `DataCopyPad` 落盘。本包把它们**全删**，改由标量管道承担掩码走查与写回：
//     ① **`GatherMask` 整段消失**（c5 上最贵的 op，也是唯一带 `uint64_t&` 出参、逼两次 `PIPE_ALL` 的 op）；
//     ② **`ignSame` 的六条向量自身剔除链消失**（`Adds/Mul/Mins/Adds/Muls/Add` × `Tb`）——
//        改成逐命中的标量 `if (j == qi) continue;`，语义与父包 `RadiusCellExact` L1642 逐字同；
//     ③ **o0 行的四条浮点魔数链消失**（`Mins/Adds/Muls/Adds` + 一次 `Cast`）—— 标量直接写 `qi`；
//     ④ **`Duplicate` 预填 + 三段 `Cast` + `DataCopyPad` 落盘消失** —— 逐槽 `p0/p1[cnt]` 直接写 GM，
//        与父包 `RadiusCellExact` 的标量写回路径（L1643-1644 `a.o0[i*a.k+count]=i`）逐字同构。
//   向量侧每批只剩：`DD*rem` 条 `Adds`（铺 lane，替代父包的 `Duplicate`+`Sub`）→ 每维 1 条 `Mul`
//   → `DD-1` 条 `Add` → **整批 1 条 `CompareScalar`** ⇒ 每批 `DD*(rem+1)+DD-1` 条 op 服务 `rem` 条查询。
//
// ## 为什么这能快（机制，不是字节）
//   `AGENTS.md` §0.1 把「每查询一次 V→S」立为四个 µs 格共因；`v1971` 又用两条真机反证钉死
//   「`ExactFast` 的价 ∝ **每查询的向量 op 发射轮数**」。本包做两件事：
//   ① V→S 从**每查询一次**降到**每批一次**（`rem` 条查询共用一次 `CompareScalar` + 一次 `SetFlag<V_S>`）；
//   ② S 侧的走查 + 写回被掩码 ping-pong 双缓冲**藏进下一批的向量影子**里 ⇒ 标量不再是串行尾巴。
//   ⚠️ 本包**故意删掉真机跑过的 `GatherMask` 形态**：这是唯一的性能假设，预登记判据见 NOTES.md
//   （c4/c5 逐格 µs 必须同时下降，且 `_suite_cells` / `_suite_vec` / `v1032_pc` 全绿）。
//
// ## 掩码 ping-pong：零新增 UB
//   `u.mask`（[152K, 152K+512)，512 B = 4096 bit）本就正好装一整个 `tt <= 4096` lane 的批掩码；
//   第二块取 `u.plane(2)`（[32K, 40K) 8192 B）的**首 512 B** —— `ExactFast` 期间 `plane(2)` 全程无人
//   读写（`plane(d)` 只在 `RadiusCellLoad` 与候选建表循环里写，收尾调用时全部结束；`o0tie/o1tie` 在
//   `plane(1)`、`i32/o0row/o1row` 在 `plane(0)`）⇒ UB 末端一字节不增，总占用与父包逐字节相同。
//   64 位字视图：`al` 是 64 的倍数 ⇒ 每条查询恰好 `wordsPerQ = al >> 6` 个 `int64_t` 字（64 lane = 1 字）。
//   ⚠️ 用 `LocalTensor<int64_t>` 而**不是** `uint64_t`：`AGENTS.md` §0.7 第 7 条实证的是
//   `LocalTensor<int64_t>::GetValue`（`v658-mk64` 真机 8/8 Pass）；位运算前 `(uint64_t)` 强转
//   （整数↔整数，AICore 禁的只是无符号↔浮点）。
//
// ## 掩码位序：逐字照抄 `v653-bitscan`（本仓真机 8/8 Pass 的唯一一手口径）
//   LSB-first（§0.7 第 4 条已证）：`bit = ctz(word)`、清最低位 `bits &= bits - 1`。
//   `RadiusSplitCtz32` 是 `v653-bitscan` L1460-1469 `RadiusF2Ctz` 的**逐级同构写法**（无内建函数、
//   无循环、无浮点的 5 级二分）；64 位版只多一步「低 32 位为零 ⇒ 先移 32 再加 32」。
//   掩码字间顺序 = 字 0 装 lane 0..63（小端下低半字 = lane 0..31）⇒ 走查顺序 = lane 升序 =
//   **候选表升序** = 父包 `GatherMask` 的压实保序 ⇒ first-K 截断与父包逐位同。
//
// ## 流水调度（每对 `SetFlag`/`WaitFlag` 严格 1-to-1）
//   写成一个 `for (int b = 0; b <= nbat; ++b)`（首轮只发向量、末轮只做标量，无重复代码块）：
//     `b>=2 && b<nbat` : `WaitFlag<S_V>(b&1)`   本批要写的缓冲，两批之前那次标量走查已读完
//     `b<nbat`         : 发批 b 的向量到 `mk[b&1]`；`SetFlag<V_S>(b&1)`
//     `b>=1`           : `WaitFlag<V_S>((b-1)&1)`；标量走查+写回批 `b-1`；`SetFlag<S_V>((b-1)&1)`
//   账：V_S `set = nbat`、`wait = nbat`（`b ∈ [1, nbat]` 各一次）⇒ **恒等**；
//       S_V `set = nbat`、`wait = nbat-2`（`b ∈ [2, nbat-1]`）+ 收尾逐缓冲清 1 次（用过的缓冲恰好欠 1 次）⇒ 恒等。
//   数据冒险：批 `b` 的向量只写 `mk[b&1]`/`dB`/`tB`，标量只读 `mk[(b-1)&1]` 与 `u.packed(3)`、
//   只写 GM 与 `p0/p1` ⇒ 两条管道无共享写。`u.dist`/`u.term` 只被向量用，批间复用无需跨管道同步。
//
// ## 边界（老实说）
//   * `Tb` 上限 16（不是 4）：`al = 512 ⇒ Tb = 8`、`al = 256 ⇒ Tb = 16`、`al ∈ [1664,2048] ⇒ Tb = 2`，
//     且 **`Tb == 1`（`al > 2048` 的 c5 核 / 大用例）照样走这条路径** —— 单查询也净省一次
//     `GatherMask` + 一次 `Duplicate` + 魔数链 + 三次 `Cast` + 两次 `PIPE_ALL`。
//   * `[used, al)` 的尾部 lane：`packed(d)` 是 1e30f 哨兵（平方溢出成 `+inf`，`inf <= r2` 为假）⇒
//     本来就不会置位；**仍**保留 `if (idx >= used) break;` 的显式截断，不依赖数值性质。
//   * `fastOk` 已去掉 `a.r2 < 1.0e28f` 补偿门（那条界只服务父包的 `+1e30` 魔数链，本包不再改 `d2`）
//     与 `o0/o1` 的 32 B 对齐门（标量存不要求对齐；`RadiusQueryCells` L2070 已要求 `o0` 64 B 对齐）。
//     **保留** `(kkG & 7) == 0`：`kk*8` 字节必须是 64 B 缓存行的整数倍，否则相邻查询共享缓存行，
//     标量逐槽写回会撕裂邻居。
template<int DD>
__aicore__ inline void RadiusCellExactFast(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                           int first, int nq, int used) {
    if (used <= 0 || nq <= 0) { return; }
    const int al = (used + 63) & ~63;              // 64 的倍数（CompareScalar 的 count 必须 64 对齐）
    const int kk = (int)a.k;
    // 批宽：`rem*al <= 4096`（`u.dist`/`u.term` 各 4096 float）；上限 16 只为压住 S 侧的等待长度。
    int Tb = 4096 / al;
    if (Tb > 16) { Tb = 16; }
    if (Tb < 1) { Tb = 1; }
    const int wordsPerQ = al >> 6;                 // 每条查询的掩码字数（64 lane = 1 个 int64_t）
    LocalTensor<uint8_t> mask0 = u.mask;                                    // [152K, 152K+512)
    LocalTensor<uint8_t> mask1(TPosition::VECCALC, 32*1024, 512u);          // plane(2) 死区首 512 B
    LocalTensor<float> dB = u.dist;
    LocalTensor<float> tB = u.term;
    const int nbat = (nq + Tb - 1) / Tb;
    for (int b = 0; b <= nbat; ++b) {
        // ---- S_V：本批要写的掩码缓冲，两批之前那次标量走查已读完 ----
        if (b >= 2 && b < nbat) { WaitFlag<HardEvent::S_V>(b & 1); }
        // ---- V：批 b 的距离链 + 整批一次 `CompareScalar`（极致精简，只有 4 类 op）----
        if (b < nbat) {
            const int q0 = b * Tb;
            const int rem = (nq - q0 < Tb) ? (nq - q0) : Tb;
            const int tt = rem * al;               // 64 的倍数，<= 4096
            for (int d = 0; d < DD; ++d) {
                auto tgt = d ? tB : dB;
                // 每维的 `rem` 条 `Adds` 互相独立（切片互不重叠、只读 `u.packed(d)`）⇒ 中间不插屏障
                for (int t = 0; t < rem; ++t) {
                    Adds(tgt[t * al], u.packed(d), -u.ys.GetValue(d * 512 + q0 + t), (uint32_t)al);
                }
                PipeBarrier<PIPE_V>();
                Mul(tgt, tgt, tgt, (uint32_t)tt);
                PipeBarrier<PIPE_V>();
                if (d) { Add(dB, dB, tgt, (uint32_t)tt); PipeBarrier<PIPE_V>(); }
            }
            LocalTensor<uint8_t> mkb = (b & 1) ? mask1 : mask0;
            CompareScalar(mkb, dB, a.r2, CMPMODE::LE, (uint32_t)tt);
            SetFlag<HardEvent::V_S>(b & 1);        // 整批结束，只需一次 V→S
        }
        // ---- S：走查批 b-1 的掩码 + 标量写回（在批 b 的向量影子里执行）----
        if (b >= 1) {
            const int pb = b - 1;
            const int q0s = pb * Tb;
            const int rems = (nq - q0s < Tb) ? (nq - q0s) : Tb;
            WaitFlag<HardEvent::V_S>(pb & 1);
            LocalTensor<int64_t> mk64 = ((pb & 1) ? mask1 : mask0).ReinterpretCast<int64_t>();
            for (int t = 0; t < rems; ++t) {
                const int64_t qi = epoch + (int64_t)u.rows.GetValue((uint32_t)(first + q0s + t));
                __gm__ int64_t *p0 = &a.o0[qi * kk];
                __gm__ int64_t *p1 = &a.o1[qi * kk];
                int32_t cnt = 0;
                const uint32_t wBase = (uint32_t)(t * wordsPerQ);
                bool over = false;
                for (int w = 0; w < wordsPerQ && cnt < kk && !over; ++w) {
                    uint64_t bits = (uint64_t)mk64.GetValue(wBase + (uint32_t)w);
                    if (bits == 0ull) { continue; }
                    const int baseIdx = w << 6;
                    while (bits != 0ull && cnt < kk) {
                        const int bit = (int)RadiusSplitCtz64(bits);   // LSB-first：最低置位 = 最小 lane
                        bits &= (bits - 1ull);                        // 清最低位
                        const int idx = baseIdx + bit;
                        if (idx >= used) { over = true; break; }       // 防 `[used, al)` 尾部补位
                        // `packed(3)` 存的是点号的精确 float（`j < 2^24`）⇒ **先 int32_t 再 int64_t**，
                        // 绝不用无符号（AICore 禁无符号↔浮点，此处是有符号→整数）。
                        const int64_t j = (int64_t)(int32_t)u.packed(3).GetValue((uint32_t)idx);
                        if (a.ignSame && j == qi) { continue; }
                        p0[cnt] = qi;
                        p1[cnt] = j;
                        ++cnt;
                    }
                }
                for (; cnt < kk; ++cnt) { p0[cnt] = -1; p1[cnt] = -1; }   // 尾空槽 (-1,-1)
            }
            SetFlag<HardEvent::S_V>(pb & 1);
        }
    }
    // 收尾：把 S_V 的挂账逐缓冲各清 1 次（用过的缓冲恰好欠 1 次，与上面的 `SetFlag` 1-to-1）
    WaitFlag<HardEvent::S_V>(0);
    if (nbat >= 2) { WaitFlag<HardEvent::S_V>(1); }
    // 标量 GM 存之后再交还给下一个格组（与父包 `RadiusCellExact` 用 `PIPE_ALL` 收尾同口径）
    PipeBarrier<PIPE_ALL>();
}
