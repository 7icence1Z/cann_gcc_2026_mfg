import io
p = r'D:\cann_gcc_2026_mfg\ops\radius\v572-scratch-floor\op_kernel\radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()
rep = [
 ("        xp0_ = xp_;\n        yp0_ = yp_;\n", ""),
 ("        outGm_.SetGlobalBuffer(op_, (uint64_t)2 * (uint64_t)mK_);\n",
  "        outGm_.SetGlobalBuffer(op_, (uint64_t)2 * (uint64_t)mK_);\n"
  "        pxGm_.SetGlobalBuffer(pxp_, (uint64_t)t.bx + 1u);\n"
  "        pyGm_.SetGlobalBuffer(pyp_, (uint64_t)t.by + 1u);\n"),
 ("                        if (pyp_[i] <= (int64_t)q) {", "                        if (pyGm_.GetValue(i) <= (int64_t)q) {"),
 ("                    xb = (uint32_t)pxp_[b];\n                    xbe = (b + 1u < t.bx) ? (uint32_t)pxp_[b + 1u] : n;",
  "                    xb = (uint32_t)pxGm_.GetValue(b);\n                    xbe = (b + 1u < t.bx) ? (uint32_t)pxGm_.GetValue(b + 1u) : n;"),
 ("        pipe_.InitBuffer(cntBuf_, radius_plan::Align32(radius_plan::kQBlk * 4u));\n", ""),
 ("    TBuf<TPosition::VECCALC> cntBuf_;\n", ""),
 ("    __gm__ DT_X *xp0_;\n    __gm__ DT_X *yp0_;\n", ""),
 ("    GlobalTensor<int64_t> outGm_;\n", "    GlobalTensor<int64_t> outGm_;\n    GlobalTensor<int64_t> pxGm_;\n    GlobalTensor<int64_t> pyGm_;\n"),
]
for a, b in rep:
    assert s.count(a) == 1, (a[:60], s.count(a))
    s = s.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='').write(s)
print("ok", len(s))
