import pathlib
import shutil
import sys

src = pathlib.Path("devlab_tmp/v2634-mb-dtype")
dst = pathlib.Path("devlab_tmp/v2635-bhead-all")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / "op_kernel" / "radius.cpp"
text = kpath.read_text(encoding="utf-8")

# Remove dtype split: ALL multi-batch (isSeg) uses bhead (B ++ A ++ C)!
old_gate = """        const bool isSeg = (td.bx > 1u || td.by > 1u);
        // [v2623] H1: 全部多批统一按 dtype 分流（fp32 -> v313, fp16 -> bhead），无 small2d/closedWin 截断
        const bool gate322 = isSeg && (td.isFp16 != 0u);
        args_.closedWin = false;
        args_.probe = isSeg && (td.isFp16 == 0u);"""
new_gate = """        const bool isSeg = (td.bx > 1u || td.by > 1u);
        // [v2635] 去掉 dtype 分裂：全部多批统一走 bhead (B ++ A ++ C)
        const bool gate322 = isSeg;
        args_.closedWin = false;
        args_.probe = false;"""
assert old_gate in text, "old_gate not found"
text = text.replace(old_gate, new_gate, 1)
kpath.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))

for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    assert b"\r\n" not in (dst / rel).read_bytes()

sys.path.insert(0, "tools")
import cannjudge as cj
res = cj.submit("6af1ca066bd0f9be379a6c84", str(dst))
print("SUBMIT v2635-bhead-all:", res)
