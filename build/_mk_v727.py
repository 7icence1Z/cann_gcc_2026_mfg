# -*- coding: utf-8 -*-
"""建 v727-cellmask64 = v726 之上把 `RadiusCellRows` 的掩码合并从 32 位字改到 64 位字。

为什么这是目前最大的一块可删成本：
  臂里每格每 slab 干的事是「对 n 个点做盒筛」。实现上是每维两次 `CompareScalar` 出掩码，
  然后**标量**逐 32 位字把 `~(lo) & hi` 合起来：
      `bits &= ~u.cut(2d).GetValue(w); bits &= u.cut(2d+1).GetValue(w);`
  每次 `GetValue` 是 V→S 读（≈30 cycle）。用反解出来的形状复算（c5: m≈5.1e3, n=61440, 128 格, 40 核）：
      每核 ≈ 3.2 格 × 30 slab × 64 字 × 3 维 = 1.84e4 次读 × 30 cycle ≈ 5.5e5 cycle ≈ 410 µs
  而 c5 整臂实测 546 µs ⇒ **这一段约占一半**（c3 约 45%，c4 因 slab 数少只占 5%）。

本包只做一件事：用 `LocalTensor<int64_t>::GetValue`（§0.7.7 真机已验证，v658 8/8 Pass）一次读 64 位，
把读取次数**减半**。掩码位序是 LSB-first（§0.7.4 已证）⇒ 64 位字低半 = lane 64w..64w+31（`cut(2w)`）、
高半 = lane 64w+32..64w+63（`cut(2w+1)`），小端下 uint64 视图语义与逐 32 位合并逐位相同。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v726-qcells-costgate"
DST = r"ops\radius\v727-cellmask64"
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

old = ("        auto words = u.mask.ReinterpretCast<uint32_t>();\n"
       "        for (int w=0; w<(len+31)/32; ++w) {\n"
       "            uint32_t bits = ~0u;\n"
       "            for (int d=0; d<DD; ++d) {\n"
       "                if (bin[d]) { bits &= ~u.cut(2*d).ReinterpretCast<uint32_t>().GetValue(w); }\n"
       "                if (bin[d]+1<width[d]) { bits &= u.cut(2*d+1).ReinterpretCast<uint32_t>().GetValue(w); }\n"
       "            }\n"
       "            words.SetValue(w,bits);\n"
       "        }")
new = ("        auto words = u.mask.ReinterpretCast<uint32_t>();\n"
       "        //   [v727 · 本包唯一变量] 掩码合并改走 **64 位字**：`LocalTensor<int64_t>::GetValue`\n"
       "        //   真机已验证（§0.7.7，v658-mk64 8/8 Pass）⇒ 一次读 64 lane，替掉两次 32 lane 读，\n"
       "        //   这段标量 V→S 读取次数**减半**。掩码 LSB-first（§0.7.4 已证）⇒ 64 位字低半 =\n"
       "        //   lane 64w..64w+31（`cut(2w)`）、高半 = lane 64w+32..64w+63（`cut(2w+1)`），小端下逐位等价。\n"
       "        auto words64 = u.mask.ReinterpretCast<int64_t>();\n"
       "        for (int w=0; w<(len+63)/64; ++w) {\n"
       "            uint64_t bits = ~0ull;\n"
       "            for (int d=0; d<DD; ++d) {\n"
       "                if (bin[d]) { bits &= ~(uint64_t)u.cut(2*d).ReinterpretCast<int64_t>().GetValue(w); }\n"
       "                if (bin[d]+1<width[d]) { bits &= (uint64_t)u.cut(2*d+1).ReinterpretCast<int64_t>().GetValue(w); }\n"
       "            }\n"
       "            words64.SetValue(w,(int64_t)bits);\n"
       "        }")
assert txt.count(old) == 1, "锚点命中 %d 次" % txt.count(old)
txt = txt.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v726 = 159397, Δ=%+d)" % (len(raw) - 159397))
for tok, want in [("words64", 3), ("(len+63)/64", 1), ("(len+31)/32", 0),
                  ("ReinterpretCast<int64_t>().GetValue(w)", 2)]:
    print("  %-40s %d (期望 %d)" % (tok, txt.count(tok), want))
