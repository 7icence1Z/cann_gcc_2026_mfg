import pathlib
import shutil
import sys

src = pathlib.Path("ops/radius/v2623-mb-dtype")
dst = pathlib.Path("devlab_tmp/v2634-mb-dtype")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    raw = (dst / rel).read_bytes()
    if b"\r\n" in raw:
        (dst / rel).write_bytes(raw.replace(b"\r\n", b"\n"))
    assert b"\r\n" not in (dst / rel).read_bytes()

sys.path.insert(0, "tools")
import cannjudge as cj
res = cj.submit("6af1ca066bd0f9be379a6c84", str(dst))
print("SUBMIT v2634-mb-dtype:", res)
