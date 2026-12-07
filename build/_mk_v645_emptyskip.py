# -*- coding: utf-8 -*-
"""v645-emptyskip：无命中 chunk 直接跳过（CompareScalar + GatherMask + 取出 全部不执行）。

- 语义**精确等价**：只有当「本 chunk 所有有效点 d2 > r2」时才跳过，跳过的正是「零命中」的那段。
- fail-closed：bs == true（攒批格）或 UB 不够时整段不启用，行为与 v639 逐字节相同。
- 归约形态逐字来自 v110-vec / refs 的 7 参 `WholeReduceMax(dst, src, mask, rep, 1, 1, 8)`（真机证过）。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v639-duptail"
DST = r"ops\radius\v645-emptyskip"

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))

K = os.path.join(DST, r"op_kernel\radius.cpp")
kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == "148948B55F0B883E26BCDBD7E89A7F83"
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

# ---------- ① 在逐查询内层入口加「空 chunk 测试」 ----------
ANCH1 = """                // d2 = (x0-y0)^2 + (x1-y1)^2 [+ (x2-y2)^2] —— 与标量 oracle 的累加次序逐位相同
                Adds(d2, c0, -yy0, al);
"""
assert s.count(ANCH1) == 1
INS1 = """                // d2 = (x0-y0)^2 + (x1-y1)^2 [+ (x2-y2)^2] —— 与标量 oracle 的累加次序逐位相同
                Adds(d2, c0, -yy0, al);
"""
# 测试段要放在 d2 完全算完之后 ⇒ 锚在 CompareScalar 之前
ANCH2 = """                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
"""
assert s.count(ANCH2) == 1
INS2 = """                // ===== [v645 · 本发唯一变量] 空 chunk 跳过：全体远离 ⇒ Compare/Gather/取出 全不执行 =====
                //   为什么：ms 三格 11~14× 落后，而「压实的微分成本」是最大嫌疑（v644 正在量它）。
                //   判据（精确等价）：min(d2) > r2 ⇒ 本 chunk 零命中 ⇒ 跳过与执行的结果逐位相同。
                //   做法：先取 `-d2` 的**两级** WholeReduceMax ⇒ 1 个标量值 = -min(d2)：
                //     第一级 per-64-lane（rep = nvu/64，repStride 8 ⇒ 每组出 1 个），第二级把 32 个组值压成 1 个。
                //   `WholeReduceMax(dst, src, mask, rep, 1, 1, 8)` 的 7 参形态是本仓真机证过的
                //   （refs/others/code/op_kernel/linalg_pinv.cpp:70，v110-vec 用过）。
                //   fail-closed：只有 bs == false（死区 [oW0,wEnd) 空着）才启用；否则整段不编译进热路。
                if (gsOK) {
                    Muls(ttx, d2, -1.0f, al);
                    PipeBarrier<PIPE_V>();
                    WholeReduceMax(g64, ttx, gm64, nrep, 1, 1, 8);
                    PipeBarrier<PIPE_V>();
                    WholeReduceMax(g1, g64, gm64, 1, 1, 1, 8);
                    PipeBarrier<PIPE_ALL>();          // V 规约 → 标量读
                    if (g1.GetValue(0u) < -a.r2) {
                        continue;                     // 本 chunk 零命中，逐位等价于跑完再发现 nh == 0
                    }
                }
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
"""
s = s.replace(ANCH2, INS2)

# ---------- ② 死区 tensor + 标志（在既有 tensor 定义之后） ----------
ANCH3 = """    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);   // 字节偏移 e*(DD*4)（Gather 用；uint32 是第 140/144 炮证过的形态）
"""
assert s.count(ANCH3) == 1
INS3 = ANCH3 + """    // [v645] 空 chunk 跳过用的死区小槽（只在 bs == false 时使用；bs == true 时 wEnd-oW0 是攒批槽）
    const bool gsOK = (!bs) && (NB >= 64);
    const int64_t nrep = (int64_t)((nvu + 63) / 64);
    LocalTensor<float>    ttx (TPosition::VECCALC, (uint32_t)oW0, (uint32_t)NB);
    LocalTensor<float>    g64 (TPosition::VECCALC, (uint32_t)wEnd - (uint32_t)512, (uint32_t)64);
    LocalTensor<float>    g1  (TPosition::VECCALC, (uint32_t)wEnd - (uint32_t)256, (uint32_t)8);
    uint64_t gm64[2] = { ~0ULL, ~0ULL };
"""
s = s.replace(ANCH3, INS3)
assert s.count("v645 · 本发唯一变量") == 1
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
print("base md5 = 148948B55F0B883E26BCDBD7E89A7F83")
print("new  md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B  (+%d B)" % (len(nb) - len(kb)))
