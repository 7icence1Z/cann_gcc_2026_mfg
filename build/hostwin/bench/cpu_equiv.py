#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""探针 B 的语义对拍：把 op_host 里的 cpuprobe:: 整段抠出来，与 v170 kernel 的 CORE 段
放在同一个 TU 里跑随机用例，逐字节比较输出。

为什么必须做：探针 B 一旦上机就是把**答案**交给 CPU 算。它的 ACL 管道无法本地验证，
但"算得对不对"可以 100% 本地验证 —— 所以这里把风险劈成两半：
  * 语义：本脚本负责，随机 400 例 × 三种 winMode 全过才算过；
  * 管道：只能上机，靠 host_syntax_check.py（语法桩）+ 真机一炮。

用法：python build/hostwin/bench/cpu_equiv.py
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
KERNEL = os.path.join(ROOT, 'ops/radius/v170-hostwin/op_kernel/radius.cpp')
HOST = os.path.join(ROOT, 'ops/radius/v170-hostwin/op_host/radius.cpp')
CPP = os.path.join(HERE, 'cpu_equiv_gen.cpp')
EXE = os.path.join(HERE, 'cpu_equiv_gen.exe')

PRELUDE = '''#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <random>
#include <algorithm>
#define __aicore__
#define __gm__
'''

DRIVER = r'''
// ---- 用例生成 ----
struct Cas {
    int D, M, N, K, bx, by, mode;
    float r;
    bool ign, fp16;
};

static uint16_t f2h(float v) {
    uint32_t u; memcpy(&u, &v, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    const int32_t  e = (int32_t)((u >> 23) & 0xFFu) - 127 + 15;
    const uint32_t m = u & 0x7FFFFFu;
    if (e <= 0) return (uint16_t)s;
    if (e >= 31) return (uint16_t)(s | 0x7C00u);
    uint32_t out = s | ((uint32_t)e << 10) | (m >> 13);
    const uint32_t rest = m & 0x1FFFu;
    if (rest > 0x1000u || (rest == 0x1000u && (out & 1u))) ++out;
    return (uint16_t)out;
}

int main() {
    std::mt19937 g(20261117u);
    std::uniform_int_distribution<int> uD(2, 3), uM(1, 40), uN(1, 60), uK(1, 8),
        uBx(0, 6), uBy(0, 8), uMode(0, 2), uIgn(0, 1), uFp16(0, 1);
    std::uniform_real_distribution<float> uX(-1.0f, 1.0f);
    const float rset[5] = {0.0f, 0.15f, 0.45f, 1.0f, 3.0f};

    int total = 0, bad = 0;
    for (int ci = 0; ci < 400; ++ci) {
        Cas c;
        c.D = uD(g); c.M = uM(g); c.N = uN(g); c.K = uK(g);
        c.bx = uBx(g); c.by = uBy(g); c.mode = uMode(g);
        c.ign = uIgn(g) != 0; c.fp16 = uFp16(g) != 0;
        c.r = rset[ci % 5];

        // 输入：x/y 同分布；约 1/3 的用例把 y 的若干行直接抄 x 的行（让 ign 真的起作用）
        const bool copyRows = (ci % 3 == 0) && (c.M <= c.N);
        std::vector<float> xf((size_t)c.N * c.D), yf((size_t)c.M * c.D);
        for (auto &v : xf) v = (float)((int)(uX(g) * 100.0f)) / 100.0f;
        for (auto &v : yf) v = uX(g);
        if (copyRows) {
            for (int i = 0; i < c.M; ++i)
                for (int d = 0; d < c.D; ++d) yf[(size_t)i * c.D + d] = xf[(size_t)i * c.D + d];
        }

        std::vector<float> xbuf((size_t)c.N * c.D), ybuf((size_t)c.M * c.D);
        std::vector<uint16_t> xh((size_t)c.N * c.D), yh((size_t)c.M * c.D);
        if (c.fp16) {
            for (size_t i = 0; i < xf.size(); ++i) xh[i] = f2h(xf[i]);
            for (size_t i = 0; i < yf.size(); ++i) yh[i] = f2h(yf[i]);
        } else {
            xbuf = xf; ybuf = yf;
        }
        const uint8_t *xp = c.fp16 ? (const uint8_t *)xh.data() : (const uint8_t *)xbuf.data();
        const uint8_t *yp = c.fp16 ? (const uint8_t *)yh.data() : (const uint8_t *)ybuf.data();

        // 批指针：非降、首 0 尾全长
        std::vector<int64_t> px(c.bx + 1), py(c.by + 1);
        for (int i = 0; i <= c.bx; ++i) px[i] = c.bx ? (int64_t)c.N * i / c.bx : 0;
        for (int i = 0; i <= c.by; ++i) py[i] = c.by ? (int64_t)c.M * i / c.by : 0;

        const float r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;
        const size_t ecnt = (size_t)2 * c.M * c.K;

        // ---- kernel 侧 ----
        std::vector<int64_t> o_k(ecnt, 0x7F7F7F7F);
        RadiusCoreArgs a;
        a.n = c.N; a.m = c.M; a.k = c.K; a.bx = c.bx; a.by = c.by;
        a.q0 = 0; a.q1 = c.M;
        a.ignSame = c.ign;
        a.r2 = r2;
        a.x = (uint8_t *)xp; a.y = (uint8_t *)yp;
        a.px = px.data(); a.py = py.data();
        a.o0 = o_k.data(); a.o1 = o_k.data() + (size_t)c.M * c.K;
        a.winMode = (uint32_t)c.mode;
        if (c.D == 2) { if (c.fp16) RadiusRunRange<2, true>(a); else RadiusRunRange<2, false>(a); }
        else          { if (c.fp16) RadiusRunRange<3, true>(a); else RadiusRunRange<3, false>(a); }

        // ---- CPU 侧（探针 B 的真身） ----
        std::vector<int64_t> o_c(ecnt, 0x7F7F7F7F);
        if (c.D == 2) { if (c.fp16) cpuprobe::Run<2, true>(xp, yp, px.data(), py.data(), c.N, c.M, c.K, c.bx, c.by, (uint32_t)c.mode, r2, c.ign, o_c.data());
                        else        cpuprobe::Run<2, false>(xp, yp, px.data(), py.data(), c.N, c.M, c.K, c.bx, c.by, (uint32_t)c.mode, r2, c.ign, o_c.data()); }
        else          { if (c.fp16) cpuprobe::Run<3, true>(xp, yp, px.data(), py.data(), c.N, c.M, c.K, c.bx, c.by, (uint32_t)c.mode, r2, c.ign, o_c.data());
                        else        cpuprobe::Run<3, false>(xp, yp, px.data(), py.data(), c.N, c.M, c.K, c.bx, c.by, (uint32_t)c.mode, r2, c.ign, o_c.data()); }

        ++total;
        int diff = 0;
        for (size_t i = 0; i < ecnt; ++i) if (o_k[i] != o_c[i]) ++diff;
        if (diff) {
            ++bad;
            if (bad <= 6) {
                printf("MISMATCH case=%d D=%d fp16=%d M=%d N=%d K=%d bx=%d by=%d mode=%d r=%.2f ign=%d  diff=%d/%zu\n",
                       ci, c.D, (int)c.fp16, c.M, c.N, c.K, c.bx, c.by, c.mode, c.r, (int)c.ign, diff, ecnt);
                int shown = 0;
                for (size_t i = 0; i < ecnt && shown < 6; ++i)
                    if (o_k[i] != o_c[i]) { printf("    idx=%zu kernel=%lld cpu=%lld\n", i,
                        (long long)o_k[i], (long long)o_c[i]); ++shown; }
            }
        }
    }
    printf("\ntotal=%d  mismatch=%d\n", total, bad);
    printf("%s\n", bad ? "CPU EQUIV FAIL" : "CPU EQUIV PASS");
    return bad ? 1 : 0;
}
'''


def extract_core(path):
    text = open(path, 'r', encoding='utf-8', errors='replace').read()
    i = text.find('// ======== [CORE-BEGIN] ========')
    j = text.find('// ======== [CORE-END] ========')
    if i < 0 or j < 0:
        raise SystemExit('%s 里找不到 CORE 标记' % path)
    return text[i:j]


def extract_cpuprobe(path):
    text = open(path, 'r', encoding='utf-8', errors='replace').read()
    i = text.find('namespace cpuprobe {')
    if i < 0:
        raise SystemExit('%s 里找不到 namespace cpuprobe' % path)
    j = text.find('}  // namespace cpuprobe', i)
    if j < 0:
        raise SystemExit('%s 里找不到 cpuprobe 的收尾注释' % path)
    j = text.find('}', j) + 1     # 取到收尾的右花括号
    return text[i:j]


def main():
    core = extract_core(KERNEL)
    cpu = extract_cpuprobe(HOST)
    src = PRELUDE + '\n' + core + '\n' + cpu + '\n' + DRIVER
    with open(CPP, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    p = subprocess.run(['g++', '-O2', '-std=c++14', '-w', CPP, '-o', EXE],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('编译失败\n' + p.stderr[-2000:])
        return 1
    p = subprocess.run([EXE], capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = p.stdout.strip()
    print(out if out else p.stderr[-2000:])
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
