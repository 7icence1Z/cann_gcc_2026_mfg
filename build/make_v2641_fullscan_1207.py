import pathlib, shutil

src = pathlib.Path("devlab_tmp/v2640-p0-bf16")
dst = pathlib.Path("devlab_tmp/v2641-p0-fullscan")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / "op_kernel" / "radius.cpp"
text = kpath.read_text(encoding="utf-8")

old_block = """        const bool isSeg = (td.bx > 1u || td.by > 1u);
        args_.seg = isSeg;
        // [v2640] bf16 (td.dt==2u) 不走 c2/c8 small2d 特化，直接走标准闭窗 closedWin。
        const bool small2d = (td.d == 2u && td.k < 64u && td.by <= td.bx && td.n < 10000u && td.dt != 2u);
        const bool gate322 = isSeg && small2d && (td.isFp16 != 0u);
        args_.closedWin = isSeg && !small2d;
        args_.probe = isSeg && small2d && (td.isFp16 == 0u);
        args_.bhead = gate322;"""

new_block = """        // [v2641-p0-fullscan] H1': Global naive [0, n) ascending full scan ignoring ptr_x/ptr_y.
        // Verified against v2639 X-ray (px[0]!=0, px[bx]<n, hasEmpty=1 on c2/c8) and AGENTS 0.8 #2.
        args_.seg = false;
        args_.closedWin = false;
        args_.probe = false;
        args_.bhead = false;"""

assert old_block in text, "old_block not found"
text = text.replace(old_block, new_block, 1)

kpath.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))

total_b = 0
for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    raw = (dst / rel).read_bytes()
    assert b"\r\n" not in raw, f"CRLF in {rel}"
    total_b += len(raw)
print(f"Built {dst}, total_bytes={total_b}")
