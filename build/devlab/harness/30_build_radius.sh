#!/bin/bash
# 30 — Stage 4a: build a real-shape probe op: radius_probe
#   inputs : q float [m,D], x float [n,D]        (m=20, K=16, n=2048, D=2)
#   outputs: out int64 [m,K], idx int32 [m,K]
#   semantics: per query, first K points (scan order) with d2 <= r2; empty slot = -1
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
B=/workspace/dsh/builds/harness-radiusprobe
P=$B/proj
rm -rf $B && mkdir -p $B

echo "===== 1. IR json ====="
cat > $B/radius_probe.json <<'EOF'
[
{
  "op": "RadiusProbe",
  "input_desc": [
    {"name": "q", "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "x", "param_type": "required", "format": ["ND"], "type": ["float"]}
  ],
  "output_desc": [
    {"name": "out", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "idx", "param_type": "required", "format": ["ND"], "type": ["int32"]}
  ]
}
]
EOF
cat $B/radius_probe.json

echo
echo "===== 2. gen ====="
msopgen gen -i $B/radius_probe.json -c ai_core-ascend910b3 -f aclnn -lan cpp \
            -out $P -op RadiusProbe > $B/gen.log 2>&1
echo "gen rc=$?"
grep -E 'ERROR|error' $B/gen.log | head -10
find $P -name '*.cpp' -o -name '*_tiling.h' | sort

echo
echo "===== 3. tiling header ====="
cat > $P/op_kernel/radius_probe_tiling.h <<'EOF'
#ifndef RADIUS_PROBE_TILING_H
#define RADIUS_PROBE_TILING_H
#include <cstdint>

struct RadiusProbeTilingData {
    uint32_t m;
    uint32_t K;
    uint32_t n;
    uint32_t D;
    float r2;
};

#endif // RADIUS_PROBE_TILING_H
EOF

echo "===== 4. kernel ====="
cat > $P/op_kernel/radius_probe.cpp <<'EOF'
#include "kernel_operator.h"
#include "radius_probe_tiling.h"

using namespace AscendC;
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);

// One AI vector core; copy x and q into UB, scan scalar over UB, write GM.
extern "C" __global__ __aicore__ void radius_probe(GM_ADDR q, GM_ADDR x,
                                                   GM_ADDR out, GM_ADDR idx,
                                                   GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(RadiusProbeTilingData);
    GET_TILING_DATA(t, tiling);

    const uint32_t m = t.m, K = t.K, n = t.n, D = t.D;
    const float r2 = t.r2;
    if (m == 0 || K == 0 || n == 0 || D != 2) { return; }
    if (GetBlockIdx() != 0) { return; }

    GlobalTensor<float> gq, gx;
    GlobalTensor<int64_t> go;
    GlobalTensor<int32_t> gi;
    gq.SetGlobalBuffer((__gm__ float *)q);
    gx.SetGlobalBuffer((__gm__ float *)x);
    go.SetGlobalBuffer((__gm__ int64_t *)out);
    gi.SetGlobalBuffer((__gm__ int32_t *)idx);

    TPipe pipe;
    TBuf<TPosition::VECCALC> bx, bq;
    pipe.InitBuffer(bx, 32 * 1024);
    pipe.InitBuffer(bq, 1024);
    LocalTensor<float> lx = bx.Get<float>();
    LocalTensor<float> lq = bq.Get<float>();

    DataCopy(lx, gx, n * D);
    DataCopy(lq, gq, m * D);
    PipeBarrier<PIPE_ALL>();

    for (uint32_t i = 0; i < m; ++i) {
        const float q0 = lq.GetValue(i * 2 + 0);
        const float q1 = lq.GetValue(i * 2 + 1);
        uint32_t cnt = 0;
        for (uint32_t j = 0; j < n; ++j) {
            const float dx = q0 - lx.GetValue(j * 2 + 0);
            const float dy = q1 - lx.GetValue(j * 2 + 1);
            if (dx * dx + dy * dy <= r2) {
                if (cnt < K) {
                    gi.SetValue(i * K + cnt, (int32_t)j);
                    go.SetValue(i * K + cnt, (int64_t)j);
                }
                ++cnt;
            }
        }
        const uint32_t filled = (cnt < K) ? cnt : K;
        for (uint32_t s = filled; s < K; ++s) {
            gi.SetValue(i * K + s, (int32_t)-1);
            go.SetValue(i * K + s, (int64_t)-1);
        }
    }
}
EOF

echo "===== 5. host (tiling + infershape + opdef) ====="
cat > $P/op_host/radius_probe.cpp <<'EOF'
#include "../op_kernel/radius_probe_tiling.h"
#include "register/op_def_registry.h"

namespace optiling {
static const uint32_t K_FIXED = 16;
static const float R2_FIXED = 0.0025f;   // r = 0.05

static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    RadiusProbeTilingData *t = context->GetTilingData<RadiusProbeTilingData>();
    const gert::StorageShape* sq = context->GetInputShape(0);
    const gert::StorageShape* sx = context->GetInputShape(1);
    if (sq == nullptr || sx == nullptr) { return ge::GRAPH_FAILED; }
    t->m = (uint32_t)sq->GetStorageShape().GetDim(0);
    t->D = (uint32_t)sx->GetStorageShape().GetDim(1);
    t->n = (uint32_t)sx->GetStorageShape().GetDim(0);
    t->K = K_FIXED;
    t->r2 = R2_FIXED;
    context->SetBlockDim(1);
    size_t *ws = context->GetWorkspaceSizes(1);
    ws[0] = 0;
    return ge::GRAPH_SUCCESS;
}
}  // namespace optiling

namespace ge {
static ge::graphStatus InferShape(gert::InferShapeContext* context)
{
    const gert::Shape* sq = context->GetInputShape(0);
    gert::Shape* so = context->GetOutputShape(0);
    gert::Shape* si = context->GetOutputShape(1);
    const int64_t m = sq->GetDim(0);
    so->SetDimNum(2); so->SetDim(0, m); so->SetDim(1, 16);
    si->SetDimNum(2); si->SetDim(0, m); si->SetDim(1, 16);
    return GRAPH_SUCCESS;
}
static ge::graphStatus InferDataType(gert::InferDataTypeContext* context)
{
    (void)context->GetInputDataType(0);
    context->SetOutputDataType(0, ge::DT_INT64);
    context->SetOutputDataType(1, ge::DT_INT32);
    return ge::GRAPH_SUCCESS;
}
}  // namespace ge

namespace ops {
class RadiusProbe : public OpDef {
public:
    explicit RadiusProbe(const char* name) : OpDef(name)
    {
        this->Input("q").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Output("out").ParamType(REQUIRED).DataType({ge::DT_INT64})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Output("idx").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc);
        this->AICore().AddConfig("ascend910b");
    }
};
OP_ADD(RadiusProbe);
}  // namespace ops
EOF

echo
echo "===== 6. build.sh ====="
cd $P
bash $P/build.sh > $B/build.log 2>&1
echo "build rc=$?  (log $(wc -l < $B/build.log) lines)"
grep -n -iE ' error|Error [0-9]|fatal' $B/build.log | head -20
echo "--- artifacts ---"
ls -la $P/build_out/*.run $P/build_out/op_host/*.so 2>/dev/null

echo
echo "===== 7. private install ====="
INS=$B/install
mkdir -p $INS
bash $P/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$INS 2>&1 | tail -4
echo "--- aclnn header ---"
cat $INS/vendors/customize/op_api/include/aclnn_radius_probe.h 2>/dev/null
