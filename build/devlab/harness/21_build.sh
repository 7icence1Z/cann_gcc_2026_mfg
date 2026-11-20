#!/bin/bash
# 21 — Stage 2b: full repeatable build of the AddCustom aclnn custom op.
# gen -> patch kernel/host -> msopgen compile -> report artifacts.
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
B=/workspace/dsh/builds/harness-addcustom
P=$B/proj

echo "===== 1. msopgen gen (fresh) ====="
rm -rf $P
msopgen gen -i $B/add_custom.json -c ai_core-ascend910b3 -f aclnn -lan cpp \
            -out $P -op AddCustom > $B/gen.log 2>&1
echo "gen rc=$?  (log $(wc -l < $B/gen.log) lines)"

echo
echo "===== 2. kernel impl (vector add, AIV only, 1 block) ====="
cat > $P/op_kernel/add_custom.cpp <<'EOF'
#include "kernel_operator.h"
#include "add_custom_tiling.h"

using namespace AscendC;
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);

extern "C" __global__ __aicore__ void add_custom(GM_ADDR x1, GM_ADDR x2, GM_ADDR y,
                                                 GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(AddCustomTilingData);
    GET_TILING_DATA(tilingData, tiling);

    int32_t n = (int32_t)tilingData.size;
    TPipe pipe;
    TBuf<TPosition::VECCALC> b0, b1, b2;
    pipe.InitBuffer(b0, 32 * 1024);
    pipe.InitBuffer(b1, 32 * 1024);
    pipe.InitBuffer(b2, 32 * 1024);
    LocalTensor<float> l0 = b0.Get<float>();
    LocalTensor<float> l1 = b1.Get<float>();
    LocalTensor<float> l2 = b2.Get<float>();

    GlobalTensor<float> g0, g1, g2;
    g0.SetGlobalBuffer((__gm__ float *)x1);
    g1.SetGlobalBuffer((__gm__ float *)x2);
    g2.SetGlobalBuffer((__gm__ float *)y);

    if (n <= 0) { return; }
    int32_t off = 0;
    while (off < n) {
        int32_t cnt = n - off;
        if (cnt > 8192) { cnt = 8192; }
        DataCopy(l0, g0[off], cnt);
        DataCopy(l1, g1[off], cnt);
        PipeBarrier<PIPE_ALL>();
        Add(l2, l0, l1, cnt);
        PipeBarrier<PIPE_ALL>();
        DataCopy(g2[off], l2, cnt);
        PipeBarrier<PIPE_ALL>();
        off += cnt;
    }
}
EOF

echo "===== 3. host: blockDim 1, workspace 0 ====="
python3 - "$P/op_host/add_custom.cpp" <<'PY'
import sys, re, pathlib
p = pathlib.Path(sys.argv[1]); s = p.read_text(encoding="utf-8")
s = s.replace("context->SetBlockDim(8);", "context->SetBlockDim(1);")
p.write_text(s, encoding="utf-8")
print("patched SetBlockDim ->", re.search(r"SetBlockDim\(\d+\)", s).group(0))
PY

echo
echo "===== 4. build.sh (the CMake project's own entry; msopgen compile is legacy-only) ====="
cd $P
bash $P/build.sh > $B/build.log 2>&1
BRC=$?
echo "build rc=$BRC  (log $(wc -l < $B/build.log) lines)"
echo "--- errors ---"
grep -n -iE 'error|fatal|failed' $B/build.log | head -30

echo
echo "===== 5. artifacts ====="
find $P/build_out -maxdepth 3 -type f \( -name '*.run' -o -name '*.so' -o -name '*.o' -o -name '*.json' \) 2>/dev/null | sort | head -40
echo "--- build_out top ---"
ls -la $P/build_out 2>/dev/null
