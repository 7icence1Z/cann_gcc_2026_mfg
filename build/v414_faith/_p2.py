import io
p = r"build\v414_faith\gen_kernel.py"
s = io.open(p, encoding="utf-8", newline="").read()

# --- host: read ptr dims, write bx/by; add optional inputs ---
old = """    const gert::StorageShape *sx = context->GetInputShape(0);
    const gert::StorageShape *sy = context->GetInputShape(1);
    if (sx == nullptr || sy == nullptr) {{ return ge::GRAPH_FAILED; }}"""
new = """    const gert::StorageShape *sx = context->GetInputShape(0);
    const gert::StorageShape *sy = context->GetInputShape(1);
    if (sx == nullptr || sy == nullptr) {{ return ge::GRAPH_FAILED; }}
    // ptr_x / ptr_y are optional: absent => bx = by = 1 (single batch, exactly
    // the c4/c5 cells).  Present => bx = len(ptr_x)-1, by = len(ptr_y)-1.
    const gert::StorageShape *spx = context->GetOptionalInputShape(2);
    const gert::StorageShape *spy = context->GetOptionalInputShape(3);
    int64_t bx = 1, by = 1;
    if (spx != nullptr && spx->GetStorageShape().GetDimNum() > 0) {{
        bx = spx->GetStorageShape().GetDim(0) - 1;
    }}
    if (spy != nullptr && spy->GetStorageShape().GetDimNum() > 0) {{
        by = spy->GetStorageShape().GetDim(0) - 1;
    }}
    if (bx < 1) {{ bx = 1; }}
    if (by < 1) {{ by = 1; }}"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """    t->ignSame = ign ? 1u : 0u;"""
new = """    t->ignSame = ign ? 1u : 0u;
    t->bx = static_cast<uint32_t>(bx);
    t->by = static_cast<uint32_t>(by);"""
assert s.count(old) == 1
s = s.replace(old, new)

# block dim: judge pins blockDim for multi-batch cells; keep min(cores, m) but
# allow the block_dim attr (already handled).  Nothing to change.

old = """        this->Input("y").ParamType(REQUIRED)
            .DataType({{ge::DT_FLOAT, ge::DT_FLOAT16}})
            .Format({{ge::FORMAT_ND, ge::FORMAT_ND}});"""
new = """        this->Input("y").ParamType(REQUIRED)
            .DataType({{ge::DT_FLOAT, ge::DT_FLOAT16}})
            .Format({{ge::FORMAT_ND, ge::FORMAT_ND}});
        this->Input("ptr_x").ParamType(OPTIONAL).DataType({{ge::DT_INT64, ge::DT_INT64}})
            .Format({{ge::FORMAT_ND, ge::FORMAT_ND}});
        this->Input("ptr_y").ParamType(OPTIONAL).DataType({{ge::DT_INT64, ge::DT_INT64}})
            .Format({{ge::FORMAT_ND, ge::FORMAT_ND}});"""
assert s.count(old) == 1
s = s.replace(old, new)

old = """    {{"name": "y", "param_type": "required", "format": ["ND"], "type": ["float"]}}
  ],"""
new = """    {{"name": "y", "param_type": "required", "format": ["ND"], "type": ["float"]}},
    {{"name": "ptr_x", "param_type": "optional", "format": ["ND"], "type": ["int64"]}},
    {{"name": "ptr_y", "param_type": "optional", "format": ["ND"], "type": ["int64"]}}
  ],"""
assert s.count(old) == 1
s = s.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(s)
print("host + ir patched")
