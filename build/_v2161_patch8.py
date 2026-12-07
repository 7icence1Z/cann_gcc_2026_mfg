import io
p = "ops/radius/v2161-c4-vecfold/NOTES.md"
s = io.open(p, encoding="utf-8").read()
a = s
s = s.replace("`MTE3_V` W AR 护栅", "`MTE3_V` WAR 护栅")
s = s.replace("（\u2460 \u2460\u2461 单独值", "（纯 \u2460\u2461 单独值")
s = s.replace("模型上最干净的一块", "两套成本模型都指向正收益")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("changed", a != s)
