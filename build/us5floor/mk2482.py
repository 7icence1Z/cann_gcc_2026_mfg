# -*- coding: utf-8 -*-
# v2482-us4floor 生成器：从 v2474-t4tab 整目录复制，做「前缀 K 命中早退」的两处插入。
import io, os, shutil, hashlib

ROOT = r"D:\cann_gcc_2026_mfg"
SRC = os.path.join(ROOT, "ops", "radius", "v2474-t4tab")
DST = os.path.join(ROOT, "ops", "radius", "v2482-us4floor")
KER = os.path.join(DST, "op_kernel", "radius.cpp")

if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)

with io.open(KER, "r", encoding="utf-8", newline="") as f:
    src = f.read()

assert src.count("\r\n") == 0, "source has CRLF"

# ---- 插入 1：前缀扫描 + 打开 `if (!pfxOK) {` ----
A = (
"        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }\n"
"        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }\n"
)
assert src.count(A) == 1, ("anchor A", src.count(A))

INS = """        //   ===== [v2482-us4floor · 唯一变量] 前缀 K 命中早退 =====
        //   结构事实：金标 first-K 是**扫描序升序**截断 ⇒ 若前 `PFXL` 个点上已经拿到
        //   >= `kk` 个命中，则"全量压实后的前 `kk` 个"与"前缀压实后的前 `kk` 个"逐位相同。
        //   ⇒ 命中率 >= kk/PFXL 时，整条扫描（距离链 + 压实）只需跑前缀 1/4 的 lane。
        //   失败（任一查询前缀命中 < kk）⇒ `pfxOK=false`，原封不动跑全量代码（无新 DMA，只浪费前缀那一次）。
        const uint32_t PFXL = 512u;            // 256 的整数倍 ⇒ 与 `as` 同粒度，切片步长自洽
        bool pfxOK = false;
        if ((!segA) && (!a.seg) && (!a.ignSame) && (al > PFXL) &&
            (rem * (int32_t)PFXL <= (int32_t)NBB)) {
            const int32_t tlp = rem * (int32_t)PFXL;
            for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * (int32_t)PFXL], c0, -yy0[t], PFXL); }
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * (int32_t)PFXL], c1, -yy1[t], PFXL); }
            PipeBarrier<PIPE_V>();
            Mul(d2, d2, d2, (uint32_t)tlp);
            PipeBarrier<PIPE_V>();
            MulAddDst(d2, tt, tt, (uint32_t)tlp);
            if (DD == 3) {
                PipeBarrier<PIPE_V>();
                for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * (int32_t)PFXL], c2, -yy2[t], PFXL); }
                PipeBarrier<PIPE_V>();
                MulAddDst(d2, tt, tt, (uint32_t)tlp);
            }
            PipeBarrier<PIPE_V>();
            CompareScalar(mk8, d2, a.r2, CMPMODE::LE, (uint32_t)tlp);
            PipeBarrier<PIPE_V>();
            //   `ft` 与 `d2` 同址（L2588 的复用）⇒ 预填必须排在 `CompareScalar` 之后（d2 已死）。
            for (int32_t t = 0; t < rem; ++t) {
                Duplicate(ft[(uint32_t)(t * (int32_t)PFXL)], -1.0f, kk8i);
            }
            PipeBarrier<PIPE_V>();
            int64_t pcnt[4] = {0, 0, 0, 0};
            for (int32_t t = 0; t < rem; ++t) {
                uint64_t selv = 0;
                GatherMask(ft[t * (int32_t)PFXL].template ReinterpretCast<int32_t>(),
                           ixf.template ReinterpretCast<int32_t>(),
                           mk8U[(uint32_t)((t * (int32_t)PFXL) >> 5u)], true, PFXL,
                           {1, 1, 0, 0}, selv);
                pcnt[t] = (int64_t)selv;
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::S_V>(0);           // V(压实) → S(读计数)
            SetFlag<HardEvent::S_V>(0);
            bool allk = true;
            for (int32_t t = 0; t < rem; ++t) {
                if (pcnt[t] < (int64_t)kk) { allk = false; }
            }
            if (allk) {
                PipeBarrier<PIPE_V>();
                for (int32_t t = 0; t < rem; ++t) {
                    const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
                    Adds(cS[rowOff], ft[(uint32_t)(t * (int32_t)PFXL)], 0.0f, kk8i);
                }
                PipeBarrier<PIPE_V>();
                pfxOK = true;
            }
        }
        if (!pfxOK) {
"""
src = src.replace(A, INS + A, 1)

# ---- 插入 2：关闭 `if (!pfxOK) {` ----
B = (
"        SetFlag<HardEvent::S_V>(0);\n"
"        WaitFlag<HardEvent::S_V>(0);                 // S(标量写 cS) → V(下面魔数链读 cS)\n"
"        }\n"
)
assert src.count(B) == 1, ("anchor B", src.count(B))
src = src.replace(B, B + "        }   // [v2482-us4floor] end `if (!pfxOK) {`\n", 1)

assert "\ufffd" not in src
with io.open(KER, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)

with io.open(KER, "r", encoding="utf-8", newline="") as f:
    chk = f.read()
print("CRLF:", chk.count("\r\n"), "bytes:", os.path.getsize(KER))
for nm in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
    p = os.path.join(DST, nm.replace("/", os.sep))
    print(nm, os.path.getsize(p), hashlib.md5(io.open(p, "rb").read()).hexdigest())
print("kernel md5", hashlib.md5(io.open(KER, "rb").read()).hexdigest())
tot = sum(os.path.getsize(os.path.join(dp, fn)) for dp, _, fns in os.walk(DST) for fn in fns)
print("total", tot)
