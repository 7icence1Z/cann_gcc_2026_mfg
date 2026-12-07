# -*- coding: utf-8 -*-
"""从 v648（纪录 32.61）一次造三只单变量包：

  v653-bitscan  : segGate 臂的「32 lane 段 × GatherMask + PIPE_ALL」→ **标量位扫描**（dig-ref M5 / v570 形态）
  v651-wslot    : 攒批槽数上限从常数 4096 → 按 188 KB 余量反算（dig-write 候选 A）
  v654-novpipe  : 删掉 CompareScalar 之后那一次冗余的 `PipeBarrier<PIPE_V>`（dig-compact C1）

三只都从 v648 复制、只改一处，各自断言锚点唯一。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v648-finegate"
OLD = "3C07DBB271F83C47E8C01EF950782F44"


def fresh(name):
    dst = os.path.join("ops", "radius", name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    notes = os.path.join(dst, "NOTES.md")
    if os.path.exists(notes):
        os.remove(notes)
    k = os.path.join(dst, r"op_kernel\radius.cpp")
    b = io.open(k, "rb").read()
    assert hashlib.md5(b).hexdigest().upper() == OLD, name
    s = io.open(k, encoding="utf-8", newline="").read()
    assert "\r" not in s
    return dst, k, s, b


def save(k, s, b, tag):
    assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
    io.open(k, "w", encoding="utf-8", newline="").write(s)
    nb = io.open(k, "rb").read()
    assert b"\r" not in nb
    print("%-16s md5=%s  %d B (%+d)" % (tag, hashlib.md5(nb).hexdigest().upper(), len(nb), len(nb) - len(b)))


# ============ v653-bitscan ============
dst, k, s, b = fresh("v653-bitscan")
i0 = s.index("                } else {\n                    // ===== [v648 · 本发唯一变量]")
i1 = s.index("                qct.SetValue((uint32_t)q, (uint32_t)cntq);")
assert i0 < i1
NEW = """                } else {
                    // ===== [v653 · 本发唯一变量] 分段压实 → **标量位扫描**（dig-ref M5 / v570 形态）=====
                    //   v648 是「每 32 lane 段读 1 个掩码字；非空就发 1 次 GatherMask + 1 次 PIPE_ALL」
                    //   ⇒ 稠密格上等于每 (查询,块) 付 `1+N` 次整流水排空（dig-c6 把写端 68% 记在那一次 V→S 上）。
                    //   本支把「掩码 → 命中下标」整段搬到标量侧：读进 32 位掩码字、按位展开（字内升序 = 扫描序），
                    //   全程**只发一次** `PIPE_ALL`，不再核出 `sel`、也不再逐命中 `sel.GetValue`。
                    //   ⚠️ 位序风险：本仓 v352 只证过「读掩码字判是否为零」，**逐位展开从未上过真机**。
                    //   若硬件是 MSB-first，同一 32 字内命中次序会反过来 ⇒ c3–c6 会读 WA。这正是本包要测的。
                    LocalTensor<uint32_t> mkw(TPosition::VECCALC, oMK, (uint32_t)(NB >> 5));
                    PipeBarrier<PIPE_ALL>();             // V(CompareScalar) 写完掩码 → 标量读掩码字
                    const int32_t nw = (int32_t)((al + 31) >> 5);
                    for (int32_t w = 0; w < nw && cntq < kk; ++w) {
                        uint32_t m = mkw.GetValue((uint32_t)w);
                        int32_t  bb = w * 32;
                        while (m != 0u && cntq < kk) {
                            while ((m & 1u) == 0u) { m >>= 1; ++bb; }
                            const int64_t g = nbase + (int64_t)bb;
                            if (!(a.ignSame && g == qbase + q)) {
                                RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                            m >>= 1; ++bb;
                        }
                    }
                }
"""
s = s[:i0] + NEW + s[i1:]
assert "标量位扫描" in s and "GatherMask(sel, ixseg" not in s
save(k, s, b, "v653-bitscan")

# ============ v651-wslot ============
dst, k, s, b = fresh("v651-wslot")
ENUM = "    enum { WSLOT = 4096 };                              // 每行攒批槽数（int64）\n"
assert s.count(ENUM) == 1
s = s.replace(ENUM, "")
OW0 = "    const uint32_t oW0 = (ubEnd + 63u) & ~63u;\n"
assert s.count(OW0) == 1
s = s.replace(OW0, OW0 + """    // ===== [v651 · 本发唯一变量] 攒批槽数上限：常数 4096 → 按 UB 余量反算（dig-write 候选 A）=====
    //   唯一效果：把 `nslot <= WSLOT` 这条闸放宽 ⇒ 更多 chunk 进 burst 臂
    //   （命中写 UB 的 `SetValue` 而不是 2 条带守卫的 GM 标量存，整段一次 `DataCopyPad` 落盘）。
    //   上限 8128 = `Duplicate` 单次 repeat 上限（2*WSLOT/64 ≤ 255）反推；容量不足时退回 4096，
    //   保证「放不下就关攒批」这条 fail-closed 语义逐字节不变。
    const uint32_t wcap  = (uint32_t)(((188u * 1024u) - oW0) / 16u);
    const uint32_t WSLOT = (wcap < 4096u) ? 4096u : ((wcap > 8128u) ? 8128u : (wcap & ~63u));
""")
assert s.count("const uint32_t WSLOT") == 1 and "enum { WSLOT" not in s
save(k, s, b, "v651-wslot")

# ============ v654-novpipe ============
dst, k, s, b = fresh("v654-novpipe")
VB = """                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
"""
assert s.count(VB) == 1
s = s.replace(VB, """                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                // ===== [v654 · 本发唯一变量] 删掉这里原有一次 `PipeBarrier<PIPE_V>()` =====
                //   它夹在 `CompareScalar`（写 oMK）与 `qct.GetValue`（读 oQCT，**另一块** UB）之间，
                //   两支分支各自在真正读掩码前都有屏障（!segGate 是 PIPE_V、segGate 是 PIPE_ALL）
                //   ⇒ 这一次纯属冗余，是每个 (查询,块) 一次白白的整流水排空。
                //   风险（本仓 §4 纪律 0）：`CompareScalar` 与紧随的读之间不插屏障曾炸过；
                //   这里靠的是「后面的屏障仍在，只是位置从这行挪到分支内」，故本包同时是一次纪律验证。
""")
assert s.count("PipeBarrier<PIPE_V>();\n                int64_t cntq") == 0
save(k, s, b, "v654-novpipe")
