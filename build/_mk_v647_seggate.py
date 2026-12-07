# -*- coding: utf-8 -*-
"""v647-seggate：分段压实（标量掩码字门，不用 WholeReduceMax），且只在 ms 格开。

v646-segather 判题机 = **WA prec 0.953**（c1），后面全部 Skipped，且 c1 还慢 1.75 µs。
最可疑的是 `WholeReduceMax` 的结果落点（本仓注释写 `gg[r*8]`，但 shim 的 FPGATE_LAND 可 2 可 8
⇒ 本地 PASS 对落点零信息）。⇒ 门换成**本仓 v352 真机跑过的形态**：掩码是
`CompareScalar(mk8, d2, r2, LE, al)` 写的位数组，直接**标量读 32 位掩码字**判该 64 段是否全零
（全零判据与位序无关，v350 那条"bit 序未知"的坑不碰），非空段才 `GatherMask(..., 64, ...)`。
零 `WholeReduceMax`、零新 API、零规约指令。

按形状态派发：`nqAll * k > 4096` 才开分段门（正是 c4/c5 这类大 m 格）。四个 µs 格与 c6 走原分支
⇒ **执行的操作与 v639 逐条相同**，把 v646 在 c1 上白付的 1.75 µs 门税一起挡在外面。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v639-duptail"
DST = r"ops\radius\v647-seggate"
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))
K = os.path.join(DST, r"op_kernel\radius.cpp")

kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == "148948B55F0B883E26BCDBD7E89A7F83", "基线 md5 不符"
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

# ---------- ① 分段门谓词 ----------
NB_OLD = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;
"""
assert s.count(NB_OLD) == 1
s = s.replace(NB_OLD, NB_OLD + """    // [v647] 分段压实门：只有「每核查询数 × k 大」的格子（c4/c5 这类大 m）才开。
    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);
""")

# ---------- ② 压实段 ----------
START = "                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);\n"
ENDMK = "                qct.SetValue((uint32_t)q, (uint32_t)cntq);\n"
i = s.index(START)
j = s.index(ENDMK, i)
orig = s[i:j]
assert 1000 < len(orig) < 6000, len(orig)

CNTQ = "                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);\n"
assert orig.count(CNTQ) == 1
orig2 = orig.replace(CNTQ, "")                                   # 提到 if 之前，两支共用
body = orig2.splitlines(True)[1:]                                # 去掉开头的 CompareScalar 那行
assert body and not body[0].strip(), body[:1]
body_txt = "".join(("    " + ln) if ln.strip() else ln for ln in body)

NEW = (
    "                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);\n"
    "                PipeBarrier<PIPE_V>();\n"
    "                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);\n"
    "                if (!segGate) {\n"
    + body_txt +
    "                } else {\n"
    "                    // ===== [v647 · 本发唯一变量] 分段压实：只压「有命中的 64 段」=====\n"
    "                    //   判据仍是上面那一次 `CompareScalar`（与基线逐位相同）⇒ 命中集合逐位相同；\n"
    "                    //   本支只改「怎么取出来」：64 段掩码字全零的段直接跳过，不为它付压实 lane 钱。\n"
    "                    //   门 = 标量读 32 位掩码字（本仓 v352 真机跑过的形态；全零判据与位序无关）。\n"
    "                    LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));\n"
    "                    PipeBarrier<PIPE_ALL>();             // V(CompareScalar) 写完掩码 → 标量读掩码字\n"
    "                    const int32_t nseg = (int32_t)(al >> 6);\n"
    "                    for (int32_t s = 0; s < nseg && cntq < kk; ++s) {\n"
    "                        // 每 64 段 = 2 个 uint32 掩码字；两字全零 ⇒ 该段一个命中都没有\n"
    "                        if ((mkw.GetValue((uint32_t)(s * 2)) | mkw.GetValue((uint32_t)(s * 2 + 1))) == 0u) { continue; }\n"
    "                        LocalTensor<uint32_t> ixseg(TPosition::VECCALC, (uint32_t)(oIXB + (uint32_t)(s * 64) * 4u), 64u);\n"
    "                        LocalTensor<uint32_t> mkseg(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)(s * 8)), 2u);\n"
    "                        uint64_t selv = 0;\n"
    "                        GatherMask(sel, ixseg.ReinterpretCast<int32_t>(), mkseg, true, 64,\n"
    "                                   {1, 1, 0, 0}, selv);\n"
    "                        PipeBarrier<PIPE_ALL>();             // V(GatherMask) 写完 → 标量读 sel\n"
    "                        int64_t nh = (int64_t)selv;\n"
    "                        if (nh > 64) { nh = 64; }            // 防御：出参异常时不许越读 UB\n"
    "                        for (int64_t r = 0; r < nh && cntq < kk; ++r) {\n"
    "                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));\n"
    "                            if (!(a.ignSame && g == qbase + q)) {\n"
    "                                RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);\n"
    "                                ++cntq;\n"
    "                            }\n"
    "                        }\n"
    "                    }\n"
    "                }\n"
)
s = s[:i] + NEW + s[j:]
assert s.count("v647 · 本发唯一变量") == 1
assert s.count("if (!segGate) {") == 1
assert s.count("const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);") == 1
assert s.count("int64_t cntq = (int64_t)qct.GetValue") == 1
assert s.count("WholeReduceMax(gg, tt, m64, nseg, 1, 1, 8)") == 0   # 本包不用规约（落点 2/8 未定，见 v639 L657-658）
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
assert b"\r" not in nb
print("new md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B (+%d B)" % (len(nb) - len(kb)))
