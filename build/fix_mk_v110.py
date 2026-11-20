import io
from pathlib import Path
p = Path("build/mk_v110.py")
t = io.open(p, encoding="utf-8").read()
old = '''anchor = "// \u4e00\u4e2a\u6838\u8d1f\u8d23\u7684\u67e5\u8be2\u533a\u95f4 [q0, q1)\uff1a\u6279\u53f7\u4ece\u4e8c\u5206\u8d77\u5934\uff0c\u4e4b\u540e\u968f i \u5355\u8c03\u524d\u8fdb\uff08O(B + \u67e5\u8be2\u6570\uff09)"
assert t.count(old) == 1
t = t.replace(old, 'anchor = "template <int DD, bool FP16>\\\\n__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {"')
old2 = 't = t.replace(anchor, VEC_BLOCK + anchor, 1)'
assert t.count(old2) == 1
t = t.replace(old2, 't = t.replace(anchor, VEC_BLOCK + anchor, 1)', 1)
old3 = '''old = """    RadiusFillRange(a.o0, a.q0 * a.k, a.q1 * a.k);
    RadiusFillRange(a.o1, a.q0 * a.k, a.q1 * a.k);"""'''
assert t.count(old3) == 1, "dispatch anchor"
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("builder patched")
