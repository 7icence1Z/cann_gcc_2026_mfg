import io
p = "ops/radius/v154-twobitprobe/NOTES.md"
t = io.open(p, encoding="utf-8").read()
t = t.replace("## 判读表", "## 预期（四种读数各自的含义）\n\n## 读法（拿到读数后怎么往下走）")
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
