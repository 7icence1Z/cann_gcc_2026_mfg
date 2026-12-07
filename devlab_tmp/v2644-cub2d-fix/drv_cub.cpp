// =====================================================================
// [v2644] 本地探针驱动：**只**跑 RadiusCellUB2D<2,false>，逐块报"返回真/假 + 写了几行"，
//          并与暴力参考逐 token 对拍。目的：定位 bn=48 上的正确性根因。
//          本文件只在本地模拟器里编，不进提交包。
// 用法: drv <case.txt> <bn> [-v]
//   输出: 每块一行  bid q0 q1 ret rows bad
//         + 汇总行     SUM blocks=.. ran=.. rows=../.. bad=.. firstbad=..
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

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

struct CaseIn {
    int64_t N = 0, M = 0, D = 2, K = 0;
    float r = 0.0f;
    bool ign = false;
    std::vector<uint8_t> xbuf, ybuf;
    std::vector<float> xf, yf;
};

static void brute(const CaseIn &c, std::vector<int64_t> &o) {
    const int64_t E = c.M * c.K;
    o.assign((size_t)(2 * E), -1);
    const float r2 = c.r * c.r;
    for (int64_t i = 0; i < c.M; ++i) {
        int64_t slot = 0;
        const float y0 = c.yf[(size_t)(i * 2)], y1 = c.yf[(size_t)(i * 2 + 1)];
        for (int64_t j = 0; j < c.N && slot < c.K; ++j) {
            if (c.ign && j == i) { continue; }
            const float dx = c.xf[(size_t)(j * 2)] - y0;
            const float dy = c.xf[(size_t)(j * 2 + 1)] - y1;
            if (dx * dx + dy * dy <= r2) {
                o[(size_t)(i * c.K + slot)] = i;
                o[(size_t)(E + i * c.K + slot)] = j;
                ++slot;
            }
        }
    }
}

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "usage: %s <case.txt> <bn> [-v]\n", argv[0]);
        return 2;
    }
    const bool verb = (argc > 3 && strcmp(argv[3], "-v") == 0);
    // mode: "cell" = 只调 RadiusCellUB2D；"range" = 调 RadiusRunRange<2,false,false,true>
    //       （= 判题机 USE_CSR=1 时 Process 走的整条路，含 CSR 闸与回退臂）
    const char *mode = (argc > 4) ? argv[4] : "cell";
    FILE *f = fopen(argv[1], "rb");
    if (!f) { fprintf(stderr, "no case\n"); return 2; }
    std::vector<std::string> t;
    for (int i = 0; i < 9; ++i) { t.push_back(io_tok(f)); }
    CaseIn c;
    c.N = atoll(t[0].c_str());
    c.M = atoll(t[1].c_str());
    c.D = atoll(t[2].c_str());
    c.K = atoll(t[3].c_str());
    c.ign = (atoll(t[4].c_str()) != 0);
    const bool fp16 = (t[5] == "f16");
    c.r = (float)strtod(t[6].c_str(), nullptr);
    const int64_t bx = atoll(t[7].c_str());
    const int64_t by = atoll(t[8].c_str());
    for (int64_t i = 0; i <= bx; ++i) { (void)io_tok(f); }
    for (int64_t i = 0; i <= by; ++i) { (void)io_tok(f); }
    c.xbuf = io_unhex(io_tok(f));
    c.ybuf = io_unhex(io_tok(f));
    fclose(f);
    const int64_t isz = fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N * c.D * isz) { fprintf(stderr, "x size\n"); return 2; }
    if ((int64_t)c.ybuf.size() != c.M * c.D * isz) { fprintf(stderr, "y size\n"); return 2; }
    c.xf.resize((size_t)(c.N * c.D));
    c.yf.resize((size_t)(c.M * c.D));
    memcpy(c.xf.data(), c.xbuf.data(), c.xbuf.size());
    memcpy(c.yf.data(), c.ybuf.data(), c.ybuf.size());
    if (c.D != 2 || fp16) { fprintf(stderr, "only D=2 fp32 supported\n"); return 2; }

    const int64_t bn = atoll(argv[2]);
    const int64_t E = c.M * c.K;
    std::vector<int64_t> ref;
    brute(c, ref);
    std::vector<int64_t> out((size_t)(2 * E), 777);
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.yf.data());
    __gm__ int64_t *o0 = out.data();
    __gm__ int64_t *o1 = out.data() + E;

    int64_t ran = 0, rows = 0;
    std::string detail;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M;
        a.k = c.K;
        a.bx = 1;
        a.by = 1;
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = false;
        a.probe = false;
        a.bhead = false;
        a.qblk = 0;
        a.x = xp;
        a.y = yp;
        a.px = nullptr;
        a.py = nullptr;
        a.o0 = o0;
        a.o1 = o1;
        a.bn = bn;
        a.bid = bid;
        if (a.q0 >= a.q1) { continue; }
        bool ret = false;
        if (mode[0] == 'p') {
            // 逐字复刻 Process() 的 off==0 分支（L6445-6458 + L6537）
            const int64_t e = c.M * c.K;
            RadiusSeg s0;
            RadiusSeg s1;
            s0.q0 = a.q0; s0.q1 = a.q1; s0.a0 = 0; s0.b0 = e; s0.a1 = 0; s0.b1 = e;
            s1.q0 = 0; s1.q1 = 0; s1.a0 = 0; s1.b0 = 0; s1.a1 = 0; s1.b1 = 0;
            RadiusRunSegs<2, false, false, true>(a, s0, s1);
            ret = true;
        } else if (mode[0] == 'r') {
            RadiusRunRange<2, false, false, true>(a, a.q0, a.q1, 0, c.M * c.K, 0, c.M * c.K);
            ret = true;
        } else {
            ret = RadiusCellUB2D<2, false>(a);
        }
        int64_t nr = 0, nbad = 0, firstbad = -1;
        for (int64_t i = a.q0; i < a.q1; ++i) {
            bool wrote = (out[(size_t)(i * c.K)] != 777);
            if (wrote) { ++nr; }
            bool bad = false;
            for (int64_t s = 0; s < c.K; ++s) {
                if (out[(size_t)(i * c.K + s)] != ref[(size_t)(i * c.K + s)] ||
                    out[(size_t)(E + i * c.K + s)] != ref[(size_t)(E + i * c.K + s)]) {
                    bad = true;
                    if (firstbad < 0) { firstbad = i; }
                    break;
                }
            }
            if (bad) { ++nbad; }
        }
        rows += nr;
        if (ret) { ++ran; }
        printf("B %3lld q=[%lld,%lld) ret=%d rows=%lld bad=%lld fbad=%lld\n",
               (long long)bid, (long long)a.q0, (long long)a.q1, (int)ret,
               (long long)nr, (long long)nbad, (long long)firstbad);
        if (verb && nbad > 0 && detail.size() < 600) {
            char buf[512];
            const int64_t i = firstbad;
            int64_t s = 0;
            while (s < c.K && out[(size_t)(i * c.K + s)] == ref[(size_t)(i * c.K + s)] &&
                   out[(size_t)(E + i * c.K + s)] == ref[(size_t)(E + i * c.K + s)]) { ++s; }
            snprintf(buf, sizeof(buf),
                     "D row=%lld slot=%lld got=(%lld,%lld) want=(%lld,%lld)\n",
                     (long long)i, (long long)s,
                     (long long)out[(size_t)(i * c.K + s)], (long long)out[(size_t)(E + i * c.K + s)],
                     (long long)ref[(size_t)(i * c.K + s)], (long long)ref[(size_t)(E + i * c.K + s)]);
            detail += buf;
        }
    }
    int64_t bad = 0, unwr = 0;
    for (int64_t i = 0; i < E; ++i) {
        if (out[(size_t)i] != ref[(size_t)i] || out[(size_t)(E + i)] != ref[(size_t)(E + i)]) { ++bad; }
    }
    for (int64_t r = 0; r < c.M; ++r) { if (out[(size_t)(r * c.K)] == 777) { ++unwr; } }
    printf("CHK out[0]=%lld ref[0]=%lld out[E]=%lld ref[E]=%lld\n",
           (long long)out[0], (long long)ref[0], (long long)out[(size_t)E], (long long)ref[(size_t)E]);
    printf("SUM bn=%lld blocks=%lld ran=%lld rows=%lld/%lld badslots=%lld/%lld unwritten_rows=%lld\n",
           (long long)bn, (long long)bn, (long long)ran, (long long)rows,
           (long long)c.M, (long long)bad, (long long)(2 * E), (long long)unwr);
    if (!detail.empty()) { printf("%s", detail.c_str()); }
    return 0;
}
