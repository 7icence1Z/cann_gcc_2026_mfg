import io
p = r"ops\radius\v504-f2bucket\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
subs = [
 ("const uint32_t oPOS = cur; cur = ((cur + (uint32_t)((2 * F2_NCMAX + 2) * 4) + 63u) & ~63u);  // start[]/cnt[]",
  "const uint32_t oPOS = cur; cur = ((cur + (uint32_t)((3 * F2_NCMAX + 2) * 4) + 63u) & ~63u);  // start[]/cnt[]/散列对数"),
 ("LocalTensor<int32_t>  pos (TPosition::VECCALC, oPOS, (uint32_t)(2 * F2_NCMAX + 2));",
  "LocalTensor<int32_t>  pos (TPosition::VECCALC, oPOS, (uint32_t)(3 * F2_NCMAX + 2));"),
 ("""    for (int64_t c = 0; c < ns; ++c) { pos.SetValue((uint32_t)(F2_NCMAX + c), 0); }""",
  """    for (int64_t c = 0; c < ns; ++c) {                    // 直方图 + 散列对账两套计数一起清零
        pos.SetValue((uint32_t)(F2_NCMAX + c), 0);
        pos.SetValue((uint32_t)(2 * F2_NCMAX + c), 0);
    }"""),
 ("tr.SetValue((uint32_t)(4 * q + 0), (int32_t)(-(l0 + l1 + l2) - 1));",
  "tr.SetValue((uint32_t)(4 * q + 0), (int32_t)(-(l0 + l1 + l2) - 2));"),
 ("+ 12*(n+520) + 对齐余量 ≤ 180 B ⇒ n ≤ 10531 才放行（n=5700 时 ≈ 134 KB）。",
  "+ 12*(n+520) + 对齐余量 ≤ 180 B ⇒ n ≤ 10510 才放行（n=5700 时 ≈ 134 KB）。"),
 ("// 静态闸（**任何写之前**）：UB 预算 188 KB。实算 = 固定 59712 B（768 + 16384 + 5×8192 + 576 + 1024）",
  "// 静态闸（**任何写之前**）：UB 预算 188 KB。实算 = 固定 59968 B（768 + 16384 + 5×8192 + 832 + 1024）"),
 ("            //   row0[K*i+0] = -(cand+1)   row1[K*i+0] = moves",
  "            //   row0[K*i+0] = -(cand+2)   row1[K*i+0] = moves"),
]
for a, b in subs:
    assert s.count(a) == 1, (s.count(a), a[:70])
    s = s.replace(a, b)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
