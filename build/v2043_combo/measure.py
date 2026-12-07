import pathlib, re

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
V2041 = ROOT / "ops/radius/v2041-csr-v3"
V2036 = ROOT / "ops/radius/v2036-c6-ubxband"

k = (V2041 / "op_kernel/radius.cpp").read_text(encoding="utf-8")
lines = k.split("\n")
print("lines:", len(lines), "chars:", len(k), "bytes:", len(k.encode()))

def is_comment(l):
    s = l.strip()
    return s.startswith("//")

com = [i for i, l in enumerate(lines) if is_comment(l)]
tot = sum(len(l.encode()) + 1 for i, l in enumerate(lines) if is_comment(l))
print("whole-line comment lines:", len(com), "bytes(inc newline):", tot)

# runs
runs = []
cur = []
prev = None
for i in com:
    if prev is not None and i == prev + 1:
        cur.append(i)
    else:
        if cur: runs.append(cur)
        cur = [i]
    prev = i
if cur: runs.append(cur)
print("runs:", len(runs), "len>=3:", sum(1 for r in runs if len(r) >= 3))
print("bytes in runs>=3:", sum(sum(len(lines[i].encode()) + 1 for i in r) for r in runs if len(r) >= 3))
print("bytes if keep first line of each run>=3:",
      sum(sum(len(lines[i].encode()) + 1 for i in r[1:]) for r in runs if len(r) >= 3))

# block comments /* */ whole line?
blk = 0
for i, l in enumerate(lines):
    s = l.strip()
    if s.startswith("/*") or s.startswith("* ") or s == "*/":
        blk += len(l.encode()) + 1
print("block-comment-ish bytes:", blk)

# c6 block bytes
k36_lines = (V2036 / "op_kernel/radius.cpp").read_text(encoding="utf-8").splitlines()
c6 = "\n".join(k36_lines[3144:3687]) + "\n"
print("c6 block chars:", len(c6), "bytes:", len(c6.encode()))
c6lines = c6.split("\n")
c6c = sum(len(l.encode()) + 1 for l in c6lines if is_comment(l))
print("c6 block comment bytes:", c6c, "of", len(c6.encode()))
print("c6 block non-comment bytes:", len(c6.encode()) - c6c)
# how many code lines in c6 block
print("c6 code lines:", sum(1 for l in c6lines if l.strip() and not is_comment(l)))
