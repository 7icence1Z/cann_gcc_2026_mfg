# -*- coding: utf-8 -*-
"""v115 vs v195：**填充掩码**（哪些槽 != (-1,-1)）逐位对拍 + row0 逐位核验。

为什么不用 `radius_hostsim.py --all`：
  `--all` 不带 --seg 时 `a.seg` 不按 bx 置位，所有 `if (a.seg)` 分支变死代码（纪律 8.5）。
本脚本沿用 build/prep192/cmp_builtin.py 的做法：复用 hs.DRIVER 的 CaseIn/run_kernel/用例生成，
但 `__SEG_ASSIGN__` 显式写成 `a.seg = (a.bx > 1);`（= 两个包 op_kernel SetTiling 的 `args_.seg`），
并**自己写 dump()**：不是整串哈希，而是分别吐出
  filled / badrow0 / badmask / hitsgtk / hfull / hmask0 / hmask1 / hrow0 / hrow1
于是"掩码是否逐位相同"与"row0 是否恒等于全局查询号"可以直接判。

所有产物都在 build/why325/tmp/ 下（唯一文件名），不碰 build/radius_io.exe 与 build/cell_diff/case*.txt。
"""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TMP = os.path.join(HERE, 'tmp')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_hostsim as hs  # noqa: E402

K115 = os.path.join(ROOT, 'ops', 'radius', 'v115-suffixlocal', 'op_kernel', 'radius.cpp')
K195 = os.path.join(ROOT, 'ops', 'radius', 'v195-nearestk', 'op_kernel', 'radius.cpp')

DUMP_DECL_FROM = 'static int g_cases = 0;'
DUMP_DECL_TO = ('static int g_cases = 0;\n'
                'static void dump(const CaseIn& c, const char* tag);')

PROLOG = r'''
// ===== why325：掩码级 dump =====
static uint64_t fnv_bytes(uint64_t h, const unsigned char* p, size_t nb) {
    for (size_t t = 0; t < nb; ++t) { h ^= (uint64_t)p[t]; h *= 1099511628211ULL; }
    return h;
}
static uint64_t fnv_i64(uint64_t h, int64_t v) {
    unsigned char b[8];
    for (int t = 0; t < 8; ++t) b[t] = (unsigned char)((uint64_t)v >> (8 * t));
    return fnv_bytes(h, b, 8);
}

// 独立的"窗内命中数"计数（仅用于证明 hits > K 这个分岔入口真的被执行；与 kernel 判据同构）
static int64_t window_hits(const CaseIn& c, int64_t i) {
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;
    int64_t b = 0;
    if (by > 0) {
        int64_t lo = 0, hi = by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (c.py[mid] <= i) { lo = mid; } else { hi = mid - 1; }
        }
        b = lo;
    }
    const bool seg = (bx > 1);
    const int64_t yb = seg ? c.py[b] : 0;
    int64_t xb = 0, xe = c.N;
    if (seg) {
        if (b < bx) { xb = c.px[b]; xe = c.N; }
        else { xb = 0; xe = 0; }
    }
    const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    int64_t h = 0;
    for (int64_t j = xb; j < xe; ++j) {
        float d2 = 0.0f;
        for (int64_t d = 0; d < c.D; ++d) {
            const float a = rd(c, c.xbuf, j, d) - rd(c, c.ybuf, i, d);
            d2 = (d == 0) ? (a * a) : (d2 + a * a);
        }
        if (!(d2 <= r2)) continue;
        if (c.ign && (j - xb) == (i - yb)) continue;
        ++h;
    }
    return h;
}

static void dump(const CaseIn& c, const char* tag) {
    ++g_cases;
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;
    std::string py;
    for (size_t t = 0; t < c.py.size(); ++t) {
        py += std::to_string((long long)c.py[t]);
        py += (t + 1 < c.py.size() ? "," : "");
    }
    if (c.K <= 0 || c.M <= 0) {                 // 与 check() 同样的退化守卫
        printf("R %s D=%lld K=%lld r=%g ign=%d fp16=%d N=%lld M=%lld bx=%lld by=%lld bn=0 E=0 "
               "filled=0 bogus=0 badrow0=0 badmask=0 hitsgtk=0 hfull=0 hmask0=0 hmask1=0 hrow0=0 hrow1=0 py=%s\n",
               tag, (long long)c.D, (long long)c.K, (double)c.r, (int)c.ign, (int)c.fp16,
               (long long)c.N, (long long)c.M, (long long)bx, (long long)by, py.c_str());
        return;
    }
    int64_t hitsgtk = 0;                        // 窗内命中数 > K 的查询个数（分岔入口）
    for (int64_t i = 0; i < c.M; ++i) {
        if (window_hits(c, i) > c.K) ++hitsgtk;
    }
    const int64_t E = c.M * c.K;
    for (int bn : {1, 3, 7, 40}) {
        std::vector<int64_t> o;
        if (c.D == 3) {
            if (c.fp16) run_kernel<3, true>(c, o, bn);
            else        run_kernel<3, false>(c, o, bn);
        } else {
            if (c.fp16) run_kernel<2, true>(c, o, bn);
            else        run_kernel<2, false>(c, o, bn);
        }
        int64_t filled = 0, filled0 = 0, badrow0 = 0, badmask = 0;
        uint64_t hmask0 = 1469598103934665603ULL, hmask1 = 1469598103934665603ULL;
        uint64_t hrow0 = 1469598103934665603ULL, hrow1 = 1469598103934665603ULL;
        uint64_t hfull = 1469598103934665603ULL;
        for (int64_t t = 0; t < 2 * E; ++t) hfull = fnv_i64(hfull, o[(size_t)t]);
        for (int64_t t = 0; t < E; ++t) {
            const int64_t i = t / c.K;
            const bool m0 = (o[(size_t)t] != -1);
            const bool m1 = (o[(size_t)(E + t)] != -1);
            const unsigned char b0 = m0 ? 1 : 0, b1 = m1 ? 1 : 0;
            hmask0 = fnv_bytes(hmask0, &b0, 1);
            hmask1 = fnv_bytes(hmask1, &b1, 1);
            if (m0) ++filled0;
            if (m1) ++filled;
            if (m0 != m1) ++badmask;
            if (m1) {
                hrow1 = fnv_i64(hrow1, o[(size_t)(E + t)]);
                if (o[(size_t)t] != i) ++badrow0;
                hrow0 = fnv_i64(hrow0, o[(size_t)t]);
            }
        }
        printf("R %s D=%lld K=%lld r=%g ign=%d fp16=%d N=%lld M=%lld bx=%lld by=%lld bn=%d E=%lld "
               "filled=%lld bogus=%lld badrow0=%lld badmask=%lld hitsgtk=%lld "
               "hfull=%016llx hmask0=%016llx hmask1=%016llx hrow0=%016llx hrow1=%016llx py=%s\n",
               tag, (long long)c.D, (long long)c.K, (double)c.r, (int)c.ign, (int)c.fp16,
               (long long)c.N, (long long)c.M, (long long)bx, (long long)by, bn,
               (long long)E, (long long)filled, (long long)(filled0 - filled),
               (long long)badrow0, (long long)badmask, (long long)hitsgtk,
               (unsigned long long)hfull, (unsigned long long)hmask0, (unsigned long long)hmask1,
               (unsigned long long)hrow0, (unsigned long long)hrow1, py.c_str());
        // RADIUS_DETAIL=tag1,tag2 : 逐查询吐出掩码串与 row1（取证用；只对点名用例）
        const char* dv = getenv("RADIUS_DETAIL");
        if (dv && strstr(dv, tag)) {
            for (int64_t i = 0; i < c.M; ++i) {
                std::string ms, r1;
                for (int64_t t = 0; t < c.K; ++t) {
                    const int64_t s = i * c.K + t;
                    ms += (o[(size_t)(E + s)] != -1) ? '1' : '0';
                    r1 += std::to_string((long long)o[(size_t)(E + s)]);
                    r1 += (t + 1 < c.K ? "," : "");
                }
                printf("D %s bn=%d i=%lld slot=[%lld,%lld) mask=%s row1=[%s]\n",
                       tag, bn, (long long)i, (long long)(i * c.K), (long long)((i + 1) * c.K),
                       ms.c_str(), r1.c_str());
            }
        }
    }
}

// ---- why325 自定义用例构造 ----
static void case_custom(std::mt19937& rng, std::vector<int64_t> nx, std::vector<int64_t> ny,
                        int64_t D, int64_t K, float r, bool ign, bool fp16, const char* tag) {
    CaseIn c;
    c.D = D; c.K = K; c.r = r; c.ign = ign; c.fp16 = fp16;
    c.B = (int64_t)nx.size();
    c.px.clear(); c.py.clear();
    c.px.push_back(0); c.py.push_back(0);
    for (auto v : nx) c.px.push_back(c.px.back() + v);
    for (auto v : ny) c.py.push_back(c.py.back() + v);
    c.N = c.px.back(); c.M = c.py.back();
    put_xy(c, rng, 1.0);
    dump(c, tag);
}

// 确定性"线"用例：x_j = (j, 0)，y_i = (cx, 0.5) ⇒ d2 = (j-cx)^2 + 0.25，命中数可精确控制。
// 近邻集合关于 cx 对称 ⇒ 最近 K 与扫描序前 K 必然不同（能真正逼出分岔），而掩码必须仍相同。
static void case_line(std::vector<int64_t> nx, std::vector<int64_t> ny, int64_t K, float r,
                      double cx, const char* tag) {
    CaseIn c;
    c.D = 2; c.K = K; c.r = r; c.ign = false; c.fp16 = false;
    c.B = (int64_t)nx.size();
    c.px.clear(); c.py.clear();
    c.px.push_back(0); c.py.push_back(0);
    for (auto v : nx) c.px.push_back(c.px.back() + v);
    for (auto v : ny) c.py.push_back(c.py.back() + v);
    c.N = c.px.back(); c.M = c.py.back();
    c.xbuf.resize((size_t)c.N * 2 * 4);
    c.ybuf.resize((size_t)c.M * 2 * 4);
    float* xf = (float*)c.xbuf.data();
    float* yf = (float*)c.ybuf.data();
    for (int64_t j = 0; j < c.N; ++j) { xf[2 * j] = (float)j; xf[2 * j + 1] = 0.0f; }
    for (int64_t i = 0; i < c.M; ++i) { yf[2 * i] = (float)cx; yf[2 * i + 1] = 0.5f; }
    dump(c, tag);
}
'''

TAIL = r'''
int main() {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    std::mt19937 rng(20261116u);
    {
        CaseIn c;
        c.D = 2; c.K = 2; c.M = 1; c.N = 3; c.B = 1; c.r = 1.5f;
        c.px = {0, 3}; c.py = {0, 1};
        float xf[6] = {0.f, 0.f, 1.f, 0.f, 5.f, 5.f};
        float yf[2] = {0.f, 0.f};
        c.xbuf.assign((uint8_t*)xf, (uint8_t*)xf + sizeof(xf));
        c.ybuf.assign((uint8_t*)yf, (uint8_t*)yf + sizeof(yf));
        dump(c, "sample");
    }
__BLOCK__
    // ---- 7. why325 自定义：(bx,by)=(2,2)/(3,3)，K=4/8/32，r=5 ⇒ 窗内命中 = 窗长 >> K ----
    for (int rep = 0; rep < 2; ++rep) {
        for (int64_t B : {2, 3}) {
            std::vector<int64_t> nx, ny;
            for (int64_t b = 0; b < B; ++b) { nx.push_back(40); ny.push_back(30); }
            for (int64_t D : {2, 3}) {
                for (int64_t K : {4, 8, 32}) {
                    for (bool fp16 : {false, true}) {
                        for (bool ign : {false, true}) {
                            char tag[160];
                            snprintf(tag, sizeof tag, "Cdense-rep%d-B%lld-D%lld-K%lld-f%d-i%d",
                                     rep, (long long)B, (long long)D, (long long)K, (int)fp16, (int)ign);
                            case_custom(rng, nx, ny, D, K, 5.0f, ign, fp16, tag);
                        }
                    }
                }
            }
        }
    }
    // ---- 8. why325 边界：窗小/空批/bx!=by/r=0/K=1/M 极小 ----
    {
        std::vector<int64_t> n1 = {50, 3}, m1 = {40, 4};
        case_custom(rng, n1, m1, 2, 8, 5.0f, false, false, "Cmixed-hitsgtk-then-small");
        case_custom(rng, n1, m1, 2, 4, 5.0f, true, false, "Cmixed-K4-ign");
        std::vector<int64_t> n2 = {60, 2}, m2 = {50, 10};
        case_custom(rng, n2, m2, 2, 32, 5.0f, false, false, "Ctail-small-window-K32");
        std::vector<int64_t> n3 = {20, 0, 20}, m3 = {15, 10, 15};
        case_custom(rng, n3, m3, 2, 8, 5.0f, false, false, "Cempty-xbatch");
        std::vector<int64_t> n4 = {20, 20, 20}, m4 = {10, 0, 20};
        case_custom(rng, n4, m4, 2, 8, 5.0f, false, false, "Cempty-qbatch");
        std::vector<int64_t> n5 = {20, 20, 20}, m5 = {1, 1, 1};
        case_custom(rng, n5, m5, 2, 8, 5.0f, false, false, "Cone-query-per-batch");
        std::vector<int64_t> n6 = {40, 40}, m6 = {30, 30};
        case_custom(rng, n6, m6, 2, 4, 0.0f, false, false, "Cr0");
        case_custom(rng, n6, m6, 2, 1, 5.0f, false, false, "CK1");
        // bx != by
        std::vector<int64_t> p12 = {0, 60}, q12 = {0, 30, 60};
        std::vector<int64_t> p21 = {0, 30, 60}, q21 = {0, 60};
        std::vector<int64_t> p32 = {0, 20, 40, 60}, q32 = {0, 30, 60};
        std::vector<int64_t> p23 = {0, 30, 60}, q23 = {0, 20, 40, 60};
        std::vector<int64_t> p13 = {0, 60}, q13 = {0, 20, 40, 60};
        std::vector<int64_t> p31 = {0, 20, 40, 60}, q31 = {0, 60};
        auto by_sizes = [&](const std::vector<int64_t>& p) {
            std::vector<int64_t> v;
            for (size_t t = 1; t < p.size(); ++t) v.push_back(p[t] - p[t - 1]);
            return v;
        };
        case_custom(rng, by_sizes(p12), by_sizes(q12), 2, 8, 5.0f, false, false, "Cbxb1-byb2");
        case_custom(rng, by_sizes(p21), by_sizes(q21), 2, 8, 5.0f, false, false, "Cbxb2-byb1");
        case_custom(rng, by_sizes(p32), by_sizes(q32), 2, 8, 5.0f, false, false, "Cbxb3-byb2");
        case_custom(rng, by_sizes(p23), by_sizes(q23), 2, 8, 5.0f, false, false, "Cbxb2-byb3");
        case_custom(rng, by_sizes(p13), by_sizes(q13), 2, 8, 5.0f, false, false, "Cbxb1-byb3");
        case_custom(rng, by_sizes(p31), by_sizes(q31), 2, 8, 5.0f, false, false, "Cbxb3-byb1");
    }
    // ---- 9. 确定性"线"用例：d2=(j-cx)^2+0.25 ⇒ 命中数精确可控；对称 ⇒ 最近 K != 扫描序前 K ----
    {
        std::vector<int64_t> nx = {20, 20}, ny = {10, 10};   // bx=by=2, px=[0,20,40], py=[0,10,20]
        // 批0 窗 [0,40) 命中 j∈[15,25] = 11 个；批1 窗 [20,40) 命中 j∈[20,25] = 6 个
        for (int64_t K : {4, 6, 11, 12, 32}) {
            char tag[160];
            snprintf(tag, sizeof tag, "Cline-B2-K%lld-11hits-b0-6hits-b1", (long long)K);
            case_line(nx, ny, K, 6.0f, 20.0, tag);
        }
    }
    printf("TOTAL %d\n", g_cases);
    return 0;
}
'''


def build_main_block():
    src = open(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), encoding='utf-8').read()
    start = src.index('    // ---- 1. 单批随机')
    end = src.index('    printf("\\n%d 用例, %d 处不一致\\n", g_cases, g_fail);')
    block = src[start:end]
    block = block.replace('check(c, ', 'dump(c, ')
    return block


def make_src(kernel):
    driver = hs.DRIVER
    driver = (driver.replace('__G_SEG__', '1')
                    .replace('__G_POLICY__', '16')
                    .replace('__G_CAPR__', '456')
                    .replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);'))
    assert DUMP_DECL_FROM in driver
    driver = driver.replace(DUMP_DECL_FROM, DUMP_DECL_TO, 1)
    cut = driver.index('int main(')
    # 关键：body 里 case_single/case_multi 内部调的是 check()，必须一起改成 dump()，
    # 否则它们只会跑 ref 比对、不会吐 R 行（第一版漏了这句，builtin 只剩直接调 dump 的 boundary 一条）。
    body = driver[:cut].replace('check(c, tag);', 'dump(c, tag);')
    core = hs.extract_core(kernel)
    return (hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + body + PROLOG
            + TAIL.replace('__BLOCK__', build_main_block()))


DETAIL_TAGS = ['Cdense-rep0-B2-D2-K4-f0-i0', 'Cdense-rep0-B3-D2-K8-f0-i0', 'Cline-B2-K4-11hits-b0-6hits-b1']


def run_kernel(kernel, tag):
    srcp = os.path.join(TMP, 'sim_%s.cpp' % tag)
    exe = os.path.join(TMP, 'sim_%s.exe' % tag)
    with open(srcp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(make_src(kernel))
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, srcp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败 [%s]:\n%s' % (tag, (p.stderr or '')[:6000]))
    env = dict(os.environ)
    env['RADIUS_DETAIL'] = ','.join(DETAIL_TAGS)
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    if r.returncode != 0:
        raise SystemExit('运行失败 [%s] rc=%d\n%s' % (tag, r.returncode, (r.stderr or '')[-4000:]))
    lines = r.stdout.splitlines()
    return ([ln for ln in lines if ln.startswith('R ')], [ln for ln in lines if ln.startswith('D ')], srcp)


def parse(lines):
    out = []
    for ln in lines:
        parts = ln.split()
        kv = {'tag': parts[1]}
        for p in parts[2:]:
            k, _, v = p.partition('=')
            kv[k] = v
        out.append(kv)
    return out


def md5f(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def main():
    os.makedirs(TMP, exist_ok=True)
    # 串行：先 115 后 195。本脚本不用固定路径的 radius_io.exe / cell_diff/case*.txt，
    # 且所有中间文件都带唯一名字，因此不会与别的进程串味（纪律 8.3）。
    a_raw, a_det, src_a = run_kernel(K115, 'v115')
    b_raw, b_det, src_b = run_kernel(K195, 'v195')
    for name, raw in (('v115', a_raw), ('v195', b_raw)):
        with open(os.path.join(TMP, 'dump_%s.txt' % name), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(raw) + '\n')
    for name, det in (('v115', a_det), ('v195', b_det)):
        with open(os.path.join(TMP, 'detail_%s.txt' % name), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(det) + '\n')
    da, db = parse(a_raw), parse(b_raw)
    print('kernel md5: v115=%s  v195=%s' % (md5f(K115), md5f(K195)))
    print('sim src md5: %s / %s' % (md5f(src_a), md5f(src_b)))
    assert len(da) == len(db), '用例行数不一致 %d vs %d' % (len(da), len(db))
    META = ('tag', 'D', 'K', 'r', 'ign', 'fp16', 'N', 'M', 'bx', 'by', 'bn', 'E', 'hitsgtk')
    for i in range(len(da)):
        for f in META:
            assert da[i][f] == db[i][f], '第 %d 行元数据不一致 %s: %r vs %r' % (i, f, da[i][f], db[i][f])

    n = len(da)
    identical = sum(1 for i in range(n) if da[i]['hfull'] == db[i]['hfull'])
    mask_eq = sum(1 for i in range(n) if da[i]['hmask1'] == db[i]['hmask1'])
    mask0_eq = sum(1 for i in range(n) if da[i]['hmask0'] == db[i]['hmask0'])
    row0_eq = sum(1 for i in range(n) if da[i]['hrow0'] == db[i]['hrow0'])
    badrow0_a = sum(int(x['badrow0']) for x in da)
    badrow0_b = sum(int(x['badrow0']) for x in db)
    badmask_a = sum(int(x['badmask']) for x in da)
    badmask_b = sum(int(x['badmask']) for x in db)
    differ = [i for i in range(n) if da[i]['hmask1'] != db[i]['hmask1']]
    print('(用例,bn) 行对总数: %d' % n)
    print('填充掩码完全相同(hmask1): %d / %d ; hmask0: %d / %d' % (mask_eq, n, mask0_eq, n))
    print('row0(仅填充槽) 逐位相同: %d / %d ; badrow0: v115=%d v195=%d ; badmask: v115=%d v195=%d'
          % (row0_eq, n, badrow0_a, badrow0_b, badmask_a, badmask_b))
    print('整串输出完全相同(hfull): %d / %d' % (identical, n))
    if differ:
        print('!! 掩码不同的行:')
        for i in differ:
            print('   %s bn=%s' % (da[i]['tag'], da[i]['bn']))

    def group(pred):
        return [i for i in range(n) if pred(da[i])]
    g1 = group(lambda x: int(x['by']) == 1)
    gN = group(lambda x: int(x['by']) > 1)
    print('\nby==1 : %d 行 ; hfull 相同 %d ; 掩码相同 %d'
          % (len(g1), sum(1 for i in g1 if da[i]['hfull'] == db[i]['hfull']),
             sum(1 for i in g1 if da[i]['hmask1'] == db[i]['hmask1'])))
    print('by>1  : %d 行 ; hfull 相同 %d ; 掩码相同 %d ; hrow1 不同 %d'
          % (len(gN), sum(1 for i in gN if da[i]['hfull'] == db[i]['hfull']),
             sum(1 for i in gN if da[i]['hmask1'] == db[i]['hmask1']),
             sum(1 for i in gN if da[i]['hrow1'] != db[i]['hrow1'])))
    # by>1 的交叉表：hitsgtk==0 ⇒ 两包必然逐位相同（最近K == 扫描序前K）；hitsgtk>0 才可能只差 row1
    for lab, sel in (('hitsgtk==0', lambda i: int(da[i]['hitsgtk']) == 0),
                     ('hitsgtk>0', lambda i: int(da[i]['hitsgtk']) > 0)):
        g = [i for i in gN if sel(i)]
        print('  by>1 & %s : %d 行 ; hfull 相同 %d ; 掩码相同 %d ; hrow1 不同 %d'
              % (lab, len(g), sum(1 for i in g if da[i]['hfull'] == db[i]['hfull']),
                 sum(1 for i in g if da[i]['hmask1'] == db[i]['hmask1']),
                 sum(1 for i in g if da[i]['hrow1'] != db[i]['hrow1'])))
    trig = [i for i in range(n) if int(da[i]['hitsgtk']) > 0 and int(da[i]['bn']) != 0]
    print('全表 hitsgtk>0 的行: %d ; 其中 hrow1 不同 %d ; 掩码不同 %d'
          % (len(trig), sum(1 for i in trig if da[i]['hrow1'] != db[i]['hrow1']),
             sum(1 for i in trig if da[i]['hmask1'] != db[i]['hmask1'])))
    # 用例集来源拆分 + by>1 的 (bx,by,K) 覆盖
    builtin_tags = {'sample', 'boundary', 'single', 'multi', 'M=0', 'K=0', 'N=0', 'N=0-fp16',
                    'M=1', 'ignore-and-self', 'self-hit', 'big', 'r=1e30', 'r=1e30-fp16'}
    gi = [i for i in range(n) if da[i]['tag'] in builtin_tags]
    gc = [i for i in range(n) if da[i]['tag'] not in builtin_tags]
    print('\n内置 519 集子集(含 sample/boundary): %d 行 (用例 %d 条) ; 掩码相同 %d'
          % (len(gi), len(set(da[i]['tag'] for i in gi)),
             sum(1 for i in gi if da[i]['hmask1'] == db[i]['hmask1'])))
    print('自定义用例: %d 行 (用例 %d 条) ; 掩码相同 %d'
          % (len(gc), len(set(da[i]['tag'] for i in gc)),
             sum(1 for i in gc if da[i]['hmask1'] == db[i]['hmask1'])))
    cell = {}
    for i in gN:
        key = (int(da[i]['bx']), int(da[i]['by']), int(da[i]['K']))
        cell[key] = cell.get(key, 0) + 1
    print('by>1 的 (bx,by,K) 行数（自定义 + 内置多批）:')
    for k in sorted(cell):
        print('   (bx=%d,by=%d,K=%d): %d 行' % (k[0], k[1], k[2], cell[k]))
    # 逐位相同/不同 是否只落在 row1：hrow0 恒同 + 掩码恒同 ⇒ 差异只可能在 row1 的值上
    bad = [i for i in trig if da[i]['hmask1'] != db[i]['hmask1']]
    print('\n结论: 掩码不同行数=%d ; badrow0(v195)=%d ; badrow0(v115)=%d' % (len(bad), badrow0_b, badrow0_a))
    return 0 if (len(bad) == 0 and badrow0_b == 0 and badrow0_a == 0) else 1


if __name__ == '__main__':
    sys.exit(main())
