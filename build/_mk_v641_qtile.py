# -*- coding: utf-8 -*-
"""v641-qtile: 把 RadiusGridScan 的「逐查询两屏障」内层摊成「每 query-tile 两屏障」。

血统 v639-duptail（md5 148948B55F0B883E26BCDBD7E89A7F83 / 143 126 B）。
唯一变量 = 查询内层的流水边界粒度（屏障数 2*nq -> 2*ceil(nq/qt)），
不改扫描序、不改掩码参数、不改记账、不改写端、不改 UB 既有槽地址。
"""
import io, hashlib

P = r"ops\radius\v641-qtile\op_kernel\radius.cpp"
s = io.open(P, encoding="utf-8", newline="").read()
n0 = len(s.encode("utf-8"))
md5_0 = hashlib.md5(s.encode("utf-8")).hexdigest().upper()
assert md5_0 == "148948B55F0B883E26BCDBD7E89A7F83", md5_0


def sub1(old, new, tag):
    global s
    c = s.count(old)
    assert c == 1, "ANCHOR %s count=%d" % (tag, c)
    s = s.replace(old, new)
    print("  patched", tag)


# ---------- (1) 函数级：tile 区间的容量反解（紧接 wOK 静态闸之后）----------
sub1(
    """    const bool wOK = (wEnd <= (188u * 1024u));
    (void)wOK;
""",
    """    const bool wOK = (wEnd <= (188u * 1024u));
    (void)wOK;
    // ===== [v641 · 本包唯一变量] 查询 tile 的容量反解 ==============================
    //   tile 用「攒批双缓冲」这块 UB（oW0..wEnd，64 KB）：`bs == false` 的格子上它是**空的**
    //   （c4/c5/c3 的 nslot = nq*kk 远超 WSLOT=4096 ⇒ 攒批本来就关着），所以不挪任何既有槽地址。
    //   每片 = NB*4 B（d2 的副本，命中压实后**就地覆盖**该片）+ 一张掩码 MKQ B。
    const uint32_t MKQ   = ((LV_MK + 63u) & ~63u);                     // 每条查询的掩码槽宽
    const uint32_t spare = (wEnd > oW0) ? (wEnd - oW0) : 0u;
    int64_t qt = (int64_t)(spare / (uint32_t)((uint32_t)(NB * 4) + MKQ));
    if (qt > 8) { qt = 8; }
    //   tCap：区间真在预算内 且 至少能装两条（qt==1 与血统等价，不做）
    const bool tCap = (wEnd <= (188u * 1024u)) && (qt >= 2);
""",
    "tile-calc")

# ---------- (2) chunk 内：本 chunk 是否走 tile（攒批开着就不能用这块 UB）----------
sub1(
    """        sk.burst = bs;
        // ===== [v626 · 唯一变量]""",
    """        sk.burst = bs;
        const bool tON = tCap && (!bs);     // [v641] bs 开着时 oW0/oW1 是攒批缓冲，不能用
        (void)tON;
        // ===== [v626 · 唯一变量]""",
    "tile-flag")

# ---------- (3) 内层：tile 臂 + 原逐查询臂（原样保留为 fallback）----------
OLD_HEAD = """            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----
            for (int64_t q = 0; q < nq; ++q) {
"""
NEW_HEAD = """            // ===== [v641 · 本包唯一变量] 查询 tile：qt 条活跃查询一轮四段 ==============
            //   血统每条查询 2 次全屏障（L1295 PIPE_V 掩码→压实、L1299 PIPE_ALL 压实→标量取槽），
            //   本包把这两次摊到 qt 条上：qt 条各写自己那片 d2 与掩码 ⇒ 一次 PIPE_V 之后连发
            //   qt 次 GatherMask ⇒ 一次 PIPE_ALL 之后逐查询逐字沿用血统的取槽/记账。
            //   扫描序不变：tile 内按 q 升序、片内掩码位序 = 块内点序 ⇒ 与血统**同一张全局命中表**。
            //   qt==0/1 或攒批开着 ⇒ 走下面逐字未改的血统内层（fail-closed）。
            if (tON) {
                for (int64_t q0 = 0; q0 < nq; q0 += qt) {
                    int64_t act[8];
                    int64_t na = 0;
                    const int64_t qe = (q0 + qt < nq) ? (q0 + qt) : nq;
                    for (int64_t q = q0; q < qe; ++q) {
                        if (qfl.GetValue((uint32_t)q) == 0u) { act[na] = q; ++na; }
                    }
                    if (na == 0) { continue; }
                    // ① 距离段：每条查询写自己那片（片距 NB*4，只用 [0, al) 个 lane）
                    for (int64_t m = 0; m < na; ++m) {
                        const int64_t q = act[m];
                        const float yy0 = qy0.GetValue((uint32_t)q);
                        const float yy1 = qy1.GetValue((uint32_t)q);
                        const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;
                        LocalTensor<float> dm(TPosition::VECCALC,
                                              (uint32_t)(oW0 + (uint32_t)m * (uint32_t)(NB * 4)),
                                              (uint32_t)NB);
                        Adds(dm, c0, -yy0, al);
                        Mul(dm, dm, dm, al);
                        Adds(tt, c1, -yy1, al);
                        Mul(tt, tt, tt, al);
                        Add(dm, dm, tt, al);
                        if (DD == 3) {
                            Adds(tt, c2, -yy2, al);
                            Mul(tt, tt, tt, al);
                            Add(dm, dm, tt, al);
                        }
                        LocalTensor<uint8_t> mq(TPosition::VECCALC,
                                                (uint32_t)(oW0 + (uint32_t)(qt * (int64_t)(NB * 4)) +
                                                           (uint32_t)m * MKQ), MKQ);
                        CompareScalar(mq, dm, a.r2, CMPMODE::LE, al);
                    }
                    PipeBarrier<PIPE_V>();        // 全部掩码写完 -> 下面连发压实
                    uint64_t sv[8];
                    for (int64_t m = 0; m < na; ++m) {
                        LocalTensor<float> dm(TPosition::VECCALC,
                                              (uint32_t)(oW0 + (uint32_t)m * (uint32_t)(NB * 4)),
                                              (uint32_t)NB);
                        LocalTensor<int32_t> sm = dm.ReinterpretCast<int32_t>();   // 就地覆盖本片
                        LocalTensor<uint8_t> mq(TPosition::VECCALC,
                                                (uint32_t)(oW0 + (uint32_t)(qt * (int64_t)(NB * 4)) +
                                                           (uint32_t)m * MKQ), MKQ);
                        sv[m] = 0;
                        GatherMask(sm, ix.ReinterpretCast<int32_t>(), mq.ReinterpretCast<uint32_t>(),
                                   true, nvu, {1, 1, 0, 0}, sv[m]);
                    }
                    PipeBarrier<PIPE_ALL>();      // V(压实) 写完 -> 标量取槽（血统每查询一次，这里每 tile 一次）
                    for (int64_t m = 0; m < na; ++m) {
                        const int64_t q = act[m];
                        LocalTensor<int32_t> sm(TPosition::VECCALC,
                                                (uint32_t)(oW0 + (uint32_t)m * (uint32_t)(NB * 4)),
                                                (uint32_t)NB);
                        int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                        int64_t nh = (int64_t)sv[m];
                        if (nh > (int64_t)NB) { nh = (int64_t)NB; }
                        for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sm.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            if (!(a.ignSame && g == qbase + q)) {
                                RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                        qct.SetValue((uint32_t)q, (uint32_t)cntq);
                        if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
                    }
                }
            } else {
            // ---- 逐查询（血统原路，tile 不可用时逐字保留）----
            for (int64_t q = 0; q < nq; ++q) {
"""
sub1(OLD_HEAD, NEW_HEAD, "tile-body")

sub1(
    """                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
            }
            PipeBarrier<PIPE_V>();
""",
    """                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
            }
            }
            PipeBarrier<PIPE_V>();
""",
    "tile-close")

body = s.encode("utf-8")
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\r\t"]
assert "\r" not in s
io.open(P, "wb").write(body)
print("kernel: %d B -> %d B  md5=%s" % (n0, len(body), hashlib.md5(body).hexdigest().upper()))
