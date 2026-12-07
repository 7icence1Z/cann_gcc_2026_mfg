# -*- coding: utf-8 -*-
import io
p = r"ops/radius/v2016-c6-fasttail/op_kernel/radius.cpp"
s = io.open(p, "r", encoding="utf-8", newline="").read()
subs = [
 ("    LocalTensor<uint32_t> mks(TPosition::VECCALC, uIXC, (uint32_t)(GRP * 16));",
  "    LocalTensor<int32_t> mks(TPosition::VECCALC, uIXC, (uint32_t)(GRP * 16));   // int32 视图（Adds 精确拷贝）"),
 ("            Adds(mks[(uint32_t)(qb * 16)], mkbu, (int32_t)0, 128u);   // [v2016] 8 × 64 B 掩码存档",
  "            Adds(mks[(uint32_t)(qb * 16)], mk.ReinterpretCast<int32_t>(), (int32_t)0, 128u);   // [v2016] 8 × 64 B 掩码存档"),
 ("            Adds(mks[(uint32_t)(qb * 16)], mkbu, (int32_t)0, 64u);    // [v2016] 4 × 64 B 掩码存档",
  "            Adds(mks[(uint32_t)(qb * 16)], mk.ReinterpretCast<int32_t>(), (int32_t)0, 64u);    // [v2016] 4 × 64 B 掩码存档"),
 ("                Adds(mkw, mks[(uint32_t)(qq * 16)], (int32_t)0, 16u);",
  "                Adds(mk.ReinterpretCast<int32_t>(), mks[(uint32_t)(qq * 16)], (int32_t)0, 16u);"),
]
for a, b in subs:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, b)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok CR=", s.count("\r"))
