import io, re, subprocess, os, sys
sys.path.insert(0, "tools")
import radius_hostsim as H

core = H.extract_core("ops/radius/v154-twobitprobe/op_kernel/radius.cpp")
drv = r"""
#include <cstdio>
#include <cstdlib>
int main() {
    for (int bx : {1, 3}) {
        for (int ign : {0, 1}) {
            const int64_t M = 2, K = 4, N = 8, BY = 1;
            int64_t px[4] = {0, 0, 0, 0};
            int64_t py[2] = {0, 0};
            float xs[16] = {0}, ys[8] = {0};
            int64_t out[2 * M * K];
            for (int t = 0; t < 2 * M * K; ++t) out[t] = -999;
            RadiusCoreArgs a;
            a.m = M; a.k = K; a.by = BY; a.bx = bx; a.n = N;
            a.q0 = 0; a.q1 = M;
            a.r2 = 0.0f;                 // 关掉扫描，探针短路在本行之后
            a.ignSame = (ign != 0);
            a.x = (uint8_t *)xs; a.y = (uint8_t *)ys;
            a.px = px; a.py = py;
            a.o0 = out; a.o1 = out + M * K;
            a.probe = 1;
            RadiusRunRange<2, false>(a);
            printf("bx=%d ign=%d ->", bx, ign);
            for (int i = 0; i < M; ++i) printf("  q%d=(", i);
            for (int i = 0; i < M; ++i) {
                for (int c = 0; c < K; ++c) printf("(%lld,%lld)", (long long)out[i*K+c], (long long)out[M*K + i*K+c]);
                printf(i + 1 < M ? "  " : "\n");
            }
        }
    }
    return 0;
}
"""
src = "build/probe_harness.cpp"
io.open(src, "w", encoding="utf-8", newline="\n").write(H.PRELUDE + core + drv)
print("harness bytes:", os.path.getsize(src))
r = subprocess.run(["g++", "-O0", "-std=c++14", "-o", "build/probe_harness.exe", src], capture_output=True, text=True)
print("compile rc:", r.returncode, r.stderr[:800])
if r.returncode == 0:
    r2 = subprocess.run(["build/probe_harness.exe"], capture_output=True, text=True)
    print(r2.stdout)
    print(r2.stderr[:400])
