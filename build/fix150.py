import io
p = "ops/radius/v150-fp16arith/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
i = s.index("__aicore__ inline float RadiusHalf2Float(uint16_t h) {")
j = s.index("\n}\n", i) + 3
blk_start = s.index("// [v150] float -> fp16")
blk_end = s.index("__aicore__ inline float RadiusHalf2Float", blk_start)
blk = s[blk_start:blk_end]
s = s[:blk_start] + s[blk_end:]
i2 = s.index("__aicore__ inline float RadiusHalf2Float(uint16_t h) {")
j2 = s.index("\n}\n", i2) + 3
s = s[:j2] + "\n" + blk + s[j2:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("moved helper after Half2Float, bytes:", len(s))
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n, ln in enumerate(L):
    if "BXMODE" in ln or "RADIUS_SEG" in ln:
        print(n+1, ln.rstrip()[:130])
