import pathlib
import shutil
import sys

src = pathlib.Path("devlab_tmp/v2636-infer-only")
dst = pathlib.Path("devlab_tmp/v2637-ign-local")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / "op_kernel" / "radius.cpp"
text = kpath.read_text(encoding="utf-8")

# Change ignore_same_index condition in RadiusScanQuery and RadiusScanQueryDyn
# from (j == i) to ((j - xb) == (i - yb))!
# Note: in single-batch (xb=0, yb=0), (j - xb) == (i - yb) reduces identically to (j == i).
assert text.count("ignSame && t == i") == 3, f"expected 3, got {text.count('ignSame && t == i')}"
text = text.replace("ignSame && t == i", "ignSame && ((t - xb) == (i - yb))")
text = text.replace("ignSame && (j + 0) == i", "ignSame && (((j + 0) - xb) == (i - yb))")
text = text.replace("ignSame && (j + 1) == i", "ignSame && (((j + 1) - xb) == (i - yb))")
text = text.replace("ignSame && (j + 2) == i", "ignSame && (((j + 2) - xb) == (i - yb))")
text = text.replace("ignSame && (j + 3) == i", "ignSame && (((j + 3) - xb) == (i - yb))")
text = text.replace("ignSame && j == i", "ignSame && ((j - xb) == (i - yb))")

kpath.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))

for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    assert b"\r\n" not in (dst / rel).read_bytes()

sys.path.insert(0, "tools")
import cannjudge as cj
res = cj.submit("6af1ca066bd0f9be379a6c84", str(dst))
print("SUBMIT v2637-ign-local:", res)
