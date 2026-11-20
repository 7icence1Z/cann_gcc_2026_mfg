import io
p = "build/shotlog.tsv"
s = io.open(p, encoding="utf-8").read().rstrip("\n")
s += "\n2026-11-17T11:40:36+0800\tv164-ecalib\t6afbcc616bd0f9be37b438cc\tPass 68.608us\t0.0\tp=0 => V=1001 >= E => E2<=1001 (contradicts v163's E>1024 => E varies per draw)\n"
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print(io.open(p, encoding="utf-8").read())
