#!/bin/bash
# h52 — Phase A/B: richer repro kernel with the real prologue's shape, plus a
# parameter sweep. All params ride in the *shape* of input `prm` (never read),
# so one .o covers the whole sweep.
#   prm int32 [mode+1, uoff/64+1, padkb+1, blockdim, pre+1]
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
B=/workspace/dsh/builds/harness-repro
P=$B/proj
H=/workspace/dsh/harness/repro
mkdir -p $H

echo "===== 1. tiling header ====="
cat > $P/op_kernel/table_probe_tiling.h <<'EOF'
#ifndef TABLE_PROBE_TILING_H
#define TABLE_PROBE_TILING_H
#include <cstdint>

struct TableProbeTilingData {
    uint32_t ntab;
    uint32_t mode;     // 0 scalar / 1 CreateVecIndex / 2 ArithProgression / 3 Duplicate
    uint32_t uoff;     // byte offset of the identity table inside its TBuf
    uint32_t padkb;    // KB allocated BEFORE the table buffer (simulates a full UB)
    uint32_t pre;      // 0 nothing / 1 scalar-fill the 2nd table first (real prologue)
};

#endif // TABLE_PROBE_TILING_H
EOF

echo "===== 2. kernel ====="
cat > $P/op_kernel/table_probe.cpp <<'EOF'
#include "kernel_operator.h"
#include "table_probe_tiling.h"

using namespace AscendC;
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);

extern "C" __global__ __aicore__ void table_probe(GM_ADDR x, GM_ADDR prm,
                                                  GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(TableProbeTilingData);
    GET_TILING_DATA(t, tiling);

    const uint32_t ntab  = t.ntab;
    const uint32_t mode  = t.mode;
    const uint32_t uoff  = t.uoff;
    const uint32_t padkb = t.padkb;
    const uint32_t pre   = t.pre;

    GlobalTensor<int32_t> gy;
    gy.SetGlobalBuffer((__gm__ int32_t *)y);

    TPipe pipe;
    if (padkb > 0) {
        TBuf<TPosition::VECCALC> bpad;
        pipe.InitBuffer(bpad, padkb * 1024);
    }
    TBuf<TPosition::VECCALC> buf;
    pipe.InitBuffer(buf, 8192 * 2 + uoff + 256);
    LocalTensor<int32_t> base = buf.Get<int32_t>();
    LocalTensor<int32_t> ixs = base[(int32_t)(uoff / 4)];
    LocalTensor<int32_t> ixb = base[(int32_t)((uoff + 8192) / 4)];

    if (pre == 1) {
        for (uint32_t e = 0; e < ntab; ++e) { ixb.SetValue((int32_t)e, (int32_t)(e * 8)); }
        PipeBarrier<PIPE_ALL>();
    }

    if (mode == 0) {
        for (uint32_t i = 0; i < ntab; ++i) { ixs.SetValue((int32_t)i, (int32_t)i); }
    } else if (mode == 1) {
        CreateVecIndex(ixs, (int32_t)0, ntab);
    } else if (mode == 2) {
        ArithProgression(ixs, (int32_t)0, (int32_t)1, ntab);
    } else {
        Duplicate(ixs, (int32_t)0, ntab);
    }

    PipeBarrier<PIPE_ALL>();
    DataCopy(gy, ixs, ntab);
    PipeBarrier<PIPE_ALL>();
}
EOF

echo "===== 3. host ====="
cat > $P/op_host/table_probe.cpp <<'EOF'
#include "../op_kernel/table_probe_tiling.h"
#include "register/op_def_registry.h"

namespace optiling {
static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    TableProbeTilingData *t = context->GetTilingData<TableProbeTilingData>();
    const gert::StorageShape* sx = context->GetInputShape(0);
    const gert::StorageShape* sp = context->GetInputShape(1);
    if (sx == nullptr || sp == nullptr) { return ge::GRAPH_FAILED; }
    const gert::Shape& s = sp->GetStorageShape();
    t->ntab  = (uint32_t)sx->GetStorageShape().GetDim(0);
    t->mode  = (uint32_t)s.GetDim(0) - 1;
    t->uoff  = ((uint32_t)s.GetDim(1) - 1) * 64;
    t->padkb = (uint32_t)s.GetDim(2) - 1;
    t->pre   = (uint32_t)s.GetDim(4) - 1;
    context->SetBlockDim((int64_t)s.GetDim(3));
    size_t *ws = context->GetWorkspaceSizes(1);
    ws[0] = 0;
    return ge::GRAPH_SUCCESS;
}
}  // namespace optiling

namespace ge {
static ge::graphStatus InferShape(gert::InferShapeContext* context)
{
    const gert::Shape* sx = context->GetInputShape(0);
    gert::Shape* sy = context->GetOutputShape(0);
    sy->SetDimNum(1);
    sy->SetDim(0, sx->GetDim(0));
    return GRAPH_SUCCESS;
}
static ge::graphStatus InferDataType(gert::InferDataTypeContext* context)
{
    (void)context->GetInputDataType(0);
    context->SetOutputDataType(0, ge::DT_INT32);
    return GRAPH_SUCCESS;
}
}  // namespace ge

namespace ops {
class TableProbe : public OpDef {
public:
    explicit TableProbe(const char* name) : OpDef(name)
    {
        this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("prm").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Output("y").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc);
        this->AICore().AddConfig("ascend910b");
    }
};
OP_ADD(TableProbe);
}  // namespace ops
EOF

echo "===== 4. rebuild ====="
cd $P
bash $P/build.sh > $B/build2.log 2>&1
echo "build rc=$?"
grep -n -iE ' error|Error [0-9]|fatal' $B/build2.log | head -20

echo "===== 5. reinstall ====="
INS=$B/install
bash $P/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$INS 2>&1 | tail -2
echo "done"
