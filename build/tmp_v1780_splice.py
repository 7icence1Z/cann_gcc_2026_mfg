import io, sys

PKG = r"D:\cann_gcc_2026_mfg\ops\radius\v1780-c4-xstrip-sort\op_kernel\radius.cpp"
BLK = r"D:\cann_gcc_2026_mfg\build\tmp_v1780_block.txt"

with io.open(PKG, "r", encoding="utf-8", newline="") as f:
    src = f.read()
with io.open(BLK, "r", encoding="utf-8", newline="") as f:
    blk = f.read()

assert "\r" not in src, "source already has CR"
assert "\r" not in blk, "block has CR"
lines = src.split("\n")
print("total lines:", len(lines))

# --- 1) replace the whole RadiusCellExact template (1-based 1560..1675) ---
assert lines[1559] == "template<int DD>", repr(lines[1559])
assert lines[1560].startswith("__aicore__ inline int RadiusCellExact("), repr(lines[1560])
assert lines[1561].rstrip().endswith("bool isLast) {"), repr(lines[1561])
assert lines[1674] == "}", repr(lines[1674])
assert lines[1673] == "    return pending;", repr(lines[1673])
print("old Exact block bytes:", len("\n".join(lines[1559:1675])))

new_blk_lines = blk.split("\n")
if new_blk_lines and new_blk_lines[-1] == "":
    new_blk_lines = new_blk_lines[:-1]
lines = lines[:1559] + new_blk_lines + lines[1675:]
out = "\n".join(lines)

# --- 2) two call sites get the group box x-range ---
old_false = "RadiusCellExact<DD>(a,u,epoch,first,nq,used,false)"
old_true  = "RadiusCellExact<DD>(a,u,epoch,first,nq,used,true)"
assert out.count(old_false) == 1, out.count(old_false)
assert out.count(old_true) == 1, out.count(old_true)
out = out.replace(old_false, "RadiusCellExact<DD>(a,u,epoch,first,nq,used,false,lo[0],hi[0])")
out = out.replace(old_true,  "RadiusCellExact<DD>(a,u,epoch,first,nq,used,true,lo[0],hi[0])")

with io.open(PKG, "w", encoding="utf-8", newline="\n") as f:
    f.write(out)

# --- 3) self checks ---
with io.open(PKG, "r", encoding="utf-8", newline="") as f:
    chk = f.read()
crlf = chk.count("\r\n")
cr = chk.count("\r")
ctrl = [c for c in chk if ord(c) < 0x20 and c not in "\n\t"]
print("crlf:", crlf, "cr:", cr, "ctrl:", len(ctrl))
print("new bytes:", len(chk.encode("utf-8")))
for name in ["XS_N", "XS_CAP", "XS_HMAX", "RadiusCellXStrip", "RadiusCellQueryOld",
             "RadiusCellTileFlush", "RadiusCellExact"]:
    print(name, "->", chk.count(name))
print("SCOPE OK")
