# -*- coding: utf-8 -*-
"""[v224] 退化 shape 亲测：by<=0 / m<=0 的早退分支 + 越界写哨兵 + 除零崩溃检测。

IO 用例文件格式不允许 by=0（ptr_y 至少 2 个元素）也不允许 m=0（y 至少 1 行），
所以这条分支**进不了** A/B/C 与 cell_diff；这里直接按 hostsim 的写法构造
RadiusCoreArgs 调 RadiusRunRange，验证三件事：
  ① by<=0 / m<=0 时整段输出 (-1,-1)，且**不做除法**（做了的话 x86 上 SIGFPE ⇒ rc≠0）；
  ② 输出缓冲两端各 64 个 424242 哨兵不被改写（越界写）；
  ③ 正常路径仍然填满（对照组，证明探针本身不是"恒返回空"）。
"""
import hashlib
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'build')
WORK = os.path.join(HERE, '_v224_edge')
SRC = os.path.join(WORK, 'main.cpp')
EXE = os.path.join(WORK, 'edge.exe')
LOG = os.path.join(HERE, '_v224_07_edge.log')
KERNELS = [
    ('v218', os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')),
    ('v224', os.path.join(ROOT, 'ops', 'radius', 'v224-wrapequal', 'op_kernel', 'radius.cpp')),
]

PRELUDE = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <random>
#include <limits>
#define __aicore__
#define __gm__
'''

MAIN = r'''
// ---------------- [v224] 退化 shape 探针 ----------------
static const int64_t PAD = 64;
static const int64_t UNTOUCHED = 777;
static int g_fail = 0;

// 期望三元组 (填满的槽, 全 (-1,-1) 的槽, 没被写过的槽)，两个包可以不同
struct Expect { int64_t filled; int64_t empty; int64_t untouched; };

static void run_one(const char *tag, int64_t m, int64_t k, int64_t bx, int64_t by, int64_t n,
                    int64_t q0, int64_t q1, bool seg, bool ign, int64_t esize,
                    Expect exp) {
    const int64_t E = esize;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);
    for (int64_t t = 0; t < 2 * E; ++t) big[(size_t)(PAD + t)] = UNTOUCHED;
    std::vector<float> xbuf((size_t)(n > 1 ? n * 2 : 2), 0.0f);   // 坐标全 0 ⇒ 人人都命中
    std::vector<float> ybuf((size_t)(m > 1 ? m * 2 : 2), 0.0f);
    int64_t pxv[3] = {0, n / 2, n};
    int64_t pyv[3] = {0, m / 2, m};
    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = by; a.bx = bx; a.n = n;
    a.q0 = q0; a.q1 = q1;
    a.r2 = 1.0f;
    a.ignSame = ign;
    a.seg = seg;
    a.x = (__gm__ uint8_t *)xbuf.data();
    a.y = (__gm__ uint8_t *)ybuf.data();
    a.px = (__gm__ int64_t *)pxv;
    a.py = (__gm__ int64_t *)pyv;
    a.o0 = big.data() + PAD;
    a.o1 = big.data() + PAD + E;
    RadiusRunRange<2, false>(a);

    int64_t filled = 0, empt = 0, untouched = 0, half = 0;
    for (int64_t t = 0; t < E; ++t) {
        const int64_t r0 = big[(size_t)(PAD + t)], r1 = big[(size_t)(PAD + E + t)];
        if (r0 == UNTOUCHED && r1 == UNTOUCHED) ++untouched;
        else if (r0 == -1 && r1 == -1) ++empt;
        else if (r0 == -1 || r1 == -1) ++half;
        else ++filled;
    }
    bool bad = false;
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {
            printf("    !! 越界写：哨兵被改\n");
            bad = true;
            break;
        }
    }
    const bool ok = (filled == exp.filled && empt == exp.empty &&
                     untouched == exp.untouched && half == 0 && !bad);
    if (!ok) ++g_fail;
    printf("  %-20s m=%-2lld k=%-2lld bx=%-2lld by=%-2lld n=%-2lld q=[%lld,%lld) E=%-3lld "
           "填充=%-3lld 空=%-3lld 未写=%-3lld 半空=%lld  期望(%lld,%lld,%lld) %s\n",
           tag, (long long)m, (long long)k, (long long)bx, (long long)by, (long long)n,
           (long long)q0, (long long)q1, (long long)E, (long long)filled, (long long)empt,
           (long long)untouched, (long long)half, (long long)exp.filled,
           (long long)exp.empty, (long long)exp.untouched, ok ? "OK" : "FAIL");
}

int main() {
    const char *K = __KNAME__;
    const bool v224 = (strcmp(K, "v224") == 0);
    printf("==== kernel = %s ====\n", K);
    printf("-- 1) by <= 0：商无处可映射 --\n");
    // by==0 / by<0：v218 老路径会把它们当"b=0（且 seg 下 xb=px[0]）"照扫一遍；
    // v224 一律整段 (-1,-1)。这是**本包刻意的语义改动**，两包期望值因此不同。
    run_one("by=0", 5, 4, 2, 0, 10, 0, 5, true, true, 20,
            v224 ? Expect{0, 20, 0} : Expect{20, 0, 0});
    run_one("by=-1", 5, 4, 2, -1, 10, 0, 5, true, true, 20,
            v224 ? Expect{0, 20, 0} : Expect{20, 0, 0});
    printf("-- 2) m <= 0：没有查询 --\n");
    run_one("m=0", 0, 4, 2, 2, 10, 0, 0, true, true, 0, Expect{0, 0, 0});
    // 故意把区间写成 [0,1)（越出 m=0 的非法区间）：若早退守卫被删，(i*by)/m 会真的除以 0
    // ⇒ x86 SIGFPE 当场崩（整支 rc≠0）。这一行 rc 仍为 0 ⇒ 除法没执行。
    run_one("m=0 强制区间[0,1)", 0, 4, 2, 2, 10, 0, 1, true, true, 4,
            v224 ? Expect{0, 4, 0} : Expect{4, 0, 0});
    printf("-- 3) 空区间 / k=0：什么都不该写 --\n");
    run_one("q0==q1", 4, 4, 2, 2, 10, 2, 2, true, true, 16, Expect{0, 0, 16});
    run_one("k=0", 4, 0, 2, 2, 10, 0, 4, true, true, 0, Expect{0, 0, 0});
    printf("-- 4) bx 越界 / 正常路径对照 --\n");
    run_one("bx=0 seg=1", 4, 4, 0, 2, 10, 0, 4, true, true, 16, Expect{0, 16, 0});
    run_one("bx=1 by=2 seg=1", 10, 4, 1, 2, 10, 0, 10, true, false, 40, Expect{20, 20, 0});
    run_one("bx=1 by=1 seg=0", 3, 4, 1, 1, 6, 0, 3, false, false, 12, Expect{12, 0, 0});
    run_one("bx=2 by=2 seg=1", 20, 4, 2, 2, 10, 0, 20, true, false, 80, Expect{80, 0, 0});
    printf("%s\n", g_fail == 0 ? "EDGE RESULT: PASS" : "EDGE RESULT: FAIL");
    return g_fail == 0 ? 0 : 1;
}
'''


def core_of(path):
    with io.open(path, 'r', encoding='utf-8') as fh:
        src = fh.read()
    return src.split('// ======== [CORE-BEGIN] ========', 1)[1].split(
        '// ======== [CORE-END] ========', 1)[0]


def md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def main():
    os.makedirs(WORK, exist_ok=True)
    buf = []
    for name, kpath in KERNELS:
        with io.open(SRC, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(PRELUDE + core_of(kpath) + MAIN.replace('__KNAME__', '"%s"' % name))
        cmd = ['g++', '-std=c++14', '-O1', '-g', '-Wall', '-Wextra', '-o', EXE, SRC]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        buf.append('=' * 78)
        buf.append('[%s] %s' % (name, kpath))
        buf.append('kernel md5 = %s' % md5(kpath))
        buf.append('compile: g++ -std=c++14 -O1 -Wall -Wextra   rc=%d' % p.returncode)
        if p.returncode != 0:
            buf.append(p.stderr[-4000:])
            buf.append('EDGE RESULT: COMPILE FAIL')
            buf.append('')
            continue
        if p.stderr.strip():
            buf.append('--- 编译告警 ---')
            buf.append(p.stderr.strip())
        q = subprocess.run([EXE], capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        buf.append('run rc=%d' % q.returncode)
        buf.append(q.stdout.rstrip())
        if q.returncode != 0 and not q.stdout.rstrip().endswith('FAIL'):
            buf.append('!! 非 0 退出且不是断言失败 ⇒ 疑似崩溃（除零 SIGFPE / 越界段错误）')
            if q.stderr.strip():
                buf.append(q.stderr.strip()[-2000:])
        buf.append('')
    buf.append('注：本机 MinGW 无 libasan/libubsan（ld: cannot find -lasan / -lubsan），')
    buf.append('    故 UB 证据改用两条：① 整数除零在 x86 上直接 SIGFPE ⇒ rc≠0；')
    buf.append('    ② 输出缓冲两端各 64 个 424242 哨兵抓越界写。')
    text = '\n'.join(buf) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print(text)
    print('WROTE', LOG)


if __name__ == '__main__':
    main()
