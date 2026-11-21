import io
p = r"build\research\f2\_dbgc.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
a = """#if F2_COUNT
        // 探针四元组直写 GM"""
b = """#if F2_COUNT
        fprintf(stderr, "DBGFLUSH nq=%lld qs1=%lld\\n", (long long)nq, (long long)qs1);
        // 探针四元组直写 GM"""
assert s.count(a) == 1
s = s.replace(a, b, 1)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok")
