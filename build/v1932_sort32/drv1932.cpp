// =====================================================================
// [2dtile 模拟器驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 同一个二进制里只装**一列**；两列分别编译（ab2dt.py 负责拼 TU）：
//   col 0 = 基线列：ops/radius/v325-multiplex 的 [CORE-BEGIN]..[CORE-END] 原样，
//           **不给** RADIUS_HAVE_VEC ⇒ 走 v325 出厂路径（逐查询标量扫描，qblk=0）
//   col 1 = 新列  ：ops/radius/v331-2dtile-fp32 的 [CORE-BEGIN]..[CORE-END] 原样，
//           **给** #define RADIUS_HAVE_VEC 1 ⇒ !seg && n>=256 && k>0 时走本发的二维分块向量路径
// 两列喂同一个用例文件、同一套 RadiusCoreArgs，落两个输出文件后逐字节比对。
//
// 用法: sim <case.txt> <out.txt> <col 0|1> [bn] [qblk] [probe] [bhead]
// 输出格式：line1 = E，line2 = row0 的 E 个，line3 = row1 的 E 个（与 radius_ref/hostsim 一致）。
// stderr:  GATE ... / STAT ...（本目录桩的计数器，证明分块生效；真机读不到）
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <malloc.h>
#include <string>
#include <vector>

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

// [v1932] 32 B 对齐的 int64 缓冲（本地镜像真机）：真机输出张量 512 B 对齐，
//   而 std::vector 的堆块只有 16 B 对齐 ⇒ 手臂的「写基址 32 B 对齐」闸（G14，真机红线）
//   会按堆地址随机过/拒（实测 argc 少一个字符就翻脸）。这里让本地镜像也对齐，
//   否则那道闸在本地**不可判**。E 是 kk 的倍数、kk%4==0 ⇒ o1 = o0 + E 仍是 32 B 倍数。
template <class T, size_t A>
struct V1932AlignedAlloc {
    typedef T value_type;
    template <class U> struct rebind { typedef V1932AlignedAlloc<U, A> other; };
    V1932AlignedAlloc() {}
    template <class U> V1932AlignedAlloc(const V1932AlignedAlloc<U, A> &) {}
    T *allocate(size_t cnt) {
        size_t bytes = cnt * sizeof(T);
        void *q = _aligned_malloc(bytes ? bytes : A, A);
        if (!q) { throw std::bad_alloc(); }
        return reinterpret_cast<T *>(q);
    }
    void deallocate(T *q, size_t) { _aligned_free(q); }
    template <class U> bool operator==(const V1932AlignedAlloc<U, A> &) const { return true; }
    template <class U> bool operator!=(const V1932AlignedAlloc<U, A> &) const { return false; }
};
typedef std::vector<int64_t, V1932AlignedAlloc<int64_t, 64> > OutVec;
static int g_fail = 0;
// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn（必须与 host 一致）。
// 写守卫按"快路"放开（a0=0,b0=E,a1=0,b1=E）：慢路的守卫几何与本次改动无关（两侧 RadiusPut
// 调用点逐字相同），慢路本地不覆盖 —— 见 NOTES §7。
template <int DD, bool FP16>
static void run_one(CaseIn &c, OutVec &out, int64_t bn, int64_t qblk,
                    int64_t probe, int64_t bhead) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    OutVec big((size_t)(2 * E + 2 * PAD), 424242);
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
        a.probe = (probe != 0);
        a.bhead = (bhead != 0);
        a.qblk = qblk;                         // host 下发的分块宽度（0 = 逐查询扫描）
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
        // [v1932] 逐块插桩：本臂每查询必调一次 Sort32(repeatTimes=4)，另有 1 次布局标定
        //   Sort32(repeatTimes=1) ⇒ 口径 = Δsort32 − Δs32cal = 本块**真进入新臂**的查询数。
        const long long b32 = g_n_sort32 - g_n_sort32_cal;
        RadiusRunRange<DD, FP16>(a);
        fprintf(stderr, "BLK bid=%lld q0=%lld q1=%lld nq_ok=%lld\n",
                (long long)bid, (long long)a.q0, (long long)a.q1,
                g_n_sort32 - g_n_sort32_cal - b32);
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
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <col 0|1> [bn] [qblk] [probe] [bhead]\n", argv[0]);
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
    const int64_t col  = atoll(argv[3]);
    int64_t bn    = (argc > 4) ? atoll(argv[4]) : 1;
    int64_t qblk  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t probe = (argc > 6) ? atoll(argv[6]) : 0;
    int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;
    if (bn < 1) { bn = 1; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;
    g_n_sort32 = 0; g_n_sort32_cal = 0; g_n_mrgsort = 0; g_viol = 0;
    AscendC::g_wrm_calls[0] = AscendC::g_wrm_calls[1] = 0;
    AscendC::g_wrm_pos[0] = AscendC::g_wrm_pos[1] = 0;

    OutVec out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, qblk, probe, bhead); }
        else        { run_one<3, false>(c, out, bn, qblk, probe, bhead); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, qblk, probe, bhead); }
        else        { run_one<2, false>(c, out, bn, qblk, probe, bhead); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    // 门控统计打到 stderr（ab2dt.py 汇总）：col0 = 计数形态、col1 = 位型数组形态
    fprintf(stderr, "GATE A_calls=%ld A_pos=%ld A_nan=%ld B_calls=%ld B_pos=%ld B_nan=%ld\n",
            AscendC::g_wrm_calls[0], AscendC::g_wrm_pos[0], AscendC::g_wrm_nan[0],
            AscendC::g_wrm_calls[1], AscendC::g_wrm_pos[1], AscendC::g_wrm_nan[1]);
    // [2dtile] 结构性工作量：dc = GM->UB 元素数、get/set = 标量 UB 读写次数、vec = 向量指令条数
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec);
    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld wrmCalls=%ld\n",
            AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait,
            AscendC::g_n_bar, AscendC::g_n_get_gm,
            AscendC::g_wrm_inv[0] + AscendC::g_wrm_inv[1]);
    fprintf(stderr, "ST4 sort32=%lld s32cal=%lld mrgsort=%lld viol=%lld\n",
            (long long)g_n_sort32, (long long)g_n_sort32_cal,
            (long long)g_n_mrgsort, (long long)g_viol);
    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\n",
            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);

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
