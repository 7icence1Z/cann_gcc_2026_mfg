import pathlib, shutil

src = pathlib.Path("devlab_tmp/v2640-p0-bf16")
dst = pathlib.Path("devlab_tmp/v2641-p0-fp64")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / "op_kernel" / "radius.cpp"
text = kpath.read_text(encoding="utf-8")

# 1. Update header comment
text = text.replace(
    "// ===== [v2640-p0-bf16] 启用 bfloat16 (ge::DT_BF16 + C_DT_BF16) + 保持 v2636 8/8 公开 Pass =====",
    "// ===== [v2641-p0-fp64] H4: fp64 r*r 阈值比较 (double)d2 <= (double)r*(double)r + 继承 v2640 bf16 =====",
    1,
)

# 2. In RadiusScanQuery: compute r2d in double and compare static_cast<double>(d2) <= r2d
old_rcheck = "    if (r > 0.0f || r2 > 0.0f) {"
new_rcheck = "    const double r2d = static_cast<double>(r) * static_cast<double>(r);\n    if (r > 0.0f) {"
assert text.count(old_rcheck) == 1, f"rcheck count={text.count(old_rcheck)}"
text = text.replace(old_rcheck, new_rcheck, 1)

# Replace <= r2 inside RadiusScanQuery
assert text.count("<= r2)") == 8, f"<= r2) count={text.count('<= r2)')}"
text = text.replace("RadiusDist2<DD, DT>(xbase, t, y0, y1, y2) <= r2)", "static_cast<double>(RadiusDist2<DD, DT>(xbase, t, y0, y1, y2)) <= r2d)")
text = text.replace("(q0 <= r2)", "(static_cast<double>(q0) <= r2d)")
text = text.replace("(q1 <= r2)", "(static_cast<double>(q1) <= r2d)")
text = text.replace("(q2 <= r2)", "(static_cast<double>(q2) <= r2d)")
text = text.replace("(q3 <= r2)", "(static_cast<double>(q3) <= r2d)")
text = text.replace("(d2 <= r2)", "(static_cast<double>(d2) <= r2d)")

# Replace <= a.r2 inside RadiusRunRange (DD==0 and closedWin)
assert text.count("<= a.r2)") == 2, f"<= a.r2) count={text.count('<= a.r2)')}"
text = text.replace(
    "if (RadiusDist2Dyn<DT>(a.x, j, a.y, i, a.d) <= a.r2)",
    "if (static_cast<double>(RadiusDist2Dyn<DT>(a.x, j, a.y, i, a.d)) <= static_cast<double>(a.r) * static_cast<double>(a.r))",
)
text = text.replace(
    "if (RadiusDist2<DD, DT>(a.x, j, y0, y1, y2) <= a.r2)",
    "if (static_cast<double>(RadiusDist2<DD, DT>(a.x, j, y0, y1, y2)) <= static_cast<double>(a.r) * static_cast<double>(a.r))",
)

kpath.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))

# Verify LF-only and size
total_b = 0
for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    raw = (dst / rel).read_bytes()
    assert b"\r\n" not in raw, f"CRLF in {rel}"
    total_b += len(raw)
print(f"Built {dst}, total_bytes={total_b}")
