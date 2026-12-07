import pathlib
import shutil
import sys

src = pathlib.Path("devlab_tmp/v2631-true-closedwin")
dst = pathlib.Path("devlab_tmp/v2632-empty-infer")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

# 1. Update op_host/radius.cpp: implement proper InferShape & InferDataType
hpath = dst / "op_host" / "radius.cpp"
htext = hpath.read_text(encoding="utf-8")
old_infer = """namespace ge {
    static graphStatus InferShape(gert::InferShapeContext *context) {
        return GRAPH_SUCCESS;
    }
    static graphStatus InferDataType(gert::InferDataTypeContext *context) {
        return ge::GRAPH_SUCCESS;
    }
}  // namespace ge"""

new_infer = """namespace ge {
    static graphStatus InferShape(gert::InferShapeContext *context) {
        const gert::Shape *y_shape = context->GetInputShape(1);
        gert::Shape *out_shape = context->GetOutputShape(0);
        if (y_shape == nullptr || out_shape == nullptr) {
            return GRAPH_FAILED;
        }
        int64_t m = y_shape->GetDim(0);
        int64_t k = 32;
        const gert::RuntimeAttrs *attrs = context->GetAttrs();
        if (attrs != nullptr) {
            const int64_t *attr_k = attrs->GetInt(1);
            if (attr_k != nullptr) { k = *attr_k; }
        }
        if (k < 0) { k = 0; }
        out_shape->SetDimNum(2);
        out_shape->SetDim(0, 2);
        out_shape->SetDim(1, m * k);
        return GRAPH_SUCCESS;
    }
    static graphStatus InferDataType(gert::InferDataTypeContext *context) {
        context->SetOutputDataType(0, ge::DT_INT64);
        return ge::GRAPH_SUCCESS;
    }
}  // namespace ge"""
assert old_infer in htext, "old_infer not found"
htext = htext.replace(old_infer, new_infer, 1)
hpath.write_bytes(htext.replace("\r\n", "\n").encode("utf-8"))

# 2. Update op_kernel/radius.cpp:
#   a) empty x-batch (xbe <= xb) in a.seg (even for small2d) => (-1,-1), no wraparound!
#   b) r > 0.0f strict guard (no r2 > 0.0f fallback)
kpath = dst / "op_kernel" / "radius.cpp"
ktext = kpath.read_text(encoding="utf-8")

old_rguard = """    if (r > 0.0f || r2 > 0.0f) {"""
new_rguard = """    if (r > 0.0f && n > 0 && !(closedWin && xb >= xe)) {"""
assert old_rguard in ktext, "old_rguard not found"
ktext = ktext.replace(old_rguard, new_rguard, 1)

old_seg_else = """            } else if (a.bx > 0) {
                const int64_t bi = (b < a.bx) ? b : (a.bx - 1);
                xb = a.px[bi];
                xbe = a.px[bi + 1];
                xe = a.n;
            } else {"""

new_seg_else = """            } else if (a.bx > 0) {
                const int64_t bi = (b < a.bx) ? b : (a.bx - 1);
                xb = a.px[bi];
                xbe = a.px[bi + 1];
                if (xb < 0) { xb = 0; }
                if (xbe > a.n) { xbe = a.n; }
                if (xbe <= xb) {
                    // Empty x-batch: force no hits (-1,-1)
                    xb = 0; xbe = 0; xe = 0;
                } else {
                    xe = a.n;
                }
            } else {"""
assert old_seg_else in ktext, "old_seg_else not found"
ktext = ktext.replace(old_seg_else, new_seg_else, 1)

# Also pass emptyBatch = (a.seg && xbe <= xb) via closedWin | emptyBatch so empty batch skips scan!
old_call = """        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead, a.closedWin);"""
new_call = """        const bool emptyBatch = a.seg && (xbe <= xb);
        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe && !emptyBatch, xbe, a.n, a.bhead && !emptyBatch, a.closedWin || emptyBatch);"""
assert old_call in ktext, "old_call not found"
ktext = ktext.replace(old_call, new_call, 1)

kpath.write_bytes(ktext.replace("\r\n", "\n").encode("utf-8"))

for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    raw = (dst / rel).read_bytes()
    assert b"\r\n" not in raw, f"CRLF in {rel}"

sys.path.insert(0, "tools")
import cannjudge as cj
res = cj.submit("6af1ca066bd0f9be379a6c84", str(dst))
print("SUBMIT v2632-empty-infer:", res)
