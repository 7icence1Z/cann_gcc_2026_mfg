import io, pathlib
log = pathlib.Path("build/shotlog.tsv")
txt = io.open(log, encoding="utf-8", newline="").read()
lines = txt.rstrip("\n").split("\n")
last = lines[-1]
row = "\t".join([
    "2026-11-20 12:51:44",
    "v372-burstsink",
    "6affd1e285ad43bbe0d5e929",
    "Pass prec=1 21.337us",
    "Pass prec=1 15.017us",
    "Pass",
    "3-7=PPPPP 8=P@13.923us",
])
assert "v372-burstsink" not in txt, "already appended"
io.open(log, "a", encoding="utf-8", newline="").write(row + "\n")
print("prev:", last[:100])
print("appended:", row)
print("rows now:", len(lines) + 1 - 1)
