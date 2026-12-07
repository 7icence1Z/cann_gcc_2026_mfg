# -*- coding: utf-8 -*-
"""v648-finegate：段粒度 64 lane → 32 lane（正好一个掩码字）。

唯一变量：`v647-seggate` 的分段粒度。段的掩码字个数 2 → 1、`GatherMask` 的 maskCount 64 → 32、
`ixseg` 偏移 / `nh` 钳位同步改。**读掩码字的次数不变**（64 段 × 1 字 = 32 段 × 2 字 … 总字数 = al/32），
但「能跳过的单位」从 64 lane 变成 32 lane ⇒ 命中稀疏时被压实的 lane 数再降一档。
门谓词 `(qs1-qs0)*k > 4096` 与 v647 逐字相同（保持一个变量）。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v647-seggate"
DST = r"ops\radius\v648-finegate"
OLD_MD5 = "96B585F59FB90F2F641065A61DB0A683"
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))
K = os.path.join(DST, r"op_kernel\radius.cpp")

kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == OLD_MD5, hashlib.md5(kb).hexdigest()
s = io.open(K, encoding="utf-8", newline="").read()
assert "\r" not in s

REPL = [
    ("                    const int32_t nseg = (int32_t)(al >> 6);\n",
     "                    const int32_t nseg = (int32_t)(al >> 5);\n"),
    ("                        // 每 64 段 = 2 个 uint32 掩码字；两字全零 ⇒ 该段一个命中都没有\n"
     "                        if ((mkw.GetValue((uint32_t)(s * 2)) | mkw.GetValue((uint32_t)(s * 2 + 1))) == 0u) { continue; }\n",
     "                        // [v648] 每 32 段 = 1 个 uint32 掩码字；该字全零 ⇒ 这 32 lane 一个命中都没有\n"
     "                        if (mkw.GetValue((uint32_t)s) == 0u) { continue; }\n"),
    ("                        LocalTensor<uint32_t> ixseg(TPosition::VECCALC, (uint32_t)(oIXB + (uint32_t)(s * 64) * 4u), 64u);\n"
     "                        LocalTensor<uint32_t> mkseg(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)(s * 8)), 2u);\n",
     "                        LocalTensor<uint32_t> ixseg(TPosition::VECCALC, (uint32_t)(oIXB + (uint32_t)(s * 32) * 4u), 32u);\n"
     "                        LocalTensor<uint32_t> mkseg(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)(s * 4)), 1u);\n"),
    ("                        GatherMask(sel, ixseg.ReinterpretCast<int32_t>(), mkseg, true, 64,\n",
     "                        GatherMask(sel, ixseg.ReinterpretCast<int32_t>(), mkseg, true, 32,\n"),
    ("                        if (nh > 64) { nh = 64; }            // 防御：出参异常时不许越读 UB\n",
     "                        if (nh > 32) { nh = 32; }            // 防御：出参异常时不许越读 UB\n"),
    ("                    // ===== [v647 · 本发唯一变量] 分段压实：只压「有命中的 64 段」=====\n",
     "                    // ===== [v648 · 本发唯一变量] 分段压实：段粒度 32 lane（v647 是 64）=====\n"),
    ("                    //   本支只改「怎么取出来」：64 段掩码字全零的段直接跳过，不为它付压实 lane 钱。\n",
     "                    //   本支只改「怎么取出来」：掩码字全零的 32 lane 段直接跳过，不为它付压实 lane 钱。\n"),
]
for a, b in REPL:
    assert s.count(a) == 1, (s.count(a), a[:60])
    s = s.replace(a, b)

assert s.count("v648 · 本发唯一变量") == 1
assert s.count("{ s * 2 + 1 }") == 0 and s.count("s * 2 + 1") == 0
assert s.count("GatherMask(sel, ixseg.ReinterpretCast<int32_t>(), mkseg, true, 32,") == 1
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(K, "w", encoding="utf-8", newline="").write(s)
nb = io.open(K, "rb").read()
assert b"\r" not in nb
print("new md5 =", hashlib.md5(nb).hexdigest().upper(), len(nb), "B (%+d B)" % (len(nb) - len(kb)))
