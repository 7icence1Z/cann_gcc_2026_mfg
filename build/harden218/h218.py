#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""h218.py —— 健壮性审计用的最小 harness（只写 build/harden218/）。

它做三件事：
  1. 从任意 `op_kernel/radius.cpp` 里抽出 `[CORE-BEGIN]..[CORE-END]` 之间的**原样代码**；
  2. 生成一个 PC 侧驱动，驱动里**逐字复刻 Process() 的 d/fp16 分派**
     （`ops/radius/v218-wrapscan/op_kernel/radius.cpp:314-320`：
      `const bool d3 = (td_.d == 3u); fp16 ? (d3?<3,true>:<2,true>) : (d3?<3,false>:<2,false>)`），
     即 `d != 3` 时**一定**走 `DD = 2` 特化；
  3. 用 `tools/radius_ref.py` 的 numpy 参考做对拍。

与 `tools/radius_hostsim.py` 的区别（为什么不直接用它）：
  * 它的 `--io-case` 在 `D ∉ {2,3}` 时**直接 fprintf 报"不支持的 D"并 return 2**（:693-702），
    恰恰把本次要审计的 `d != 3` 分支挡在门外；
  * 它把中间产物写到 `build/` 根，本任务只允许写 `build/harden218/`；
  * 本 harness 额外提供 `--padn/--padval`：在 x 缓冲区**尾部追加哨兵字节**，
    用来抓"kernel 读到 x 逻辑长度之外"（OOB read）——两次不同的 padval 若改变输出，
    就证明存在越界读。

用法：
  python build/harden218/h218.py --kernel <abs path to radius.cpp> \
      --case c.txt --out o.txt --bn 1 [--padn 8 --padval 1000.0] [--keep]
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r'D:\cann_gcc_2026_mfg'
BUILD = HERE
BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

PRELUDE = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <string>
#include <vector>
#define __aicore__
#define __gm__
'''

DRIVER = r'''
// ================= 最小用例容器（与 tools/radius_ref.py 的 7 行格式一致） =================
struct CaseIn {
    int64_t N = 0, M = 0, D = 0, K = 0;
    float r = 1.0f;
    bool ign = false, fp16 = false;
    std::vector<int64_t> px, py;
    std::vector<uint8_t> xbuf, ybuf;
};

static int g_fail = 0;

// 用例文件是**严格的 7 行**格式（tools/radius_ref.py:851 dump_case）：
//   0: N M D K IGN DTYPE   1: r(hex)   2: BX BY   3: px   4: py   5: xhex   6: yhex
// 必须按行读：N==0 时 x 的 hex 行是**空行**，用空白分隔的 token 读法会把两行并成一个。
static std::vector<std::string> io_lines(FILE *f) {
    std::vector<std::string> ls;
    std::string cur; int ch;
    while ((ch = fgetc(f)) != EOF) {
        if (ch == '\n') { ls.push_back(cur); cur.clear(); }
        else if (ch != '\r') cur.push_back((char)ch);
    }
    if (!cur.empty()) ls.push_back(cur);
    return ls;
}
static std::vector<std::string> io_split(const std::string &s) {
    std::vector<std::string> v; size_t i = 0;
    while (i < s.size()) {
        while (i < s.size() && (s[i]==' '||s[i]=='\t')) ++i;
        size_t b = i;
        while (i < s.size() && !(s[i]==' '||s[i]=='\t')) ++i;
        if (i > b) v.push_back(s.substr(b, i-b));
    }
    return v;
}
static std::vector<uint8_t> io_unhex(const std::string &h) {
    std::vector<uint8_t> v(h.size()/2, 0);
    for (size_t i = 0; i < v.size(); ++i) { unsigned x=0; sscanf(h.c_str()+2*i, "%2x", &x); v[i]=(uint8_t)x; }
    return v;
}

// 按 bn 个核分段跑（区间划分与 host 一致：q0 = m*bid/bn）。
// padn/padval: 在 x 缓冲**尾部**追加 padn 个 item（值 = padval），抓越界读。
template <int DD, bool FP16>
static void run_kernel(const CaseIn &c, std::vector<int64_t> &out, int64_t bn,
                       int64_t padn, float padval) {
    const int64_t E = c.M * c.K;
    const int64_t PAD = 64;
    std::vector<int64_t> big((size_t)(2*E + 2*PAD), 424242);   // 两端哨兵：抓越界写
    out.assign((size_t)(2*E), 777);                            // 777 = 未写哨兵：抓漏写

    std::vector<uint8_t> xp_(c.xbuf);
    if (padn > 0) {
        const size_t isz = c.fp16 ? 2u : 4u;
        const size_t at = xp_.size();
        xp_.resize(at + (size_t)padn * isz, 0);
        if (c.fp16) { for (int64_t t = 0; t < padn; ++t) { uint16_t h = 0; memcpy(&h, &padval, 2); memcpy(&xp_[at + (size_t)t*2], &h, 2); } }
        else        { for (int64_t t = 0; t < padn; ++t) memcpy(&xp_[at + (size_t)t*4], &padval, 4); }
    }
    __gm__ uint8_t *xp = (__gm__ uint8_t*)xp_.data();
    __gm__ uint8_t *yp = (__gm__ uint8_t*)c.ybuf.data();
    __gm__ int64_t *px = (__gm__ int64_t*)c.px.data();
    __gm__ int64_t *py = (__gm__ int64_t*)c.py.data();
    __gm__ int64_t *o0 = big.data() + PAD;
    for (int64_t bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = c.M; a.k = c.K;
        a.bx = (int64_t)c.px.size() - 1;
        a.by = (int64_t)c.py.size() - 1;
        a.n = c.N;
        a.q0 = c.M * bid / bn;
        a.q1 = c.M * (bid + 1) / bn;
        if (a.q0 >= a.q1) continue;
        // 与 op_host/radius.cpp 的 SetTiling 逐字段对齐（:286-288）
        a.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
#ifdef H218_HAS_R
        a.r = c.r;                 // v202 起的包在 args 里多一个原始 r，门控用它
#endif
        a.ignSame = c.ign;
        a.seg = (a.bx > 1);
        a.x = xp; a.y = yp; a.px = px; a.py = py;
        a.o0 = o0; a.o1 = o0 + E;
        RadiusRunRange<DD, FP16>(a);
    }
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2*E + PAD + t)] != 424242) {
            printf("CANARY-WRITE-OOB E=%lld bn=%lld\n", (long long)E, (long long)bn);
            ++g_fail; break;
        }
    }
    for (int64_t t = 0; t < 2*E; ++t) out[(size_t)t] = big[(size_t)(PAD + t)];
}

int main(int argc, char **argv) {
    if (argc < 4) { fprintf(stderr, "usage: %s <case> <out> <bn> [padn] [padval]\n", argv[0]); return 2; }
    const int64_t bn = atoll(argv[3]);
    const int64_t padn = (argc > 4) ? atoll(argv[4]) : 0;
    const float padval = (argc > 5) ? (float)strtod(argv[5], nullptr) : 0.0f;
    FILE *f = fopen(argv[1], "rb");
    if (!f) { fprintf(stderr, "cannot open case\n"); return 2; }
    std::vector<std::string> L = io_lines(f);
    fclose(f);
    while (L.size() < 7) L.push_back(std::string());
    std::vector<std::string> h0 = io_split(L[0]);
    if (h0.size() != 6) { fprintf(stderr, "bad header line\n"); return 2; }
    CaseIn c;
    c.N = atoll(h0[0].c_str()); c.M = atoll(h0[1].c_str());
    c.D = atoll(h0[2].c_str()); c.K = atoll(h0[3].c_str());
    c.ign = (atoll(h0[4].c_str()) != 0);
    c.fp16 = (h0[5] == "f16");
    c.r = (float)strtod(L[1].c_str(), nullptr);
    std::vector<std::string> bb = io_split(L[2]);
    const int64_t bx = atoll(bb[0].c_str()), by = atoll(bb[1].c_str());
    std::vector<std::string> tpx = io_split(L[3]), tpy = io_split(L[4]);
    c.px.resize(tpx.size()); for (size_t i = 0; i < tpx.size(); ++i) c.px[i] = atoll(tpx[i].c_str());
    c.py.resize(tpy.size()); for (size_t i = 0; i < tpy.size(); ++i) c.py[i] = atoll(tpy[i].c_str());
    if ((int64_t)c.px.size() != bx + 1 || (int64_t)c.py.size() != by + 1) { fprintf(stderr, "ptr len mismatch\n"); return 2; }
    c.xbuf = io_unhex(L[5]);
    c.ybuf = io_unhex(L[6]);
    const int64_t isz = c.fp16 ? 2 : 4;
    if ((int64_t)c.xbuf.size() != c.N*c.D*isz || (int64_t)c.ybuf.size() != c.M*c.D*isz) {
        fprintf(stderr, "buffer size mismatch\n"); return 2;
    }
    // ===== Process() 的分派，逐字复刻 kernel_radius.cpp:314-320 =====
    const bool fp16 = c.fp16;
    const bool d3 = (c.D == 3);
    fprintf(stderr, "DISPATCH d=%lld fp16=%d -> DD=%d\n", (long long)c.D, (int)fp16, d3 ? 3 : 2);
    std::vector<int64_t> out;
    if (fp16) { if (d3) run_kernel<3,true>(c,out,bn,padn,padval); else run_kernel<2,true>(c,out,bn,padn,padval); }
    else      { if (d3) run_kernel<3,false>(c,out,bn,padn,padval); else run_kernel<2,false>(c,out,bn,padn,padval); }
    const int64_t E = c.M * c.K;
    if ((int64_t)out.size() != 2*E) { fprintf(stderr, "out size != 2E\n"); return 2; }
    FILE *o = fopen(argv[2], "wb");
    if (!o) { fprintf(stderr, "cannot open out\n"); return 2; }
    fprintf(o, "%lld\n", (long long)E);
    for (int64_t i = 0; i < E; ++i) fprintf(o, "%lld ", (long long)out[(size_t)i]);
    fprintf(o, "\n");
    for (int64_t i = 0; i < E; ++i) fprintf(o, "%lld ", (long long)out[(size_t)(E+i)]);
    fprintf(o, "\n");
    fclose(o);
    if (g_fail) { fprintf(stderr, "g_fail=%d (canary)\n", g_fail); return 1; }
    return 0;
}
'''


def extract_core(path):
    import io
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        src = f.read()
    if BEGIN not in src or END not in src:
        raise SystemExit('CORE markers not found in %s' % path)
    return src.split(BEGIN, 1)[1].split(END, 1)[0]


def build(kernel, tag='h218'):
    import io
    core = extract_core(kernel)
    src = os.path.join(BUILD, '%s.cpp' % tag)
    exe = os.path.join(BUILD, '%s.exe' % tag)
    # 自动探测 CORE 里的 RadiusCoreArgs 有没有 `float r;`（v202 起才有），
    # 有就打开 H218_HAS_R，让驱动也把原始 r 传进去。这样同一份 harness 能跑 v218..v225。
    has_r = ('float r;' in core) or ('float r ;' in core)
    with io.open(src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(PRELUDE + ('#define H218_HAS_R 1\n' if has_r else '') + core + DRIVER)
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, src],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('compile failed:\n' + (p.stderr or '')[:6000])
    return exe, src


def run(exe, case, out, bn=1, padn=0, padval=0.0):
    p = subprocess.run([exe, os.path.abspath(case), os.path.abspath(out), str(bn),
                        str(padn), repr(float(padval))],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', required=True)
    ap.add_argument('--case', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--bn', type=int, default=1)
    ap.add_argument('--padn', type=int, default=0)
    ap.add_argument('--padval', type=float, default=0.0)
    a = ap.parse_args()
    exe, src = build(a.kernel)
    p = run(exe, a.case, a.out, a.bn, a.padn, a.padval)
    sys.stderr.write(p.stderr or '')
    if p.stdout:
        sys.stdout.write(p.stdout)
    if p.returncode != 0:
        print('rc=%d' % p.returncode)
    print('built:', os.path.basename(exe))
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
