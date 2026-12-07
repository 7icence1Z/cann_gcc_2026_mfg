import pathlib
import shutil
import sys

src = pathlib.Path("ops/radius/v2625-batch-contract")
dst = pathlib.Path("devlab_tmp/v2633-gt-datacopy")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

kpath = dst / "op_kernel" / "radius.cpp"
text = kpath.read_text(encoding="utf-8")

# Add LocalTensor<int64_t> ubPx/ubPy + bool useUbPx/useUbPy to RadiusCoreArgs and helpers
old_args_end = """    __gm__ int64_t *o0;   // out 第 0 行（int64，定长 E）
    __gm__ int64_t *o1;   // out 第 1 行（= o0 + E）
};"""
new_args_end = """    __gm__ int64_t *o0;   // out 第 0 行（int64，定长 E）
    __gm__ int64_t *o1;   // out 第 1 行（= o0 + E）
    LocalTensor<int64_t> ubPx;
    LocalTensor<int64_t> ubPy;
    bool useUbPx = false;
    bool useUbPy = false;
};

__aicore__ inline int64_t PxGet(const RadiusCoreArgs &a, int64_t idx) {
    return a.useUbPx ? a.ubPx.GetValue(static_cast<uint32_t>(idx)) : a.px[idx];
}
__aicore__ inline int64_t PyGet(const RadiusCoreArgs &a, int64_t idx) {
    return a.useUbPy ? a.ubPy.GetValue(static_cast<uint32_t>(idx)) : a.py[idx];
}"""
assert old_args_end in text, "old_args_end not found"
text = text.replace(old_args_end, new_args_end, 1)

# Replace a.py[...] and a.px[...] inside RadiusRunRange with PyGet/PxGet
text = text.replace("a.py[mid]", "PyGet(a, mid)")
text = text.replace("a.py[b + 1]", "PyGet(a, b + 1)")
text = text.replace("a.py[b]", "PyGet(a, b)")
text = text.replace("a.px[b + 1]", "PxGet(a, b + 1)")
text = text.replace("a.px[b]", "PxGet(a, b)")

# In Process(), DMA ptr_x and ptr_y into UB via GlobalTensor + DataCopy when len <= 1024
old_proc = """    if (bn <= 0 || bid < 0 || bid >= bn) {
        return;
    }"""
new_proc = """    if (bn <= 0 || bid < 0 || bid >= bn) {
        return;
    }
    TPipe pipe;
    TBuf<TPosition::VECCALC> bpx, bpy;
    const int64_t px_len = args_.bx + 1;
    const int64_t py_len = args_.by + 1;
    if (px_len > 0 && px_len <= 1024) {
        const uint32_t al_x = static_cast<uint32_t>(((px_len + 3) / 4) * 4);
        pipe.InitBuffer(bpx, al_x * 8u);
        args_.ubPx = bpx.Get<int64_t>();
        GlobalTensor<int64_t> gpx;
        gpx.SetGlobalBuffer(args_.px, al_x);
        DataCopy(args_.ubPx, gpx, al_x);
        args_.useUbPx = true;
    }
    if (py_len > 0 && py_len <= 1024) {
        const uint32_t al_y = static_cast<uint32_t>(((py_len + 3) / 4) * 4);
        pipe.InitBuffer(bpy, al_y * 8u);
        args_.ubPy = bpy.Get<int64_t>();
        GlobalTensor<int64_t> gpy;
        gpy.SetGlobalBuffer(args_.py, al_y);
        DataCopy(args_.ubPy, gpy, al_y);
        args_.useUbPy = true;
    }
    if (args_.useUbPx || args_.useUbPy) {
        PipeBarrier<PIPE_ALL>();
    }"""
assert old_proc in text, "old_proc not found"
text = text.replace(old_proc, new_proc, 1)

kpath.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))

for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    raw = (dst / rel).read_bytes()
    assert b"\r\n" not in raw, f"CRLF in {rel}"

sys.path.insert(0, "tools")
import cannjudge as cj
res = cj.submit("6af1ca066bd0f9be379a6c84", str(dst))
print("SUBMIT v2633-gt-datacopy:", res)
