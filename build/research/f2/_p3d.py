import io
p = r"ops\radius\v504-f2count\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
old = "#define F2_COUNT 0"
new = "#define F2_COUNT 1          // \u26d4 devlab \u8ba1\u6570\u63a2\u9488\u5305\uff1a**\u6545\u610f\u5199\u9519\u8f93\u51fa**\uff08\u6bcf\u884c\u69fd 0/1 \u6539\u5199\u6210 cand/H/moves/ns\uff09"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("flipped")
