import pathlib
import shutil
import sys

src = pathlib.Path("ops/radius/v2622-p0-dynd")
dst = pathlib.Path("devlab_tmp/v2631-true-closedwin")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / "op_kernel" / "radius.cpp"
text = kpath.read_text(encoding="utf-8")

# 1. Add closedWin parameter to RadiusScanQuery
old_sig = """                                       int64_t xbe = 0, int64_t n = 0,
                                       bool bhead = false) {"""
new_sig = """                                       int64_t xbe = 0, int64_t n = 0,
                                       bool bhead = false,
                                       bool closedWin = false) {"""
assert old_sig in text, "old_sig not found"
text = text.replace(old_sig, new_sig, 1)

# 2. Fix npass when closedWin is true: strictly 1 pass [xb, xe), NO wraparound [0, xb)!
old_npass = """        const int64_t npass = bhead ? 3 : 2;"""
new_npass = """        const int64_t npass = closedWin ? 1 : (bhead ? 3 : 2);"""
assert old_npass in text, "old_npass not found"
text = text.replace(old_npass, new_npass, 1)

# 3. Pass a.closedWin at call site
old_call = """        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);"""
new_call = """        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead, a.closedWin);"""
assert old_call in text, "old_call not found"
text = text.replace(old_call, new_call, 1)

kpath.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))

for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    raw = (dst / rel).read_bytes()
    assert b"\r\n" not in raw, f"CRLF in {rel}"

sys.path.insert(0, "tools")
import cannjudge as cj
res = cj.submit("6af1ca066bd0f9be379a6c84", str(dst))
print("SUBMIT v2631-true-closedwin:", res)
