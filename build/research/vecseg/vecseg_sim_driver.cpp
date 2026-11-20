// =====================================================================
// [vecseg 模拟器驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
// 同一个二进制里同时装两列：
//   K 列 = **出厂标量实现**（从 ops/radius/v325-multiplex/op_kernel/radius.cpp
//          原样抽出的 [CORE-BEGIN]..[CORE-END]，一个字符都没改）
//   V 列 = 本目录的骨架 vecseg_core.h（走 build/vec_shim.h 的向量桩）
// 两列喂同一个用例文件、同一套 RadiusCoreArgs，落两个输出文件后逐元素比对。
//
// 用法: sim <case.txt> <out.txt> <mode> [bn]
//   mode  0 = K 列, bhead=0 probe=0   (v307/v314/v324 的 suffix+wrap)
//         1 = K 列, bhead=1 probe=0   (v323/v325 门内的 B ++ A ++ B ++ C)
//         2 = K 列, bhead=0 probe=1   (v313 三区)
//         3 = V 列 MODE_BHEAD
//         4 = V 列 MODE_WRAP
//         5 = V 列 MODE_PROBE
//         6 = V 列 MODE_BHEAD_NODUP（非出厂，只用于单变量实验）
// 输出格式与 tools/radius_ref.py / tools/radius_hostsim.py 一致：
//   line1 = E，line2 = row0 的 E 个，line3 = row1 的 E 个。
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

// 向量桩要先于 CORE 段：CORE 只含标量逻辑，但骨架要用 AscendC 的名字。
#include "vec_shim.h"
using namespace AscendC;

// ---- 用例容器（只保留本模拟器需要的字段）----
struct CaseIn {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static std::string io_tok(FILE *f) {
    std::string s;
    int ch;
    while ((ch = fgetc(f)) != EOF && (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {}
    while (ch != EOF && !(ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n')) {
        s.push_back((char)ch);
        ch = fgetc(f);
    }
    return s;
}

static std::vector<uint8_t> io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size() / 2, 0);
    for (size_t i = 0; i < v.size(); ++i) {
        unsigned x = 0;
        sscanf(h.c_str() + 2 * i, "%2x", &x);
        v[i] = (uint8_t)x;
    }
    return v;
}

static int g_fail = 0;

// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn（必须与 host 一致）
template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t mode) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = big.data() + PAD;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M;
        a.k = c.K;
        a.bx = (int64_t)c.px.size() - 1;
        a.by = (int64_t)c.py.size() - 1;
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) { continue; }
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (a.bx > 1) || (a.by > 1);      // v317/v325 的 SetTiling 门控
        a.probe = (mode == 2);
        a.bhead = (mode == 1);
        a.qblk = 0;                            // 老路：逐查询扫描（v324 行为）
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
        if (mode <= 2) {
            RadiusRunRange<DD, FP16>(a);
        } else {
            const int64_t vm = (mode == 3) ? segvec::MODE_BHEAD
                             : (mode == 4) ? segvec::MODE_WRAP
                             : (mode == 5) ? segvec::MODE_PROBE
                                           : segvec::MODE_BHEAD_NODUP;
            const bool ok = segvec::RadiusVecGateSeg<DD, FP16>(
                a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL, vm);
            if (!ok) {
                fprintf(stderr, "V 列拒绝处理（应回退标量）：N=%lld mode=%lld\n",
                        (long long)c.N, (long long)mode);
                ++g_fail;
            }
        }
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <mode> [bn]\n", argv[0]);
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        fprintf(stderr, "打不开用例文件: %s\n", argv[1]);
        return 2;
    }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) {
        std::string tok = io_tok(f);
        if (tok.empty()) {
            fprintf(stderr, "用例文件在第 %d 个 token 处截断\n", i + 1);
            fclose(f);
            return 2;
        }
        t.push_back(tok);
    }
    CaseIn c;
    c.N = atoll(t[0].c_str());
    c.M = atoll(t[1].c_str());
    c.D = atoll(t[2].c_str());
    c.K = atoll(t[3].c_str());
    c.ign = (atoll(t[4].c_str()) != 0);
    c.fp16 = (t[5] == "f16");
    c.r = (float)strtod(t[6].c_str(), nullptr);
    const int64_t bx = atoll(t[7].c_str());
    const int64_t by = atoll(t[8].c_str());
    c.px.resize((size_t)bx + 1);
    for (int64_t i = 0; i <= bx; ++i) { c.px[(size_t)i] = atoll(io_tok(f).c_str()); }
    c.py.resize((size_t)by + 1);
    for (int64_t i = 0; i <= by; ++i) { c.py[(size_t)i] = atoll(io_tok(f).c_str()); }
    c.xbuf = io_unhex(io_tok(f));
    c.ybuf = io_unhex(io_tok(f));
    fclose(f);

    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz ||
        (int64_t)c.ybuf.size() != c.M * c.D * isz) {
        fprintf(stderr, "x/y 字节数不匹配 N*D*isz\n");
        return 2;
    }
    const int64_t mode = atoll(argv[3]);
    int64_t bn = (argc > 4) ? atoll(argv[4]) : 1;
    if (bn < 1) { bn = 1; }

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, mode); }
        else        { run_one<3, false>(c, out, bn, mode); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, mode); }
        else        { run_one<2, false>(c, out, bn, mode); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    FILE *o = fopen(argv[2], "wb");
    if (!o) {
        fprintf(stderr, "打不开输出文件: %s\n", argv[2]);
        return 2;
    }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)i]); }
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) { fprintf(o, "%lld ", (long long)out[(size_t)(E + i)]); }
    fprintf(o, "\n");
    fclose(o);
    return (g_fail == 0) ? 0 : 1;
}
