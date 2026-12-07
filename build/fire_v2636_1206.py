import pathlib
import shutil
import sys

src = pathlib.Path("devlab_tmp/v2631-true-closedwin")
dst = pathlib.Path("devlab_tmp/v2636-infer-only")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)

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

for rel in ["op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"]:
    assert b"\r\n" not in (dst / rel).read_bytes()

sys.path.insert(0, "tools")
import cannjudge as cj
res = cj.submit("6af1ca066bd0f9be379a6c84", str(dst))
print("SUBMIT v2636-infer-only:", res)
