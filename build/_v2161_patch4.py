import io
p = "ops/radius/v2161-c4-vecfold/NOTES.md"
s = io.open(p, encoding="utf-8").read()
s = s.replace("`858e0c1486008138c828b9e4026771f0`，328 122 B", "`d3a2c015ad7194e75f9d2019c5840fef`，328 124 B")
s = s.replace("| 4 文件合计 | **355 915 B**", "| 4 文件合计 | **355 917 B**")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok", "d3a2c015" in s, "355 917" in s)
