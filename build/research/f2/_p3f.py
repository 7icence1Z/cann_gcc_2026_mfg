import io
p = r"build\research\f2\_dbgc.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
a = """#if F2_COUNT
        // 探针四元组直写 GM"""
b = """#if F2_COUNT
        fprintf(stderr, "DBGFLUSH nq=%lld qs1=%lld end=%lld\\n", (long long)nq, (long long)qs1, (long long)1);
        // 探针四元组直写 GM"""
assert s.count(a) == 1
s = s.replace(a, b, 1)
a2 = """            if (!(a.ignSame && jv == i)) {             // 与基线同口径：取出时逐槽跳过"""
b2 = """            if (q == 0) { fprintf(stderr, "DBGQLOOP i=%lld\\n", (long long)i); }
            if (!(a.ignSame && jv == i)) {             // 与基线同口径：取出时逐槽跳过"""
assert s.count(a2) == 0
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
