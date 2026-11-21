// mbw.cpp -- HBM stream bandwidth on the devlab box, via aclrtMemcpy D2D.
// Purpose: the fixpipe rig measured L0C->GM at 1228-1570 B/tick/core but its whole
// working set was 20 x 64 KB = 1.28 MB, i.e. L2-resident.  The cube plan for radius
// needs to stream m x window distances through GM: c4 = 1.495e8 pairs => 598 MB f32
// written + 598 MB read back.  That traffic is HBM-bound, so we must know what HBM
// actually gives on this box before pricing anything.
// Caveat: aclrtMemcpy D2D goes through the copy engine (SDMA), not the AIV/MTE3 path,
// so this is a CEILING, not the kernel's own store bandwidth.  Recorded as such.
#include <acl/acl.h>
#include <cstdio>
#include <cstdlib>
#include <chrono>
#include <vector>

static double gbps(size_t bytes, double ms) {
    // bytes read + bytes written = 2 * bytes for a copy
    return (2.0 * (double)bytes) / (ms * 1e-3) / 1e9;
}

int main(int argc, char** argv) {
    size_t mb = (argc > 1) ? (size_t)atoll(argv[1]) : 512;
    int iters = (argc > 2) ? atoi(argv[2]) : 5;
    size_t bytes = mb * 1024ULL * 1024ULL;

    aclError ret = aclInit(nullptr);
    if (ret != ACL_SUCCESS) { printf("aclInit rc=%d\n", ret); return 1; }
    ret = aclrtSetDevice(0);
    if (ret != ACL_SUCCESS) { printf("setDevice rc=%d\n", ret); return 1; }
    aclrtContext ctx = nullptr;
    aclrtCreateContext(&ctx, 0);
    aclrtStream stream = nullptr;
    aclrtCreateStream(&stream);

    void* dA = nullptr; void* dB = nullptr;
    ret = aclrtMalloc(&dA, bytes, ACL_MEM_MALLOC_HUGE_FIRST);
    if (ret != ACL_SUCCESS) { printf("malloc A rc=%d (%zu MB)\n", ret, mb); return 1; }
    ret = aclrtMalloc(&dB, bytes, ACL_MEM_MALLOC_HUGE_FIRST);
    if (ret != ACL_SUCCESS) { printf("malloc B rc=%d\n", ret); return 1; }
    std::vector<char> h(1 << 20, (char)0x5A);
    aclrtMemcpy(dA, bytes, h.data(), h.size(), ACL_MEMCPY_HOST_TO_DEVICE);

    // warm-up so page tables / clocks settle
    for (int w = 0; w < 2; ++w) {
        aclrtMemcpyAsync(dB, bytes, dA, bytes, ACL_MEMCPY_DEVICE_TO_DEVICE, stream);
        aclrtSynchronizeStream(stream);
    }

    std::vector<double> v;
    for (int i = 0; i < iters; ++i) {
        auto t0 = std::chrono::steady_clock::now();
        aclrtMemcpyAsync(dB, bytes, dA, bytes, ACL_MEMCPY_DEVICE_TO_DEVICE, stream);
        ret = aclrtSynchronizeStream(stream);
        auto t1 = std::chrono::steady_clock::now();
        double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        if (ret != ACL_SUCCESS) { printf("copy rc=%d\n", ret); return 1; }
        v.push_back(ms);
        printf("MB %zu iter %d ms %.3f GBps %.1f\n", mb, i, ms, gbps(bytes, ms));
    }
    // also time a read-only-ish probe: copy a 4 MB slab out of a big buffer (L2-resident dst, HBM src)
    double best = v[0]; for (double x : v) if (x < best) best = x;
    printf("BEST MB %zu ms %.3f GBps %.1f\n", mb, best, gbps(bytes, best));

    aclrtFree(dA); aclrtFree(dB);
    aclrtDestroyStream(stream); aclrtDestroyContext(ctx); aclrtResetDevice(0); aclFinalize();
    return 0;
}
