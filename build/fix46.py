import io
p = "AGENTS.md"
s = io.open(p, encoding="utf-8").read()
o = "为什么 46 炮都没看见它"
n = "为什么 42 炮都没看见它"
print("hits", s.count(o))
assert s.count(o) == 1
io.open(p, "w", encoding="utf-8", newline="\n").write(s.replace(o, n))
print("ok ->", io.open(p, encoding="utf-8").read().count("46 炮"))
