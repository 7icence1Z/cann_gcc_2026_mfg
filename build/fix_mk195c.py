import io
p = "build/mk_v195.py"
s = io.open(p, encoding="utf-8").read()
o = "RadiusScanQueryNear<DD, FP16>(i, 0, a.n, 0, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
n = "RadiusScanQueryNear<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
assert s.count(o) == 1, s.count(o)
s = s.replace(o, n)
# 门控保留：用例 1 已证 by==1 ⇒ 老路逐位不变（这是唯一被真机 Pass 过的东西，不许碰）
o2 = "// [v195] by > 1 \u65f6\u6539\u8d70\u300c\u6309\u8ddd\u79bb\u53d6 K \u8fd1\u300d\uff1bby == 1\uff08\u7528\u4f8b 1\uff09\u4ecd\u8d70\u539f\u626b\u63cf\u5e8f\u8def\u5f84\uff0c\u9010\u4f4d\u4e0d\u53d8"
n2 = "// [v195] \u53ea\u6362\u300c\u9009\u54ea K \u4e2a\u300d\uff1a\u7a97\u4e0e\u5254\u9664\u5168\u90e8\u6cbf\u7528\u4e0a\u9762 seg \u5206\u652f\u7b97\u597d\u7684 xb/xe/yb\uff08\u4e0e v115 \u9010\u4f4d\u540c\uff09\uff1bby == 1\uff08\u7528\u4f8b 1\uff09\u8d70\u8001\u8def"
if s.count(o2) == 1:
    s = s.replace(o2, n2)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mk_v195.py \u5df2\u6539\u4e3a\u5355\u53d8\u91cf\uff08\u53ea\u52a8\u9009 K\uff09")
