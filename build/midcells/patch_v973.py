# -*- coding: utf-8 -*-
# v973-row0v: 攒批臂里「行0（x 下标=查询号）」从逐命中 SetValue 改成每查询一次向量铺底。
import io, hashlib

P = r'ops\radius\v973-row0v\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

def rep(s, old, new):
    assert s.count(old) == 1, 'anchor %r count=%d' % (old[:40], s.count(old))
    return s.replace(old, new)

# ---- A. sink: 新增 skipVi（行0 已整段铺好则逐槽只写行1）----
s = rep(s,
"""struct RadiusGridSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    bool    burst;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        u0.SetValue(t, vi);
        u1.SetValue(t, vj);
    }
};""",
"""struct RadiusGridSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    bool    burst;
    // [v973 · 本包唯一变量] 行0 已按查询整段向量铺好 ⇒ 逐命中只写行1（行0 的 -1 尾段见 chunk 收尾段）
    bool    skipVi;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        if (skipVi) { u1.SetValue(t, vj); return; }
        u0.SetValue(t, vi);
        u1.SetValue(t, vj);
    }
};""")

# ---- B. 建 sink 时初始化 ----
s = rep(s,
"""        sk.ubase = sbase;
        sk.burst = bs;""",
"""        sk.ubase = sbase;
        sk.burst = bs;
        sk.skipVi = false;""")

# ---- C. 向量铺底：铺完 -1 之后，把每个查询的 [q*kk, q*kk+kk) 行0 铺成查询号 ----
s = rep(s,
"""            Duplicate(w0v, (int32_t)-1, (uint32_t)(2 * nslot));
            Duplicate(w1v, (int32_t)-1, (uint32_t)(2 * nslot));
            SetFlag<HardEvent::V_S>(0);   // 铺底（向量写 UB）-> 下面逐槽标量写命中槽
            WaitFlag<HardEvent::V_S>(0);""",
"""            Duplicate(w0v, (int32_t)-1, (uint32_t)(2 * nslot));
            Duplicate(w1v, (int32_t)-1, (uint32_t)(2 * nslot));
            // ===== [v973 · 本包唯一变量] 行0（= 查询号 qi）从「逐命中 2 次 SetValue 里的那 1 次」
            //   改成「每查询 1 次 Duplicate + 1 次 Cast(int32->int64) 铺满整段 kk 槽」。
            //   依据（v870 自己的 cells 臂 L1565-1571，同文件 8/8 Pass 的真机形态）：
            //     `Duplicate(u.i32, i, kk) -> Cast(u.o0row, u.i32, CAST_NONE, kk)` 已经在跑。
            //   账单（v464 注释里 c3 每核 1920 槽的原始预算）：2 次 UB SetValue/槽 ≈ 20 µs/核，
            //   本次去掉**一半**的逐槽写 => 预期 c3 −8~−15%。c6 不触发（它 `bs=false`，走标量臂）。
            //   安全边界（全部 fail-closed，任一不满足 skipVi 保持 false ⇒ 与父包逐字节相同）：
            //     ① kk % 8 == 0（int32 铺底 32 B 粒度 = 8 lane；int64 Cast 落点 32 B = 4 lane）
            //     ② kk <= NB（临时 int32 缓冲复用死槽 oIX，容量 NB 个 int32）
            const bool r0v = ((kk & 7) == 0) && (kk <= NB);
            if (r0v) {
                LocalTensor<int32_t> tvi(TPosition::VECCALC, oIX, (uint32_t)NB);
                PipeBarrier<PIPE_V>();
                for (int64_t q = 0; q < nq; ++q) {
                    Duplicate(tvi, (int32_t)(qbase + q), (uint32_t)kk);
                    Cast(sk.u0[(uint32_t)(q * kk)], tvi, RoundMode::CAST_NONE, (int32_t)kk);
                }
                sk.skipVi = true;
            }
            SetFlag<HardEvent::V_S>(0);   // 铺底（向量写 UB）-> 下面逐槽标量写命中槽
            WaitFlag<HardEvent::V_S>(0);""")

# ---- D. chunk 收尾：行0 的未命中尾段回填 -1（等价于原来逐槽 radiusPut2(-1,-1) 的那一半）----
s = rep(s,
"""        // ---- [v464] chunk 攒批落 GM：两行各一次 DataCopyPad（块内切片上限 WCHUNK 槽）----""",
"""        // ---- [v973] 行0 尾段回填：命中数 cnt < kk 的查询，把 [align4(cnt), kk) 的行0 铺回 -1 ----
        //   等价物是原来逐槽 `RadiusPut2(-1,-1)` 的那一半（父包在 bs 臂上靠 chunk 开头的 -1 铺底达成，
        //   本包给行0 铺的是查询号，所以未命中槽必须在这里补回 -1）：
        //     cnt == 0  ⇒ a4 == 0 ⇒ 整段 kk 铺回 -1（该查询全不中，契约要求 (-1,-1)）
        //     cnt == kk ⇒ 跳过（整段都是命中，行0 = qi 正确）
        if (sk.skipVi) {
            LocalTensor<int32_t> u0w = sk.u0.ReinterpretCast<int32_t>();
            for (int64_t q = 0; q < nq; ++q) {
                const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
                if (cs >= kk) { continue; }
                const int64_t a4 = (cs + 3) & ~(int64_t)3;
                if (a4 >= kk) { continue; }
                Duplicate(u0w[(uint32_t)(2 * (q * kk + a4))], (int32_t)-1,
                          (uint32_t)(2 * (kk - a4)));
            }
            PipeBarrier<PIPE_ALL>();   // 向量写 -> 下面 MTE3 读（每 chunk 一次，不在每查询热路上）
        }

        // ---- [v464] chunk 攒批落 GM：两行各一次 DataCopyPad（块内切片上限 WCHUNK 槽）----""")

data = s.encode('utf-8')
assert b'\r\n' not in data, 'CRLF!'
io.open(P, 'wb').write(data)
print('WROTE', P, 'size', len(data), 'md5', hashlib.md5(data).hexdigest().upper())
