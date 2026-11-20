import io
p = "ops/radius/v150-fp16arith/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
cnt = s.count("<= r2)")
print("sites:", cnt)
assert cnt >= 2
s = s.replace("<= r2)", "<= r2x)")
# \u5728 RadiusScanQuery \u5f00\u5934\u63d2 r2x
i = s.index("RadiusScanQuery(")
j = s.index("{", s.index("ignSame", i)) + 1
ins = "\n        // [v150] numpy: float16 \u6570\u7ec4\u4e0e python \u6807\u91cf\u6bd4\u8f83\u65f6\uff0c\u6807\u91cf\u4e5f\u88ab\u843d\u5230 fp16 (NEP50) => r*r \u4e5f\u8981\u843d\u534a\u7cbe\u5ea6\n        const float r2x = FP16 ? RadiusHalfRound(r2) : r2;\n"
s = s[:j] + ins + s[j:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("bytes:", len(s))
