import io
p = "build/v2161_verify.py"
s = io.open(p, encoding="utf-8").read()
s = s.replace("            if na == nb:\n                continue                      # 同一个张量（xt0/row 自己）",
              "            if na == nb or {na, nb} == {'tmpI', 'u.tmp'}:\n                continue                      # 同一个张量（tmpI 就是 u.tmp 的 int32 视图）")
s = s.replace("    segs.sort()\n    for i in range(len(segs) - 1):",
              "    segs = sorted(set(segs))\n    for i in range(len(segs) - 1):")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
