import io
p = r"ops\radius\v504-f2bucket\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:60])
    s = s.replace(a, b)

# ---- pos 张量长度 + cnt2 ----
rep("    LocalTensor<int32_t>  pos (TPosition::VECCALC, oPOS, (uint32_t)(3 * F2_NCMAX + 2));",
    "    LocalTensor<int32_t>  pos (TPosition::VECCALC, oPOS, (uint32_t)(2 * F2_NCMAX + 2));\n"
    "    LocalTensor<int32_t>  cnt2(TPosition::VECCALC, oCN2, (uint32_t)(F2_NCMAX * F2_NBLKMAX));")

# ---- nx 容量：n + 7*ns*nblk + 8 ----
rep("""    const int64_t nx = n + 8 * F2_NCMAX + 8;""",
    """    // 桶序三平面容量 = n + **每 (桶,块) 段起点 8 元素对齐的填充**（≤ 7·ns·nblk）+ 8。
    //   不能写 `n + 64`：那只是"每桶一次对齐"的量，多块形状会被 7·ns·nblk 顶爆（本地 AB 抓到的第 1 个 bug）。
    const int64_t nx = n + 7 * F2_NCMAX * F2_NBLKMAX + 8;""")

# ---- pass A + 前缀 + pass B 整段重写 ----
a0 = "    for (int64_t c = 0; c < ns; ++c) {                    // 直方图 + 散列对账两套计数一起清零"
i0 = s.index(a0)
a1 = "        Adds(jf, jf, (float)valid, (uint32_t)NB);         // 下一块的 j 基址\n        PipeBarrier<PIPE_ALL>();\n    }\n"
i1 = s.index(a1) + len(a1)
new = """    const int64_t nblk = ((n + NB - 1) / NB);              // 建表块数
    for (int64_t c = 0; c < ns; ++c) {                    // len[] 清零
        pos.SetValue((uint32_t)(F2_NCMAX + c), 0);
    }
    for (int64_t t = 0; t < ns * nblk; ++t) {              // 每 (桶,块) 计数清零
        cnt2.SetValue((uint32_t)t, 0);
    }
    PipeBarrier<PIPE_ALL>();

    // ---- pass A：直方图（每个 (块, 桶) 一次 CompareScalar + 一次 GatherMask 取计数）----
    //   计数**按 (桶,块) 分开存**，不是按桶累加：pass B 里每块的落点要 8 元素对齐 ⇒ 每桶分成 nblk 段、
    //   每段各自从 8 对齐处起笔，段间填充槽靠**投毒**（x0 = 1e18 ⇒ d2 = inf ⇒ 永不命中）让查询期的
    //   "一格 = 一段 j 升序" 仍然成立（段按块号顺序排列 = j 升序；填充槽不会变成命中）。
    for (int64_t b = 0, nbase = 0; nbase < n; nbase += NB, ++b) {
        const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
        const uint32_t nvu = (uint32_t)valid;
        const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
        const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
        DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(p1, raw, ix, 4u, nvu);                     // 只按 x1 切桶 ⇒ pass A 只要 x1 平面
        PipeBarrier<PIPE_V>();
        Adds(cid, p1, -anc, al);
        Muls(cid, cid, inv, al);
        Adds(cid, cid, mg, al);
        Adds(cid, cid, -mg, al);
        Maxs(cid, cid, 0.0f, al);
        Mins(cid, cid, (float)(ns - 1), al);
        PipeBarrier<PIPE_V>();
        for (int64_t c = 0; c < ns; ++c) {
            CompareScalar(mk0, cid, (float)c, CMPMODE::EQ, al);
            PipeBarrier<PIPE_V>();
            uint64_t nc = 0;
            // dst 用 xs0i（容量 nx）：pass A 阶段它还空着
            GatherMask(xs0i, p1i, mk0.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, nc);
            cnt2.SetValue((uint32_t)(c * nblk + b), (int32_t)nc);
        }
        PipeBarrier<PIPE_ALL>();
    }

    // ---- 前缀：start[c] 8 元素对齐（32 B），len[c] = 各段填充后之和；某桶超一段掩码面 ⇒ 整臂交回 ----
    // 上限 `F2_LIM` 是**结构性**的，不是保守取值：查询期一段 = 一次 `CompareScalar` + 一次 `GatherMask`，
    //   掩码面每段只有 256 B = 2048 bit（`LV_RUN`）⇒ 单段点数 > 2048 就没法一次扫完。
    {
        int64_t acc = 0;
        for (int64_t c = 0; c < ns; ++c) {
            int64_t tot = 0;
            for (int64_t b = 0; b < nblk; ++b) {
                const int64_t q = (int64_t)cnt2.GetValue((uint32_t)(c * nblk + b));
                tot += ((q + 7) & ~((int64_t)7));
            }
            if (tot > F2_LIM) { return false; }
            const int64_t stx = ((acc + 7) & ~((int64_t)7));
            pos.SetValue((uint32_t)c, (int32_t)stx);
            pos.SetValue((uint32_t)(F2_NCMAX + c), (int32_t)tot);
            acc = stx + tot;
        }
        if (acc > nx) { return false; }
    }
    PipeBarrier<PIPE_ALL>();

    // ---- pass B：散列（每 (桶,块) 段 3 次 GatherMask 把 x0/x1/j 压实到桶序；顺带校验计数一致）----
    for (int64_t b = 0, nbase = 0; nbase < n; nbase += NB, ++b) {
        const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
        const uint32_t nvu = (uint32_t)valid;
        const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
        const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
        DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(p0, raw, ix, 0u, nvu);
        Gather(p1, raw, ix, 4u, nvu);
        PipeBarrier<PIPE_V>();
        Adds(cid, p1, -anc, al);
        Muls(cid, cid, inv, al);
        Adds(cid, cid, mg, al);
        Adds(cid, cid, -mg, al);
        Maxs(cid, cid, 0.0f, al);
        Mins(cid, cid, (float)(ns - 1), al);
        PipeBarrier<PIPE_V>();
        for (int64_t c = 0; c < ns; ++c) {
            const int64_t want = (int64_t)cnt2.GetValue((uint32_t)(c * nblk + b));
            if (want <= 0) { continue; }
            int64_t off = (int64_t)pos.GetValue((uint32_t)c);   // 段起点 = 本桶起点 + 前面各段（均 8 对齐）
            for (int64_t t = 0; t < b; ++t) {
                const int64_t q = (int64_t)cnt2.GetValue((uint32_t)(c * nblk + t));
                off += ((q + 7) & ~((int64_t)7));
            }
            CompareScalar(mk0, cid, (float)c, CMPMODE::EQ, al);
            PipeBarrier<PIPE_V>();
            uint64_t q0 = 0, q1 = 0, q2 = 0;
            GatherMask(xs0i[off], p0i, mk0.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, q0);
            GatherMask(xs1i[off], p1i, mk0.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, q1);
            GatherMask(jidi[off], jfi, mk0.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, q2);
            // 三张源共用同一个掩码 ⇒ 三个计数必须相等，且必须等于 pass A 记下的这个 (桶,块) 的计数
            //   （不等 = 掩码/落点语义意外 ⇒ 交回，此时一条 GM 输出都还没写）。
            if (q0 != q1 || q0 != q2 || (int64_t)q0 != want) { return false; }
            // 段尾到下一个 8 元素边界的填充槽 ⇒ x0 投毒（x1/j 随便，命中判据读不到就够）
            const int64_t pad = ((((int64_t)q0 + 7) & ~((int64_t)7)) - (int64_t)q0);
            for (int64_t t = 0; t < pad; ++t) { xs0.SetValue((uint32_t)(off + (int64_t)q0 + t), 1.0e18f); }
            PipeBarrier<PIPE_ALL>();
        }
        Adds(jf, jf, (float)valid, (uint32_t)NB);         // 下一块的 j 基址
        PipeBarrier<PIPE_ALL>();
    }
"""
s = s[:i0] + new + s[i1:]
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("rewritten")
