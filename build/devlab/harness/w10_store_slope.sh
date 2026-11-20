#!/bin/bash
# w10 - FIRST-PRINCIPLES probe for the write-end question (variant v376-wrdiag)
#   Measures, on the real 910B3, the marginal cost of
#     (a) a scalar GM int32 store  (SetValue on a GlobalTensor)  -> "write end" unit price
#     (b) a scalar UB int32 SetValue (the ntab table prologue)   -> prologue unit price
#   Shape: op table_probe (x float[ntab], prm int32[5d], y int32[BIG])
#   prm dims encode: mode, ns%4096+1, ns/4096+1, blockdim, pre+1
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
V=/workspace/dsh/variants/v376-wrdiag
B=$V/proj
H=$V/logs
rm -rf $V && mkdir -p $V/src $B $H
cp -r /workspace/dsh/builds/harness-repro/proj/. $B/ 2>/dev/null
echo "template project files: $(ls $B 2>/dev/null | tr '\n' ' ')"

echo "===== 1. kernel ====="
cat > $B/op_kernel/table_probe.cpp <<'EOF'
#include "kernel_operator.h"
#include "table_probe_tiling.h"

using namespace AscendC;
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);

extern "C" __global__ __aicore__ void table_probe(GM_ADDR x, GM_ADDR prm,
                                                  GM_ADDR y, GM_ADDR workspace, GM_ADDR tiling)
{
    (void)workspace;
    REGISTER_TILING_DEFAULT(TableProbeTilingData);
    GET_TILING_DATA(t, tiling);

    const uint32_t ntab  = t.ntab;   // UB table entries (real prologue scale)
    const uint32_t mode  = t.mode;   // 0 = UB fill only, 1 = UB fill + GM store loop
    const uint32_t ns    = t.uoff;   // GM scalar stores per core
    const uint32_t padkb = t.padkb;
    const uint32_t pre   = t.pre;    // 1 = do the second table first (real prologue order)

    GlobalTensor<int32_t> gy;
    gy.SetGlobalBuffer((__gm__ int32_t *)y);

    TPipe pipe;
    if (padkb > 0) {
        TBuf<TPosition::VECCALC> bpad;
        pipe.InitBuffer(bpad, padkb * 1024);
    }
    TBuf<TPosition::VECCALC> buf;
    pipe.InitBuffer(buf, 8192 * 2 + 512);
    LocalTensor<int32_t> base = buf.Get<int32_t>();
    LocalTensor<int32_t> ixs = base;
    LocalTensor<int32_t> ixb = base[(int32_t)(8192 / 4)];

    if (pre == 1) {
        for (uint32_t e = 0; e < ntab; ++e) { ixb.SetValue((int32_t)e, (int32_t)(e * 8)); }
        PipeBarrier<PIPE_ALL>();
    }

    if (mode == 0) {
        for (uint32_t i = 0; i < ntab; ++i) { ixs.SetValue((int32_t)i, (int32_t)i); }
        PipeBarrier<PIPE_ALL>();
        DataCopy(gy, ixs, ntab);
        PipeBarrier<PIPE_ALL>();
    } else {
        // scalar GM store loop: exactly the instruction class RadiusPut uses.
        const int64_t bid = (int64_t)GetBlockIdx();
        const int64_t b = bid * (int64_t)ns;
        for (uint32_t q = 0; q < ns; ++q) {
            gy.SetValue(b + (int64_t)q, (int32_t)(q + 1u));
        }
        PipeBarrier<PIPE_ALL>();
    }
}
EOF

echo "===== 2. host ====="
cat > $B/op_host/table_probe.cpp <<'EOF'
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
    t->uoff  = ((uint32_t)s.GetDim(1) - 1) + ((uint32_t)s.GetDim(2) - 1) * 4096;
    t->padkb = 0;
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
    const gert::Shape* sp = context->GetInputShape(1);
    gert::Shape* sy = context->GetOutputShape(0);
    sy->SetDimNum(1);
    sy->SetDim(0, (sp->GetDim(0) - 1) * 4096 - 1);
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

echo "===== 3. rebuild + install ====="
cd $B
bash $B/build.sh > $H/build.log 2>&1
echo "build rc=$?"
grep -n -iE ' error|Error [0-9]|fatal' $H/build.log | head -10
ls -la $B/build_out/*.run 2>/dev/null | tail -2
bash $B/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$V/install 2>&1 | tail -2
I=$V/install/vendors/customize
ls $I/op_api/lib 2>/dev/null | head

echo "===== 4. driver ====="
cat > $H/driver.cpp <<'EOF'
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <algorithm>
#include <chrono>
#include "acl/acl.h"
#include "aclnn/acl_meta.h"
#include "aclnn_table_probe.h"

#define CK(e) do { int _r=(int)(e); if(_r!=0){ printf("FAIL %s -> %d msg=%s\n", #e, _r, aclGetRecentErrMsg()); return 2;} } while(0)

static void stat(const char* tag, std::vector<double>& v)
{
    std::sort(v.begin(), v.end());
    double s = 0; for (double d : v) s += d;
    printf("  %-26s median=%9.3f us  min=%9.3f us (n=%zu)\n", tag, v[v.size()/2], v.front(), v.size());
}

int main(int argc, char** argv)
{
    int mode = (argc > 1) ? atoi(argv[1]) : 0;
    int ntab = (argc > 2) ? atoi(argv[2]) : 2048;
    int ns   = (argc > 3) ? atoi(argv[3]) : 0;
    int bdim = (argc > 4) ? atoi(argv[4]) : 40;
    int pre  = (argc > 5) ? atoi(argv[5]) : 0;
    int reps = (argc > 6) ? atoi(argv[6]) : 40;
    const int WARM = 10;
    const int64_t YLEN = 4LL << 20;   // 4M int32 = 16 MB store target

    CK(aclInit(nullptr));
    CK(aclrtSetDevice(0));
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));

    std::vector<float> hx(ntab, 1.0f);
    std::vector<int32_t> hy(YLEN, 0);
    int64_t p0 = mode + 1, p1 = (ns % 4096) + 1, p2 = (ns / 4096) + 1, p3 = bdim, p4 = pre + 1;

    void *dx=nullptr,*dp=nullptr,*dy=nullptr;
    CK(aclrtMalloc(&dx, hx.size()*4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dp, 5*4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dy, (size_t)YLEN*4, ACL_MEM_MALLOC_HUGE_FIRST));
    int32_t hp[5] = {(int32_t)p0,(int32_t)p1,(int32_t)p2,(int32_t)p3,(int32_t)p4};
    CK(aclrtMemcpy(dx, hx.size()*4, hx.data(), hx.size()*4, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dp, 20, hp, 20, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dy, (size_t)YLEN*4, hy.data(), (size_t)YLEN*4, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t xd[1]={ntab}, xs[1]={1};
    int64_t pd[5]={p0,p1,p2,p3,p4}, ps[5]={p1*p2*p3*p4,p2*p3*p4,p3*p4,p4,1};
    int64_t yd[1]={p0*4096-1}, ys[1]={1};
    aclTensor* tx = aclCreateTensor(xd,1,ACL_FLOAT,xs,0,ACL_FORMAT_ND,xd,1,dx);
    aclTensor* tp = aclCreateTensor(pd,5,ACL_INT32,ps,0,ACL_FORMAT_ND,pd,5,dp);
    aclTensor* ty = aclCreateTensor(yd,1,ACL_INT32,ys,0,ACL_FORMAT_ND,yd,1,dy);
    if(!tx||!tp||!ty){ printf("FAIL create tensor\n"); return 2; }

    uint64_t wsSize=0; aclOpExecutor* exec=nullptr;
    CK(aclnnTableProbeGetWorkspaceSize(tx,tp,ty,&wsSize,&exec));
    void* ws=nullptr;
    if(wsSize>0) CK(aclrtMalloc(&ws,wsSize,ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclSetAclOpExecutorRepeatable(exec));
    CK(aclnnTableProbe(ws,wsSize,exec,stream));
    CK(aclrtSynchronizeStream(stream));
    {
        std::vector<int32_t> chk((size_t)bdim*ns > 0 ? (size_t)bdim*ns : 1, 0);
        CK(aclrtMemcpy(chk.data(), chk.size()*4, dy, chk.size()*4, ACL_MEMCPY_DEVICE_TO_HOST));
        int bad=0; for(int64_t i=0;i<(int64_t)bdim*ns && i<(int64_t)chk.size();++i){ if(chk[i]!=(int32_t)(i%ns+1)) ++bad; }
        printf("VERIFY mode=%d ns=%d bdim=%d pre=%d  bad=%d/%d\n", mode, ns, bdim, pre, bad, (int)(bdim*ns));
    }

    aclrtEvent e0=nullptr,e1=nullptr;
    CK(aclrtCreateEvent(&e0)); CK(aclrtCreateEvent(&e1));
    std::vector<double> kern, wall, enq;
    for(int it=0; it<WARM+reps; ++it){
        CK(aclrtSynchronizeStream(stream));
        CK(aclrtRecordEvent(e0,stream));
        auto t0=std::chrono::steady_clock::now();
        CK(aclnnTableProbe(ws,wsSize,exec,stream));
        auto t1=std::chrono::steady_clock::now();
        CK(aclrtRecordEvent(e1,stream));
        CK(aclrtSynchronizeStream(stream));
        auto t2=std::chrono::steady_clock::now();
        float ms=0; CK(aclrtEventElapsedTime(&ms,e0,e1));
        if(it>=WARM){
            kern.push_back((double)ms*1000.0);
            wall.push_back(std::chrono::duration<double,std::micro>(t2-t0).count());
            enq.push_back(std::chrono::duration<double,std::micro>(t1-t0).count());
        }
    }
    printf("TIMING mode=%d ntab=%d ns=%d bdim=%d pre=%d reps=%d\n", mode, ntab, ns, bdim, pre, reps);
    stat("kernel_us(events)", kern);
    stat("wall_us(launch+sync)", wall);
    stat("enqueue_us(host)", enq);

    aclDestroyTensor(tx); aclDestroyTensor(tp); aclDestroyTensor(ty);
    if(ws) aclrtFree(ws);
    aclrtFree(dx); aclrtFree(dp); aclrtFree(dy);
    aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
    aclrtDestroyStream(stream); aclrtResetDevice(0); aclFinalize();
    return 0;
}
EOF

g++ -O2 -std=c++17 $H/driver.cpp -o $H/driver \
    -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -10
echo "driver $(stat -c %s $H/driver 2>/dev/null || echo NONE) B"

echo "===== 5. RUN: UB table fill slope (ntab sweep, 1 core) ====="
R() {
  LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
  ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
      timeout 200 $H/driver "$@" 2>&1 | grep -E 'VERIFY|TIMING|kernel_us|wall_us|enqueue_us|FAIL'
}
for nt in 0 256 512 1024 2048; do R 0 $nt 0 1 0 40; done
echo
echo "===== 6. RUN: prologue = 2 tables (pre=1) ====="
for nt in 512 1024 2048; do R 0 $nt 0 1 1 40; done
echo
echo "===== 7. RUN: scalar GM store slope, bdim=40 (like c1/c7) ====="
for s in 0 32 64 128 256 512 1024; do R 1 64 $s 40 0 40; done
echo
echo "===== 8. RUN: same at bdim=1 and bdim=20 ====="
for s in 0 128 256 512 1024; do R 1 64 $s 1 0 40; done
for s in 0 128 256 512 1024; do R 1 64 $s 20 0 40; done
echo "----- w10 done rc=$? -----"
