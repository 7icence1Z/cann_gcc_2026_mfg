import pathlib, shutil

src = pathlib.Path("devlab_tmp/v2640-p0-bf16")
dst = pathlib.Path("devlab_tmp/v2642-p0-fp64r2")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

# 1. Patch op_host/radius.cpp: exact fp64 r*r -> floor_f32 (zero double in AICore!)
hpath = dst / "op_host" / "radius.cpp"
htext = hpath.read_text(encoding="utf-8")

old_inc = '#include "register/op_def_registry.h"'
new_inc = '#include <cmath>\n#include "register/op_def_registry.h"'
assert old_inc in htext
htext = htext.replace(old_inc, new_inc, 1)

old_r2 = '        tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;'
new_r2 = """        // [v2642] H4: Exact fp64 threshold (double)d2 <= (double)r * (double)r via floor_f32 on host.
        // For any float32 d2, (double)d2 <= r2d  <==>  d2 <= floor_f32(r2d). Zero double in AICore!
        float r2f = 0.0f;
        if (r > 0.0f) {
            const double r2d = static_cast<double>(r) * static_cast<double>(r);
            r2f = static_cast<float>(r2d);
            if (static_cast<double>(r2f) > r2d) {
                r2f = std::nextafter(r2f, 0.0f);
            }
        }
        tiling->r2 = r2f;"""
assert old_r2 in htext
htext = htext.replace(old_r2, new_r2, 1)
hpath.write_bytes(htext.replace("\r\n", "\n").encode("utf-8"))

# 2. Patch op_kernel/radius.cpp: clamp xb/xbe in probe/bhead branch
kpath = dst / "op_kernel" / "radius.cpp"
ktext = kpath.read_text(encoding="utf-8")

old_win = """            } else if (a.bx > 0) {
                const int64_t bi = (b < a.bx) ? b : (a.bx - 1);
                xb = a.px[bi];
                xbe = a.px[bi + 1];
                xe = a.n;
            }"""
new_win = """            } else if (a.bx > 0) {
                const int64_t bi = (b < a.bx) ? b : (a.bx - 1);
                xb = a.px[bi];
                xbe = a.px[bi + 1];
                if (xb < 0) { xb = 0; }
                if (xb > a.n) { xb = a.n; }
                if (xbe < 0) { xbe = 0; }
                if (xbe > a.n) { xbe = a.n; }
                xe = a.n;
            }"""
assert old_win in ktext
ktext = ktext.replace(old_win, new_win, 1)
kpath.write_bytes(ktext.replace("\r\n", "\n").encode("utf-8"))

total_b = 0
for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    raw = (dst / rel).read_bytes()
    assert b"\r\n" not in raw, f"CRLF in {rel}"
    total_b += len(raw)
print(f"Built {dst}, total_bytes={total_b}")
