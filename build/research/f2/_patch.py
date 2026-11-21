import io, re
p = r"ops\radius\v504-f2bucket\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
subs = [
 ("const uint32_t oXS0 = cur; cur = ((cur + (uint32_t)((n + 64) * 4) + 63u) & ~63u);  // 桶序 x0",
  "const uint32_t oXS0 = cur; cur = ((cur + (uint32_t)(nx * 4) + 63u) & ~63u);          // 桶序 x0"),
 ("const uint32_t oXS1 = cur; cur = ((cur + (uint32_t)((n + 64) * 4) + 63u) & ~63u);  // 桶序 x1",
  "const uint32_t oXS1 = cur; cur = ((cur + (uint32_t)(nx * 4) + 63u) & ~63u);          // 桶序 x1"),
 ("const uint32_t oJID = cur; cur = ((cur + (uint32_t)((n + 64) * 4) + 63u) & ~63u);  // 桶序 j（float 位型）",
  "const uint32_t oJID = cur; cur = ((cur + (uint32_t)(nx * 4) + 63u) & ~63u);          // 桶序 j（float 位型）"),
 ("LocalTensor<float>    xs0 (TPosition::VECCALC, oXS0, (uint32_t)(n + 64));",
  "LocalTensor<float>    xs0 (TPosition::VECCALC, oXS0, (uint32_t)nx);"),
 ("LocalTensor<float>    xs1 (TPosition::VECCALC, oXS1, (uint32_t)(n + 64));",
  "LocalTensor<float>    xs1 (TPosition::VECCALC, oXS1, (uint32_t)nx);"),
 ("LocalTensor<float>    jid (TPosition::VECCALC, oJID, (uint32_t)(n + 64));",
  "LocalTensor<float>    jid (TPosition::VECCALC, oJID, (uint32_t)nx);"),
 ("LocalTensor<int32_t>  xs0i(TPosition::VECCALC, oXS0, (uint32_t)(n + 64));   // GatherMask 只收 int32 张量",
  "LocalTensor<int32_t>  xs0i(TPosition::VECCALC, oXS0, (uint32_t)nx);   // GatherMask 只收 int32 张量"),
 ("LocalTensor<int32_t>  xs1i(TPosition::VECCALC, oXS1, (uint32_t)(n + 64));",
  "LocalTensor<int32_t>  xs1i(TPosition::VECCALC, oXS1, (uint32_t)nx);"),
 ("LocalTensor<int32_t>  jidi(TPosition::VECCALC, oJID, (uint32_t)(n + 64));",
  "LocalTensor<int32_t>  jidi(TPosition::VECCALC, oJID, (uint32_t)nx);"),
 ("        if (acc > n + 64) { return false; }               // 防御：8 元对齐最多膨胀 ns*7 <= 448",
  "        if (acc > nx) { return false; }                   // 防御：8 元对齐最多膨胀 7*ns <= 7*F2_NCMAX"),
]
for a, b in subs:
    assert s.count(a) == 1, (s.count(a), a[:60])
    s = s.replace(a, b)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok, nx occurrences:", s.count("nx"))
