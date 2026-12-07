// =====================================================================
// [v1972-us4-turbo 模拟器驱动]  纯 CPU 语义模拟：不碰真机、不碰待提交包。
//
// 与 build/research/2dtile/drv.cpp 的唯一区别（这是本包专用驱动，原文件冻结不动）：
//   ① `RadiusRunRange<DD, FP16, true>`（**SMALL_US = true**）—— 判题 µs 四格走的正是这个实例；
//      原驱动写的是默认 `SMALL_US = false`，所以常设门禁从来没编到门口快路。
//   ② 多一个 `arm` 模式：**直接**调 `RadiusSmallDirect` / `RadiusSmallDirectSeg` 并按核对 `hit`
//      ⇒ "快路到底有没有被选中"是**每核**可判的，而不是靠 STAT 反推（AGENTS §9 第 20 条：
//      bn=1 的门禁对新分支零覆盖，必须逐核报 ok 计数）。
//   ③ 多一个 `ooff` 参数：把 `out` 基址整体平移 `ooff*8` 字节 ⇒ 覆盖"非 64 B 对齐的 out"
//      （c2/c8 的 `k % 8 != 0` 形态只要求 32 B，见门口 `outOK`）。
//
// 用法: sim <case.txt> <out.txt> <arm 0|1> <bn> [ooff] [qblk]
// 输出：line1 = E，line2/line3 = o0/o1 的 E 个（与 radius_ref 一致，**从 ooff 起读**）。
// stderr: STAT / ST2 / ST3 / ARM（本目录桩的计数器；真机读不到）。
// =====================================================================
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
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

static int g_fail = 0;

// 与 tools/radius_hostsim.py 的 run_kernel 同一套分段：q0 = m*bid/bn（必须与 host 一致）。
// 写守卫按"快路"放开（a0=0, b0=E, a1=0, b1=E）：慢路守卫几何与本次改动无关（两侧 RadiusPut
// 调用点逐字相同），慢路本地不覆盖 —— 见 NOTES §7。
template <int DD, bool FP16>
static void run_one(CaseIn &c, std::vector<int64_t> &out, int64_t bn, int64_t qblk,
                    int64_t ooff, int64_t arm) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    //   ⚠️ `o0` 的 **32 B 对齐是题面合同**（真机 `out` 张量由框架分配，必 32 B 对齐)，法代是 64 B。
    //   本地若直接拿 `std::vector::data()` 当基址，堆基址只有 16 B 对齐 ⇒ 每个进程（ASLR）相位随机，
    //   于是 `RadiusSmallDirect` 的硬闸 `(p0 & 31) != 0 ⇒ decline` 会**随机**触发 ⇒ 同一用例
    //   两次跑一次 hit=20/20 一次 hit=0（踩到过：c7 单独重放全中、整套跑全 MISS）。
    //   修法：按 64 B 抬基址（不是放宽内核闸 —— 那道闸是真机合同的原样表达）。
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 2 * ooff + 8), 424242);
    int64_t *b0 = big.data();
    int64_t *base = b0 + (int64_t)((((uint64_t)64u - ((uint64_t)(uintptr_t)b0 & 63u)) & 63u) / 8u);
    out.assign((size_t)(2 * E), 777);   // 777 = 未写哨兵：抓漏写
    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *o0 = base + PAD + ooff;
    int64_t nb = 0, nh = 0;
    int64_t nqSum = 0;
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
        nqSum += a.q1 - a.q0;
        a.r = c.r;
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        a.ignSame = c.ign;
        a.seg = (a.bx > 1) || (a.by > 1);      // 与 SetTiling 的逐字同式
        a.probe = false;
        a.bhead = false;
        a.qblk = qblk;
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = o0;
        a.o1 = o0 + E;
        ++nb;
#ifdef RADIUS_HAVE_VEC
        if (arm != 0) {
            // 门口快路的**逐核**判据：hit == false 就是"这一核退回了原路" ⇒ 收益归零，必须报错。
            //   分派规则与 radius() 门口的 `tvBx > 1u` 分支逐字同。
            bool hit = (a.bx > 1) ? RadiusSmallDirectSeg<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E)
                                  : RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E);
            if (hit) {
                ++nh;
            } else {
                fprintf(stderr, "ARM MISS bid=%lld q0=%lld q1=%lld\n",
                        (long long)bid, (long long)a.q0, (long long)a.q1);
                ++g_fail;
                RadiusRunRange<DD, FP16, true>(a, a.q0, a.q1, 0, E, 0, E);   // 兜底，仍可与 A 列比
            }
        } else {
            // A 列：SMALL_US = true 的**原路**（判题机上 8/8 Pass 的那条；本地 = 标量链 / 老向量臂）
            RadiusRunRange<DD, FP16, true>(a, a.q0, a.q1, 0, E, 0, E);
        }
#else
        // A 列不定义 RADIUS_HAVE_VEC ⇒ 臂函数根本不存在（这正是"常设门禁编不到快路"的同一件事）
        (void)arm;
        RadiusRunRange<DD, FP16, true>(a, a.q0, a.q1, 0, E, 0, E);
#endif
    }
    if (arm != 0) {
        fprintf(stderr, "ARM bins=%lld hit=%lld nq=%lld\n", (long long)nb, (long long)nh,
                (long long)nqSum);
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (base[t] != 424242 || base[2 * E + 2 * ooff + PAD + t] != 424242) {
            fprintf(stderr, "CANARY 越界写 E=%lld bn=%lld ooff=%lld\n",
                    (long long)E, (long long)bn, (long long)ooff);
            ++g_fail;
            break;
        }
    }
    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = base[PAD + ooff + t]; }
}

int main(int argc, char **argv) {
    if (argc < 5) {
        fprintf(stderr, "usage: %s <case.txt> <out.txt> <arm 0|1> <bn> [ooff] [qblk]\n", argv[0]);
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
    const int64_t arm  = atoll(argv[3]);
    int64_t bn    = atoll(argv[4]);
    int64_t ooff  = (argc > 5) ? atoll(argv[5]) : 0;
    int64_t qblk  = (argc > 6) ? atoll(argv[6]) : 0;
    if (bn < 1) { bn = 1; }
    if (ooff < 0 || ooff > 7) { fprintf(stderr, "ooff 必须在 [0,7]（8 B 元素）\n"); return 2; }

    AscendC::g_n_dc = 0; AscendC::g_n_get = 0; AscendC::g_n_set = 0; AscendC::g_n_vec = 0;
    AscendC::g_n_gath = 0; AscendC::g_n_dcc = 0; AscendC::g_n_sf = 0; AscendC::g_n_wait = 0;
    AscendC::g_n_get_gm = 0; AscendC::g_n_bar = 0;

    std::vector<int64_t> out;
    if (c.D == 3) {
        if (c.fp16) { run_one<3, true>(c, out, bn, qblk, ooff, arm); }
        else        { run_one<3, false>(c, out, bn, qblk, ooff, arm); }
    } else if (c.D == 2) {
        if (c.fp16) { run_one<2, true>(c, out, bn, qblk, ooff, arm); }
        else        { run_one<2, false>(c, out, bn, qblk, ooff, arm); }
    } else {
        fprintf(stderr, "不支持的 D=%lld\n", (long long)c.D);
        return 2;
    }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2 * E) {
        fprintf(stderr, "输出元素数 %lld != 2E %lld\n", (long long)out.size(), (long long)(2 * E));
        return 2;
    }
    fprintf(stderr, "STAT dc=%lld get=%lld set=%lld vec=%lld\n",
            AscendC::g_n_dc, AscendC::g_n_get, AscendC::g_n_set, AscendC::g_n_vec);
    fprintf(stderr, "ST2 gath=%lld dcCalls=%lld sf=%lld wait=%lld bar=%lld getGM=%lld\n",
            AscendC::g_n_gath, AscendC::g_n_dcc, AscendC::g_n_sf, AscendC::g_n_wait,
            AscendC::g_n_bar, AscendC::g_n_get_gm);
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
