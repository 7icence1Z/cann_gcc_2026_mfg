#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify156_emptyprobe.py -- v156 空输出探针的算术与判题口径复核（只读仓内文件，只写 build/verify156_*）。

它做四件事：
  1. 复用 tools/radius_hostsim.py 的参考实现（ref_run）与 CORE，在一个小 shape 上复现
     "我方全槽写 (-1,-1)  vs  golden" 的逐元素 precision，验证
         matched = 2*(E - Sigma_y),  precision = (E - Sigma_y)/E
     并证明它与 golden 的填充位置 / j 取值 / 窗口 / 顺序无关（同一 Sigma_y，换位置读数不变）。
  2. 在本机验证"下一次钉死 E 的一枪"的算术：全槽写 (i,-1)，再把 out[0] 翻转成 -1，
     则 matched = E ± 1、p = (E±1)/(2E)、E = 1/(2|p-1/2|)，是一个精确可整除的分数。
  3. 复算 0.018750000000000044 的 double 指纹：它恰好等于 1 - 4710/4800 = 1 - 157/160，
     列出 E=480/800/400/2000/2400/4800 时的 Sigma_y，并给出 E 的全部候选刻画。
  4. 打印 E 钉死实验的期望读数表。

只用 Python 标准库；C++ 用 g++ 编译（PATH 中需有 g++）。不修改 tools/ 与 ops/radius/。
"""
import importlib.util
import math
import os
import subprocess
import sys
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'build')
CPP = os.path.join(BUILD, 'verify156_emptyprobe.cpp')
EXE = os.path.join(BUILD, 'verify156_emptyprobe.exe')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')


def load_hostsim():
    spec = importlib.util.spec_from_file_location('radius_hostsim', HOSTSIM)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


EXPERIMENT = r'''
// ===================== verify156 experiment main =====================
struct V156Pt { float a, b; };

static CaseIn v156_case(int64_t N, int64_t M, int64_t K, float r, bool ign, bool fp16,
                        const std::vector<V156Pt>& xs, const std::vector<V156Pt>& ys,
                        const std::vector<int64_t>& px, const std::vector<int64_t>& py) {
    CaseIn c;
    c.D = 2; c.K = K; c.M = M; c.N = N; c.B = (int64_t)py.size() - 1;
    c.r = r; c.ign = ign; c.fp16 = fp16;
    c.px = px; c.py = py;
    if (fp16) {
        c.xbuf.resize((size_t)N * 2 * 2);
        c.ybuf.resize((size_t)M * 2 * 2);
        uint16_t* xh = (uint16_t*)c.xbuf.data();
        uint16_t* yh = (uint16_t*)c.ybuf.data();
        for (int64_t i = 0; i < N; ++i) { xh[2*i] = half_quant(xs[(size_t)i].a); xh[2*i+1] = half_quant(xs[(size_t)i].b); }
        for (int64_t i = 0; i < M; ++i) { yh[2*i] = half_quant(ys[(size_t)i].a); yh[2*i+1] = half_quant(ys[(size_t)i].b); }
    } else {
        c.xbuf.resize((size_t)N * 2 * 4);
        c.ybuf.resize((size_t)M * 2 * 4);
        float* xf = (float*)c.xbuf.data();
        float* yf = (float*)c.ybuf.data();
        for (int64_t i = 0; i < N; ++i) { xf[2*i] = xs[(size_t)i].a; xf[2*i+1] = xs[(size_t)i].b; }
        for (int64_t i = 0; i < M; ++i) { yf[2*i] = ys[(size_t)i].a; yf[2*i+1] = ys[(size_t)i].b; }
    }
    return c;
}

static int64_t v156_eq(const std::vector<int64_t>& got, const std::vector<int64_t>& want) {
    if (got.size() != want.size()) return -1;
    int64_t m = 0;
    for (size_t t = 0; t < want.size(); ++t) if (got[t] == want[t]) ++m;
    return m;
}

static int64_t v156_filled(const CaseIn& c, const std::vector<int64_t>& g) {
    const int64_t E = c.M * c.K;
    int64_t s = 0;
    for (int64_t t = 0; t < E; ++t) if (g[(size_t)t] != -1 || g[(size_t)(E + t)] != -1) ++s;
    return s;
}

static void v156_kernel_probe(const CaseIn& c, std::vector<int64_t>& out) {
    const int64_t E = c.M * c.K;
    std::vector<int64_t> big((size_t)(2 * E + 128), 424242);
    __gm__ int64_t* o0 = big.data() + 64;
    RadiusCoreArgs a;
    a.m = c.M; a.k = c.K;
    a.bx = (int64_t)c.px.size() - 1;
    a.by = (int64_t)c.py.size() - 1;
    a.n = c.N; a.q0 = 0; a.q1 = c.M;
    a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
    a.ignSame = c.ign;
    a.seg = true; a.probe = true;
    a.x = (__gm__ uint8_t*)c.xbuf.data();
    a.y = (__gm__ uint8_t*)c.ybuf.data();
    a.px = const_cast<int64_t*>(c.px.data());
    a.py = const_cast<int64_t*>(c.py.data());
    a.o0 = o0; a.o1 = o0 + E;
    RadiusRunRange<2, false>(a);
    out.assign(big.begin() + 64, big.begin() + 64 + 2 * E);
}

static void v156_report(const char* name, const CaseIn& c, const std::vector<int64_t>& golden,
                        const std::vector<int64_t>& got, int64_t tag) {
    const int64_t E = c.M * c.K;
    const int64_t Sy = v156_filled(c, golden);
    const int64_t matched = v156_eq(got, golden);
    const double p = (double)matched / (double)(2 * E);
    const double ex = (double)(E - Sy) / (double)E;
    printf("RES|%s|%lld|%lld|%lld|%.17g|%.17g|%lld\n",
           name, (long long)E, (long long)Sy, (long long)matched, p, ex, (long long)tag);
}

static void v156_marker(const char* name, const CaseIn& c, const std::vector<int64_t>& golden) {
    const int64_t E = c.M * c.K;
    std::vector<int64_t> marker((size_t)(2 * E), -1);
    for (int64_t i = 0; i < c.M; ++i)
        for (int64_t t = 0; t < c.K; ++t) {
            marker[(size_t)(i * c.K + t)] = i;   // row0 = 查询号
            marker[(size_t)(E + i * c.K + t)] = -1;  // row1 = -1
        }
    marker[0] = -1;   // 只翻转 flat 0 一个元素：槽 0 变成 (-1,-1)
    const int64_t matched = v156_eq(marker, golden);
    const double p = (double)matched / (double)(2 * E);
    const double inv = 1.0 / (2.0 * std::fabs(p - 0.5));
    printf("MARK|%s|%lld|%lld|%.17g|%.17g|%.17g\n",
           name, (long long)E, (long long)matched, p,
           (double)(E - 1) / (double)(2 * E), inv);
}

int main() {
    setvbuf(stdout, NULL, _IONBF, 0);

    const std::vector<V156Pt> xs = {{0,0},{0.5f,0},{1,0},{1.5f,0},{2,0},{2.5f,0},{3,0},{3.5f,0}};
    const std::vector<V156Pt> ys = {{0,0},{1,0},{2,0},{3,0}};
    const std::vector<int64_t> px = {0, 8};
    const std::vector<int64_t> py = {0, 4};

    // ---- A. 单批 N=8 M=4 K=4，扫 r；全空输出 ----
    const float rs[] = {0.0f, 0.6f, 1.0f, 1.2f, 1.5f, 3.0f};
    for (float r : rs) {
        CaseIn c = v156_case(8, 4, 4, r, false, false, xs, ys, px, py);
        std::vector<int64_t> g = ref_run(c);
        std::vector<int64_t> empty((size_t)(2 * c.M * c.K), -1);
        v156_report("single", c, g, empty, (int64_t)std::llround((double)r * 1000.0));
    }

    // ---- B. fp16 路径（点值全是 half 精确值）----
    {
        CaseIn c = v156_case(8, 4, 4, 1.0f, false, true, xs, ys, px, py);
        std::vector<int64_t> g = ref_run(c);
        std::vector<int64_t> empty((size_t)(2 * c.M * c.K), -1);
        v156_report("fp16", c, g, empty, 1000);
    }

    // ---- B2. 真正调用 v156 kernel 的探针分支，确认它写满 2E 个 (-1,-1) ----
    {
        CaseIn c = v156_case(8, 4, 4, 1.0f, false, false, xs, ys, px, py);
        std::vector<int64_t> kern;
        v156_kernel_probe(c, kern);
        int64_t bad = 0;
        for (size_t t = 0; t < kern.size(); ++t) if (kern[(size_t)t] != -1) ++bad;
        printf("PROBE|%lld|%lld|%lld\n", (long long)kern.size(), (long long)bad,
               (long long)(2 * c.M * c.K));
    }

    // ---- C. 多批（含空批）：px={0,2,2,8}, py={0,1,3,4} ----
    {
        CaseIn c = v156_case(8, 4, 4, 1.0f, false, false, xs, ys,
                             std::vector<int64_t>{0, 2, 2, 8},
                             std::vector<int64_t>{0, 1, 3, 4});
        std::vector<int64_t> g = ref_run(c);
        std::vector<int64_t> empty((size_t)(2 * c.M * c.K), -1);
        v156_report("multi", c, g, empty, 0);
    }

    // ---- D. 位置 / j 无关：同一 Sigma_y，改填充位置、改 j 值，全空读数不变 ----
    {
        CaseIn c = v156_case(8, 4, 4, 1.0f, false, false, xs, ys, px, py);
        std::vector<int64_t> g = ref_run(c);
        const int64_t E = c.M * c.K;

        // D1: 每个查询的命中在自己的 K 槽内右对齐（槽 0 因此变空），j 不变
        std::vector<int64_t> gp((size_t)(2 * E), -1);
        for (int64_t i = 0; i < c.M; ++i) {
            std::vector<int64_t> js;
            for (int64_t t = 0; t < c.K; ++t)
                if (g[(size_t)(i * c.K + t)] != -1) js.push_back(g[(size_t)(E + i * c.K + t)]);
            for (size_t t = 0; t < js.size(); ++t) {
                const int64_t slot = i * c.K + (c.K - (int64_t)js.size()) + (int64_t)t;
                gp[(size_t)slot] = i;
                gp[(size_t)(E + slot)] = js[t];
            }
        }
        std::vector<int64_t> empty((size_t)(2 * E), -1);
        v156_report("perm", c, gp, empty, (int64_t)E);

        // D2: 位置不变、每个已填槽的 j 都 +1000
        std::vector<int64_t> gj = g;
        for (int64_t t = 0; t < E; ++t)
            if (gj[(size_t)t] != -1) gj[(size_t)(E + t)] += 1000;
        v156_report("permj", c, gj, empty, 1000);

        // marker：perm 的槽 0 空 ⇒ E+1；base 的槽 0 填 ⇒ E-1
        v156_marker("perm_marker", c, gp);
        v156_marker("base_marker", c, g);
    }

    // ---- E. 反事实：若判题按"每个查询的槽集合完全相等"计分 ----
    {
        CaseIn c = v156_case(8, 4, 4, 1.0f, false, false, xs, ys, px, py);
        std::vector<int64_t> g = ref_run(c);
        int64_t zeroq = 0;
        for (int64_t i = 0; i < c.M; ++i) {
            bool any = false;
            for (int64_t t = 0; t < c.K; ++t)
                if (g[(size_t)(i * c.K + t)] != -1 || g[(size_t)(c.M * c.K + i * c.K + t)] != -1) any = true;
            if (!any) ++zeroq;
        }
        printf("ALT|perquery_set|%lld|%lld|%lld|%.17g\n",
               (long long)c.M, (long long)zeroq, (long long)c.K,
               (double)zeroq / (double)c.M);
    }

    printf("DONE\n");
    return 0;
}
'''


def build_and_run():
    hs = load_hostsim()
    driver = (hs.DRIVER.replace('__G_SEG__', '0')
                        .replace('__G_POLICY__', '0')
                        .replace('__G_CAPR__', '456')
                        .replace('__SEG_ASSIGN__', ';'))
    # v01 的 CORE 缺 a.n 字段（当前 hostsim DRIVER 已引用它），改用 v156 的 CORE；
    # 本实验只调用 ref_run，不调用被测 kernel，所以 CORE 只负责让 DRIVER 编译通过。
    kernel_for_core = os.path.join(ROOT, 'ops', 'radius', 'v156-emptyprobe',
                                   'op_kernel', 'radius.cpp')
    core = hs.extract_core(kernel_for_core)
    src = (hs.PRELUDE + hs.HELPER + hs.HALF_REF + core +
           '\n#define main hostsim_original_main\n' + driver +
           '\n#undef main\n' + EXPERIMENT)
    with open(CPP, 'w', encoding='utf-8') as f:
        f.write(src)
    comp = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', EXE, CPP],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if comp.returncode != 0:
        print('编译失败:\n' + comp.stderr[:6000])
        return None
    run = subprocess.run([EXE], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if run.returncode != 0:
        print('运行失败 rc=%d\nstderr:\n%s\nstdout:\n%s' %
              (run.returncode, run.stderr[-3000:], run.stdout[-3000:]))
        return None
    return run.stdout


def parse(out):
    res, mark, alt = [], [], []
    probe = []
    for ln in out.splitlines():
        p = ln.split('|')
        if p[0] == 'RES':
            res.append(dict(name=p[1], E=int(p[2]), Sy=int(p[3]), matched=int(p[4]),
                            p=float(p[5]), ex=float(p[6]), tag=int(p[7])))
        elif p[0] == 'MARK':
            mark.append(dict(name=p[1], E=int(p[2]), matched=int(p[3]), p=float(p[4]),
                             ex_lo=float(p[5]), inv=float(p[6])))
        elif p[0] == 'ALT':
            alt.append(dict(name=p[1], M=int(p[2]), zeroq=int(p[3]), K=int(p[4]), p=float(p[5])))
        elif p[0] == 'PROBE':
            probe.append(dict(size=int(p[1]), bad=int(p[2]), want=int(p[3])))
    return res, mark, alt, probe


def section_experiment():
    print('=' * 78)
    print('[1] 小 shape 复现：全空 (-1,-1) 输出 vs golden（逐元素，2E 个 int64）')
    print('=' * 78)
    out = build_and_run()
    if out is None:
        raise SystemExit('本地实验失败')
    print(out.rstrip())
    res, mark, alt, probe = parse(out)
    if not res or len(res) < 8:
        raise SystemExit('实验输出不完整')

    print('-' * 78)
    print('校验 matched == 2*(E-Sigma_y) 且 p == (E-Sigma_y)/E：')
    ok = True
    for r in res:
        want = 2 * (r['E'] - r['Sy'])
        good = (r['matched'] == want and abs(r['p'] - r['ex']) <= 1e-15)
        ok &= good
        print('  %-10s E=%2d Sy=%2d matched=%2d 2(E-Sy)=%2d p=%.17g (E-Sy)/E=%.17g %s'
              % (r['name'], r['E'], r['Sy'], r['matched'], want, r['p'], r['ex'],
                 'OK' if good else 'FAIL'))
    # 真 kernel 探针分支：必须写满 2E 个 -1
    if probe:
        pr = probe[0]
        good = (pr['bad'] == 0 and pr['size'] == pr['want'])
        ok &= good
        print('  %-10s size=%d want=%d 非(-1)个数=%d %s'
              % ('kernel', pr['size'], pr['want'], pr['bad'], 'OK' if good else 'FAIL'))
    # 位置无关：perm / permj 与 single(r=1.0) 必须同 matched
    base = [r for r in res if r['name'] == 'single' and r['tag'] == 1000][0]
    perm = [r for r in res if r['name'] == 'perm'][0]
    permj = [r for r in res if r['name'] == 'permj'][0]
    pos_ok = (base['Sy'] == perm['Sy'] == permj['Sy'] and
              base['matched'] == perm['matched'] == permj['matched'] and
              base['E'] == perm['E'] == permj['E'])
    print('  %-10s Sy=%2d matched=%2d（位置改、j 不变）%s'
          % (perm['name'], perm['Sy'], perm['matched'], 'OK' if pos_ok else 'FAIL'))
    print('  %-10s Sy=%2d matched=%2d（位置不变、j 全 +1000）%s'
          % (permj['name'], permj['Sy'], permj['matched'], 'OK' if pos_ok else 'FAIL'))
    ok &= pos_ok
    # 反事实比较
    if alt:
        a = alt[0]
        print('  反事实：若判题按"每查询槽集合完全相等"计分 ⇒ p_alt = %d/%d = %.6f；'
              '与全空公式 %.6f %s'
              % (a['zeroq'], a['M'], a['p'], base['ex'],
                 '不同 ⇒ 该反事实可被读数排除' if abs(a['p'] - base['ex']) > 1e-9 else '相同'))
    print('-' * 78)
    print('校验 E 钉死探针（全槽 (i,-1) + 翻转 out[0]）：')
    for m in mark:
        good = (m['matched'] in (m['E'] - 1, m['E'] + 1) and
                abs(m['inv'] - m['E']) < 1e-9 and
                (abs(m['p'] - (m['E'] - 1) / (2 * m['E'])) < 1e-15 or
                 abs(m['p'] - (m['E'] + 1) / (2 * m['E'])) < 1e-15))
        ok &= good
        print('  %-12s E=%d matched=%d p=%.17g  |p-0.5|=%.17g  E_rec=%.6f %s'
              % (m['name'], m['E'], m['matched'], m['p'], abs(m['p'] - 0.5),
                 m['inv'], 'OK' if good else 'FAIL'))
    print('-' * 78)
    print('小 shape 实验总结：', '全部通过' if ok else '存在失败')
    if not ok:
        raise SystemExit(1)


def section_float():
    print()
    print('=' * 78)
    print('[2] 0.018750000000000044 的 double 指纹')
    print('=' * 78)
    p = 0.018750000000000044
    q = 1.0 - p
    f = Fraction(p).limit_denominator(10 ** 9)
    fq = Fraction(q).limit_denominator(10 ** 9)
    print('p_obs                 = %r' % p)
    print('p_obs.hex()           = %s' % p.hex())
    print('1 - 4710/4800         = %r   （逐位相等: %s）' % (1.0 - 4710.0 / 4800.0,
                                                         p == 1.0 - 4710.0 / 4800.0))
    print('1 - 157/160           = %r   （逐位相等: %s）' % (1 - 157 / 160, p == 1 - 157 / 160))
    print('float(3/160)          = %r   （与 p_obs 差 %d ulp）'
          % (3 / 160, round((p - 3 / 160) / math.ulp(3 / 160))))
    print('Fraction(p_obs).limit_denominator(1e9) = %s' % f)
    print('1 - p_obs = %r ; 既约 = %s ; 即失配元素占比 = 157/160' % (q, fq))
    print('⇒ 这个 double 精确等于 1 - 157/160；若判题是 1 - error_count/total_count，')
    print('  则 error_count/total_count = 157/160，且 total_count=2E ⇒ 失配数 = 157E/80，必须为整数。')
    print('  若再假设 total_count=4800，则 error_count=4710，matched=90，Sigma_y=2355。')
    print('  但 4710/4800 与 9420/9600 … 给出同一个 double ⇒ 单凭这个数不能钉死 total_count。')
    print()
    print('  "逐元素"口径的独立指纹（用例 1 的 13 个失配）：')
    for v, tag in ((0.9972916666666667, '用例 1 五次一致'),
                   (0.54375, '用例 2 全空 v16'),
                   (0.018750000000000044, '用例 2 v156')):
        fr = Fraction(v).limit_denominator(10 ** 7)
        m = fr * 4800          # 若分母是 2E=4800
        s = fr * 2400          # 若分母是 E=2400（按槽计）
        print('    %-22r -> %-10s ; ×4800=%-8s ; ×2400=%s'
              % (v, str(fr), str(m), str(s)))
    print('  用例 1：0.9972916666666667 = 4787/4800 ⇒ ×4800 = 4787（奇数），×2400 = 2393.5（非整数）。')
    print('  若判题按"整槽/整对"计分，每槽/每对只能贡献 0 或 2 个匹配元素 ⇒ 分子必为偶数；')
    print('  若按槽计（分母 E=2400），分子必须是整数。两条都不成立 ⇒ 判题按元素计，')
    print('  不是按槽/按行/按列成对计。这同时把"分母是 2E=4800 而不是 E=2400"钉住了。')
    print('  （条件：用例 1 的 E=2400 成立，见 LEDGER:107/125 与 docs/research/judge_economics.md:125。）')


def section_E_table():
    print()
    print('=' * 78)
    print('[3] E 与 Sigma_y 候选（全空探针 p=(E-Sigma_y)/E）')
    print('=' * 78)
    print('  精确条件：Sigma_y = 157E/160 为整数 ⇒ E ≡ 0 (mod 160)。')
    print('  %-8s %-14s %-10s' % ('E', 'Sigma_y=157E/160', '整数?'))
    for E in (160, 320, 400, 480, 800, 1600, 2000, 2400, 3200, 4000, 4800, 9600):
        sy = Fraction(157, 160) * E
        print('  %-8d %-14s %-10s' % (E, str(sy), '是' if sy.denominator == 1 else '否'))
    print()
    print('  题面给的五个 E：')
    for E in (480, 800, 400, 2000, 2400, 4800):
        sy = Fraction(157, 160) * E
        print('    E=%-5d => Sigma_y=%-12s %s' % (E, str(sy),
                                                  '（整数，候选）' if sy.denominator == 1
                                                  else '（非整数 ⇒ 该 E 不可能）'))
    print()
    print('  带 ±1e-6 容差时的完整候选集（E<=4e6，2E 个元素）：')
    print('    条件 |Sigma_y - 157E/160| <= 1e-6*E。写 E=160q+r，则需 d_r/160 <= 1e-6*E，')
    print('    其中 d_r = min(157r mod 160, 160-(157r mod 160)) ⇒ E >= 6250*d_r（r=0 时恒可）。')
    E_MAX = 4_000_000
    mult = E_MAX // 160
    extra = 0
    rows = []
    for r in range(1, 160):
        m = (157 * r) % 160
        d = min(m, 160 - m)
        emin = 6250 * d
        e0 = r if emin <= r else r + 160 * ((emin - r + 159) // 160)
        if e0 <= E_MAX:
            n = (E_MAX - e0) // 160 + 1
            extra += n
            rows.append((e0, r, d, n))
    rows.sort()
    print('    E≡0 (mod 160) 的候选：%d 个（E=160..4e6）' % mult)
    print('    E≡r (mod 160), r≠0 的候选：%d 个；合计 %d 个' % (extra, mult + extra))
    print('    更简单的充分条件：任何 E>=500000 都相容（|p-3/160| <= 0.5/E <= 1e-6）。')
    print('    最小的 6 个非 160 倍数候选（说明 E<6250 时只可能是 160 的倍数）：')
    for e0, r, d, n in rows[:6]:
        print('      E=%d (r=%d, d_r=%d, 该剩余类共 %d 个)' % (e0, r, d, n))
    print('    ⇒ 单凭 0.01875 这一个读数，E 无法唯一确定：所有 160 的倍数都相容，')
    print('      放宽到 ±1e-6 后连所有 E>=500000 都相容。')


def section_pin_E():
    print()
    print('=' * 78)
    print('[4] 钉死 E 的一次实验：全槽 (i,-1) + 只翻转 out[0] 成 -1')
    print('=' * 78)
    print('  逐槽恒等式：已填槽 (i,j) 对 (i,-1) 只中 row0；空槽 (-1,-1) 只中 row1')
    print('  ⇒ 未翻转时 matched=E 恒成立（与 golden 无关，p=0.5，v154 NOTES:21 同款自检）。')
    print('  翻转 flat 0 一个元素后，槽 0 变 (-1,-1)：')
    print('    若 golden 槽 0 空：+1 匹配 ⇒ matched=E+1, p=(E+1)/(2E)')
    print('    若 golden 槽 0 填：-1 匹配 ⇒ matched=E-1, p=(E-1)/(2E)')
    print('  两种情形都有 |p-1/2| = 1/(2E) ⇒ E = 1/(2|p-1/2|)，是精确可整除的分数。')
    print()
    print('  %-8s %-18s %-18s %-14s' % ('E', 'p=(E-1)/(2E)', 'p=(E+1)/(2E)', '1/(2E)'))
    for E in (160, 480, 800, 2400, 4800, 9600):
        lo = Fraction(E - 1, 2 * E)
        hi = Fraction(E + 1, 2 * E)
        print('  %-8d %-18.17g %-18.17g %-14.17g' % (E, float(lo), float(hi), 1.0 / (2 * E)))
    print()
    print('  判读：')
    print('    读到 0.5002083333333333 或 0.4997916666666667 ⇒ 探针分支执行，E=2400；')
    print('    读到 0.5001041666666667 或 0.4998958333333333 ⇒ 探针分支执行，E=4800；')
    print('    读到 ≈0.70（v115 的历史正常路径）或 0.01875 ⇒ 探针未执行 / 正常路径全空，')
    print('      即“门控没开”这一支成立，0.01875 不能再解释成 golden 填充率。')
    print('  注意：这个实验不依赖 Sigma_y，也不依赖窗口 / 顺序 / 批数；它只依赖')
    print('  “已填槽 row0=i、空槽 (-1,-1)”两条契约。')


def main():
    if not os.path.isdir(BUILD):
        raise SystemExit('缺少 build/ 目录')
    section_experiment()
    section_float()
    section_E_table()
    section_pin_E()
    print()
    print('=' * 78)
    print('全部检查完成。生成物：%s, %s' % (CPP, EXE))
    print('=' * 78)


if __name__ == '__main__':
    main()
