#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""[v170-hostwin] 内核循环结构的本地微基准（x86 标量代理，只比"结构"，不比真机 µs）。

为什么需要它：本变体首版把"命中/剔除"夹进了 4 点展开（TryStore 串行门控），结构上比基线的
"先算 4 个 d2 再判"更差；改回之后，本地没有任何仪器能读真机 µs。
更关键的是**判题机噪声本身就有 ±10~20%**：同一份 v115 在 04:02 是 36.637 µs、12:49 重交是
44.165 µs ⇒ 下面的读数只用来确认"结构改了、输出逐位没变"，**不能当性能结论用**（AGENTS §5.5）。

用法：
  python build/hostwin/bench/bench.py            # 跑 3 个 kernel × 2 个拓扑
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
KERNELS = [
    ('v115(dumps)', os.path.join(ROOT, 'ops/radius/v115-suffixlocal/op_kernel/radius.cpp')),
    ('v170a(shipped 41.7us)', os.path.join(HERE, 'k_v170a_shipped.cpp')),
    ('v170b(new)', os.path.join(ROOT, 'ops/radius/v170-hostwin/op_kernel/radius.cpp')),
]

PRELUDE = '''#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <random>
#include <algorithm>
#include <chrono>
#define __aicore__
#define __gm__
'''

DRIVER = r'''
static double now_ns() {
    using clk = std::chrono::steady_clock;
    return std::chrono::duration<double, std::nano>(clk::now().time_since_epoch()).count();
}

int main(int argc, char **argv) {
    // argv: bx by M N D K mode rep
    const int bx = argc > 1 ? atoi(argv[1]) : 1;
    const int by = argc > 2 ? atoi(argv[2]) : 1;
    const int M  = argc > 3 ? atoi(argv[3]) : 512;
    const int N  = argc > 4 ? atoi(argv[4]) : 2048;
    const int D  = argc > 5 ? atoi(argv[5]) : 3;
    const int K  = argc > 6 ? atoi(argv[6]) : 32;
    const int mode = argc > 7 ? atoi(argv[7]) : 0;
    const int rep  = argc > 8 ? atoi(argv[8]) : 7;
    const float r  = 0.45f;

    std::mt19937 g(20261117u);
    std::uniform_real_distribution<float> u(-1.0f, 1.0f);
    std::vector<float> x((size_t)N * D), y((size_t)M * D);
    for (auto &v : x) v = u(g);
    for (auto &v : y) v = u(g);

    std::vector<int64_t> out((size_t)2 * M * K, 0);
    std::vector<int64_t> px(bx + 1), py(by + 1);
    for (int i = 0; i <= bx; ++i) px[i] = (int64_t)N * i / bx;
    for (int i = 0; i <= by; ++i) py[i] = (int64_t)M * i / by;

    RadiusCoreArgs a;
    a.m = M; a.k = K; a.by = by; a.bx = bx; a.n = N;
    a.q0 = 0; a.q1 = M;
    a.r2 = r * r;
    a.ignSame = true;
    a.x = (uint8_t *)x.data();
    a.y = (uint8_t *)y.data();
    a.px = px.data();
    a.py = py.data();
    a.o0 = out.data();
    a.o1 = out.data() + (size_t)M * K;
#ifdef HAS_WINMODE
    a.winMode = (uint32_t)mode;
#else
    a.seg = (bx > 1);
#endif

    RadiusRunRange<3, false>(a);              // warmup，同时校验不崩
    std::vector<double> ts;
    for (int t = 0; t < rep; ++t) {
        std::fill(out.begin(), out.end(), 7);  // 抹掉上一轮，防止编译器把写折叠
        const double t0 = now_ns();
        RadiusRunRange<3, false>(a);
        ts.push_back(now_ns() - t0);
    }
    int64_t cks = 0;
    for (auto v : out) cks += v;
    std::sort(ts.begin(), ts.end());
    printf("med %10.1f us  min %10.1f us  cks %lld\n", ts[ts.size() / 2] / 1e3, ts[0] / 1e3,
           (long long)cks);
    return 0;
}
'''


def extract_core(path):
    text = open(path, 'r', encoding='utf-8', errors='replace').read()
    i = text.find('// ======== [CORE-BEGIN] ========')
    j = text.find('// ======== [CORE-END] ========')
    if i < 0 or j < 0:
        raise SystemExit('%s 里找不到 CORE 标记' % path)
    core = text[i:j]
    # CORE 段在 namespace { ... } 里；本地驱动直接把它摊到全局
    return core


def build(tag, path, cpp_out):
    core = extract_core(path)
    has_win = 'winMode' in core
    src = PRELUDE + '#define HAS_WINMODE 1\n' if has_win else PRELUDE
    src += '\n' + core + '\n' + DRIVER
    with open(cpp_out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    exe = cpp_out.replace('.cpp', '.exe')
    p = subprocess.run(['g++', '-O2', '-std=c++14', '-w', cpp_out, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('[%s] 编译失败\n%s' % (tag, p.stderr[-1500:]))
    return exe


def main():
    os.makedirs(HERE, exist_ok=True)
    tops = [
        ('bx=1,by=1 (整段窗)', [1, 1, 512, 2048, 3, 32]),
        ('bx=4,by=6 (按批选窗)', [4, 6, 2048, 1024, 3, 8]),
    ]
    exes = {}
    for tag, path in KERNELS:
        if not os.path.isfile(path):
            print('跳过（缺文件）', tag, path)
            continue
        cpp = os.path.join(HERE, 'bench_%s.cpp' % re.sub(r'[^A-Za-z0-9]', '_', tag))
        exes[tag] = build(tag, path, cpp)
        print('编译好', tag)

    for label, args in tops:
        bx = args[0]
        mode = 2 if bx <= 1 else 0        # host 侧 PickWinMode 的实际选择
        print('\n== %s  M=%d N=%d K=%d mode=%d ==' % (label, args[2], args[3], args[5], mode))
        base = None
        for tag, exe in exes.items():
            p = subprocess.run([exe] + [str(v) for v in args] + [str(mode), '7'],
                               capture_output=True, text=True, encoding='utf-8', errors='replace')
            line = p.stdout.strip() or p.stderr.strip()[-200:]
            med = float(line.split()[1]) if line.startswith('med') else float('nan')
            if base is None:
                base = med
            print('   %-24s %s   ×%.3f' % (tag, line, med / base if base else 0.0))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
