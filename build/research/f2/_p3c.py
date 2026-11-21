import io
p = r"ops\radius\v504-f2bucket\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
def rep(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:60])
    s = s.replace(a, b)

# 静态闸：n 上限 + 块数上限 + UB 预算注释
rep("""    // 静态闸（**任何写之前**）：UB 预算 188 KB。实算 = 固定 59968 B（768 + 16384 + 5×8192 + 832 + 1024）
    //   + 12*(n+520) + 对齐余量 ≤ 180 B ⇒ n ≤ 10510 才放行（n=5700 时 ≈ 134 KB）。
    //   超预算 ⇒ 交回老路（稠密全扫），**不是**降级到"半建表"（半建表会写错落点）。""",
"""    // 静态闸（**任何写之前**）：UB 预算 188 KB。实算 = 固定 61504 B（768 + 16384 + 5×8192 + 576 + 1536 + 1024）
    //   + 12*nx + 对齐余量 ≤ 180 B；nx = n + 7·64·6 + 8（填充最坏情况）⇒ n ≤ 8000 才放行
    //   （n=5700 时 nx=8404 ⇒ ≈ 162 KB）。超预算 ⇒ 交回老路（稠密全扫），**不是**降级到"半建表"。""")
rep("    if (n < 256) { return false; }",
    """    if (n < 256) { return false; }
    if (n > 8000) { return false; }                       // nx 的上界；超出 ⇒ 稠密全扫（见上 UB 实算）""")

# nblk 上限闸（放在 NB 定义之后）
rep("""    const int64_t NB = (int64_t)F2_LIM;""",
    """    const int64_t NB = (int64_t)F2_LIM;
    if (((n + NB - 1) / NB) > F2_NBLKMAX) { return false; }   // 建表块数超 F2_NBLKMAX ⇒ 交回""")
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("gates ok")
