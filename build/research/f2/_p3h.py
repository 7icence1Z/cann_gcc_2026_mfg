import io
old = """    for (int64_t c = 0; c < ns; ++c) {                    // 对账：散列落位数 == 直方图计数
        if (pos.GetValue((uint32_t)(2 * F2_NCMAX + c)) != pos.GetValue((uint32_t)(F2_NCMAX + c))) {
            return false;
        }
    }
"""
new = """    // 对账：pass B 已经在**每个 (桶,块)** 上做过 `q0 == q1 == q2 == cnt2[c*nblk+b]`（见上），
    //   这里不再累加第二套总数——旧版那套 `pos[2*F2_NCMAX+c]` 对账在本版已经没人写，
    //   留着会让每一条形状都在这里 fail-closed（本地踩过：整臂变 no-op 而 `_suite_vec` 仍 0/29 PASS）。
"""
for p in (r"ops\radius\v504-f2bucket\op_kernel\radius.cpp", r"ops\radius\v504-f2count\op_kernel\radius.cpp"):
    s = io.open(p, encoding="utf-8", newline="").read()
    assert s.count(old) == 1, (p, s.count(old))
    s = s.replace(old, new, 1)
    io.open(p, "w", encoding="utf-8", newline="").write(s)
    print("patched", p)
