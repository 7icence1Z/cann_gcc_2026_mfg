import io
p = "build/mk_v195.py"
s = io.open(p, encoding="utf-8").read()
o = '    assert k.count("o1[slot + c] = -1;") == 1'
n = '    assert k.count("o1[slot + c] = -1;") == 2   # 原函数 + 新函数各一处'
assert s.count(o) == 1
io.open(p, "w", encoding="utf-8", newline="\n").write(s.replace(o, n))
print("已修断言")
