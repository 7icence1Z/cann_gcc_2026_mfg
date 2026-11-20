# -*- coding: utf-8 -*-
"""[v228-ycand] 退化/边界亲测（直接调 CORE 段里的 RadiusRunRange，绕过 IO 文件格式）。

为什么不用 IO 用例文件：`tools/radius_hostsim.py` 的 7 行 IO 格式**表达不了**
m=0 / n=0（X_HEX 或 Y_HEX 会变成空 token，用例解析会错位），也不允许 by=0。
所以这里按 hostsim 的写法手工填 RadiusCoreArgs，直接调 RadiusRunRange<2,false>。

逐条验证（任务书约束 3）：
  ① m=0、n=0、k=0、r=0、bx=0、by=0、ptr_x[b] 巨大 ⇒ 不崩、不越界、不除零；
  ② 输出缓冲**两端各 32 字节（4 × int64）424242 哨兵**不被改写；另加 512 int64 的
     额外护栏，任何越界写都会被报出来（报告里会注明哪一层触发）；
  ③ row0 == 该槽所属查询 i、row1 ∈ {(-1)} ∪ [0, 池大小)（池大小按各包的语义：
     v228 = m、v218 = n）⇒ 这一条专门抓"忘了把 ptr_x[b] 取模"；
  ④ ptr_x[b] > m 的起点取模：k=1 且坐标全 0 时，row1 直接暴露扫描起点
     （v228 期望 3 = 9 % 6；v218 期望 9 = 老起点）；
  ⑤ 对照组（bx=1, by=1, seg=0）证明探针不是"恒空"。
"""
import hashlib
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'build')
WORK = os.path.join(HERE, '_v228_edge')
SRC = os.path.join(WORK, 'main.cpp')
EXE = os.path.join(WORK, 'edge.exe')
LOG = os.path.join(HERE, '_v228_05_edge.log')
KERNELS = [
    ('v218', os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')),
    ('v228', os.path.join(ROOT, 'ops', 'radius', 'v228-ycand', 'op_kernel', 'radius.cpp')),
]

PRELUDE = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#define __aicore__
#define __gm__
'''

MAIN = r'''
// ---------------- [v228] 退化/边界探针 ----------------
static const int64_t PAD = 4;          // 两端各 4 * 8 B = 32 B 的 424242 哨兵（任务书要求）
static const int64_t SLACK = 512;      // 额外护栏（只在被改写时才报）
static const int64_t UNTOUCHED = 777;
static int g_fail = 0;

struct Exp { int64_t filled; int64_t empty; };   // untouched 恒为 0（每槽必写）

// r1_show: 期望的 row1 序列前几项（-2 = 不检查）
static void run_one(const char *tag, int64_t m, int64_t k, int64_t bx, int64_t by, int64_t n,
                    int64_t q0, int64_t q1, bool seg, bool ign, int64_t esize,
                    Exp exp, const int64_t *r1_show, int64_t nshow, int64_t pool,
                    float r2v) {
    const int64_t E = esize;
    const int64_t tot = 2 * E + 2 * (PAD + SLACK);
    std::vector<int64_t> big((size_t)tot, 424242);
    const int64_t off0 = PAD + SLACK;
    for (int64_t t = 0; t < 2 * E; ++t) big[(size_t)(off0 + t)] = UNTOUCHED;
    // 坐标全 0 ⇒ 任何候选的距离都是 0 <= r2，命中完全由"扫描顺序 + k"决定。
    // 多给 16 行零，防止"忘了取模"的实现越界读直接崩，从而让 row1 越界检查能报出来。
    std::vector<float> xbuf((size_t)((n > 1 ? n : 1) + 16) * 2, 0.0f);
    std::vector<float> ybuf((size_t)((m > 1 ? m : 1) + 16) * 2, 0.0f);
    int64_t pxv[3] = {0, n / 2, n};
    int64_t pyv[3] = {0, m / 2, m};
    if (bx == 0) { pxv[0] = 0; }
    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = by; a.bx = bx; a.n = n;
    a.q0 = q0; a.q1 = q1;
    a.r2 = r2v;
    a.ignSame = ign;
    a.seg = seg;
    a.x = (__gm__ uint8_t *)xbuf.data();
    a.y = (__gm__ uint8_t *)ybuf.data();
    a.px = (__gm__ int64_t *)pxv;
    a.py = (__gm__ int64_t *)pyv;
    a.o0 = big.data() + off0;
    a.o1 = big.data() + off0 + E;
    RadiusRunRange<2, false>(a);

    int64_t filled = 0, empt = 0, untouched = 0, half = 0, badrow0 = 0, badrow1 = 0;
    for (int64_t t = 0; t < E; ++t) {
        const int64_t r0 = big[(size_t)(off0 + t)], r1 = big[(size_t)(off0 + E + t)];
        if (r1 != -1 && (r1 < 0 || r1 >= pool)) ++badrow1;   // 候选下标越出池 ⇒ 起点没取模
        if (r0 != -1 && r0 != t / (k > 0 ? k : 1)) ++badrow0;
        if (r0 == UNTOUCHED && r1 == UNTOUCHED) ++untouched;
        else if (r0 == -1 && r1 == -1) ++empt;
        else if (r0 == -1 || r1 == -1) ++half;
        else ++filled;
    }
    bool canary = false, slack = false;
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(off0 + 2 * E + t)] != 424242) canary = true;
    }
    for (int64_t t = 0; t < PAD + SLACK; ++t) {
        if (big[(size_t)t] != 424242 || big[(size_t)(off0 + 2 * E + t)] != 424242) slack = true;
    }
    bool show_ok = true;
    for (int64_t t = 0; t < nshow && t < E; ++t) {
        if (r1_show[t] != -2 && big[(size_t)(off0 + E + t)] != r1_show[t]) show_ok = false;
    }
    const bool ok = (filled == exp.filled && empt == exp.empty && untouched == 0 &&
                     half == 0 && badrow0 == 0 && badrow1 == 0 && !canary && show_ok);
    if (!ok) ++g_fail;
    printf("  %-22s m=%-2lld n=%-2lld k=%-2lld bx=%-2lld by=%-2lld q=[%lld,%lld) E=%-3lld "
           "填=%-3lld 空=%-3lld 半=%-2lld row0错=%lld row1越界=%lld 哨兵=%s 期望(%lld,%lld)",
           tag, (long long)m, (long long)n, (long long)k, (long long)bx, (long long)by,
           (long long)q0, (long long)q1, (long long)E, (long long)filled, (long long)empt,
           (long long)half, (long long)badrow0, (long long)badrow1,
           canary ? "改了" : "OK", (long long)exp.filled, (long long)exp.empty);
    if (nshow > 0 && E > 0) {
        printf("  %-22s row1[0..%lld] =", "", (long long)(nshow < E ? nshow : E) - 1);
        for (int64_t t = 0; t < nshow && t < E; ++t) {
            printf(" %lld", (long long)big[(size_t)(off0 + E + t)]);
        }
        printf("  期望 %s", show_ok ? "一致" : "不一致!");
    }
    if (slack) printf("  [额外护栏被改：越界超过 32 B]");
    printf("  %s\n", ok ? "OK" : "FAIL");
}

int main() {
    const char *K = __KNAME__;
    const bool v228 = (strcmp(K, "v228") == 0);
    printf("==== kernel = %s   (池大小 v228 = m，v218 = n) ====\n", K);

    printf("-- 1) m = 0：没有查询，但强行让区间 [0,1) 跑（除零探针：xe = 0 时 xb %% xe 若没守卫就 SIGFPE）--\n");
    {
        const int64_t sh0[] = {-2};
        run_one("m=0 强制区间[0,1)", 0, 4, 2, 2, 10, 0, 1, true, true, 4,
                v228 ? Exp{0, 4} : Exp{4, 0}, sh0, 0, v228 ? 0 : 10, 1.0f);
    }
    printf("-- 2) n = 0：x 没有点（bx=0 ⇒ seg=0），v228 的池与 x 无关 ⇒ 应当填满 --\n");
    {
        const int64_t sh228[] = {0, 1, 2, 3};
        const int64_t sh218[] = {-1, -1, -1, -1};
        run_one("n=0 (bx=0 seg=0)", 5, 4, 0, 1, 0, 0, 5, false, false, 20,
                v228 ? Exp{20, 0} : Exp{0, 20}, v228 ? sh228 : sh218, 4, v228 ? 5 : 0, 1.0f);
    }
    printf("-- 3) k = 0：E = 0，一个槽都没有 --\n");
    {
        const int64_t sh0[] = {-2};
        run_one("k=0", 4, 0, 2, 2, 10, 0, 4, true, false, 0, Exp{0, 0}, sh0, 0, 4, 1.0f);
    }
    printf("-- 4) r = 0（r2 = 0）：一律无命中，全 (-1,-1) --\n");
    {
        const int64_t sh0[] = {-2};
        run_one("r2=0", 5, 3, 2, 2, 10, 0, 5, true, false, 15, Exp{0, 15}, sh0, 0,
                v228 ? 5 : 10, 0.0f);
    }
    printf("-- 5) bx = 0 但 seg=1：批号恒越界 ⇒ 空扫描（xe = 0，再次压取模守卫）--\n");
    {
        const int64_t sh0[] = {-2};
        run_one("bx=0 seg=1", 4, 4, 0, 2, 10, 0, 4, true, true, 16, Exp{0, 16}, sh0, 0,
                v228 ? 4 : 10, 1.0f);
    }
    printf("-- 6) by = 0：批号无从二分 ⇒ b=0（v228/v218 都按 px[0] 起扫，应填满）--\n");
    {
        const int64_t sh0[] = {-2};
        run_one("by=0", 5, 2, 2, 0, 10, 0, 5, true, false, 10, Exp{10, 0}, sh0, 0,
                v228 ? 5 : 10, 1.0f);
    }
    printf("-- 7) ptr_x[b] > m：起点必须取模（k=1、坐标全 0 ⇒ row1 就是起点）--\n");
    {
        // b=0 的查询（i=0,1,2）px[0]=0 ⇒ 起点 0；b=1 的查询（i=3,4,5）px[1]=9
        // v228：9 % 6 = 3 ⇒ row1 = 3；v218：起点仍是 9 ⇒ row1 = 9。
        const int64_t sh228[] = {0, 0, 0, 3, 3, 3};
        const int64_t sh218[] = {0, 0, 0, 9, 9, 9};
        run_one("px[b]=9 > m=6", 6, 1, 2, 2, 18, 0, 6, true, false, 6, Exp{6, 0},
                v228 ? sh228 : sh218, 6, v228 ? 6 : 18, 1.0f);
    }
    printf("-- 8) ptr_x[b] 巨大（1e15）：取模后不越界、不崩 --\n");
    {
        const int64_t sh0[] = {0, 0, 0, 0};
        std::vector<float> xb((size_t)(8 + 16) * 2, 0.0f);
        std::vector<float> yb((size_t)(4 + 16) * 2, 0.0f);
        int64_t pxv[3] = {0, (int64_t)1000000000000000LL, 8};
        int64_t pyv[3] = {0, 2, 4};
        const int64_t E = 4;                       // m=4, k=1
        const int64_t off0 = PAD + SLACK;
        std::vector<int64_t> big((size_t)(2 * E + 2 * (PAD + SLACK)), 424242);
        for (int64_t t = 0; t < 2 * E; ++t) big[(size_t)(off0 + t)] = UNTOUCHED;
        RadiusCoreArgs a;
        a.m = 4; a.k = 1; a.by = 2; a.bx = 2; a.n = 8;
        a.q0 = 0; a.q1 = 4; a.r2 = 1.0f; a.ignSame = false; a.seg = true;
        a.x = (__gm__ uint8_t *)xb.data();
        a.y = (__gm__ uint8_t *)yb.data();
        a.px = (__gm__ int64_t *)pxv;
        a.py = (__gm__ int64_t *)pyv;
        a.o0 = big.data() + off0;
        a.o1 = big.data() + off0 + E;
        RadiusRunRange<2, false>(a);
        int64_t filled = 0, badrow1 = 0;
        bool show_ok = true;
        for (int64_t t = 0; t < E; ++t) {
            const int64_t r0 = big[(size_t)(off0 + t)], r1 = big[(size_t)(off0 + E + t)];
            if (r0 >= 0 && r1 >= 0) ++filled;
            if (r1 != -1 && (r1 < 0 || r1 >= 4)) ++badrow1;
            if (t < 4 && sh0[t] != -2 && r1 != sh0[t]) show_ok = false;
        }
        bool canary = false;
        for (int64_t t = 0; t < PAD; ++t) {
            if (big[(size_t)t] != 424242 || big[(size_t)(off0 + 2 * E + t)] != 424242) canary = true;
        }
        const bool ok = (filled == 4 && badrow1 == 0 && !canary && show_ok);
        if (!ok) ++g_fail;
        printf("  %-22s m=4 n=8 k=1 bx=2 by=2 q=[0,4) E=4 填=%lld row1越界=%lld 哨兵=%s"
               "  row1 = %lld %lld %lld %lld 期望全 0  %s\n",
               "px[b]=1e15", (long long)filled, (long long)badrow1,
               canary ? "改了" : "OK",
               (long long)big[(size_t)(off0 + 4)], (long long)big[(size_t)(off0 + 5)],
               (long long)big[(size_t)(off0 + 6)], (long long)big[(size_t)(off0 + 7)],
               ok ? "OK" : "FAIL");
    }
    printf("-- 9) 对照组 bx=1 by=1 seg=0：两包都该填满（证明探针不是恒空）--\n");
    {
        const int64_t sh0[] = {-2};
        run_one("bx=1 by=1 seg=0", 5, 4, 1, 1, 10, 0, 5, false, false, 20, Exp{20, 0},
                sh0, 0, v228 ? 5 : 10, 1.0f);
    }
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
        buf.append('kernel md5 = %s  %d B' % (md5(kpath), os.path.getsize(kpath)))
        buf.append('compile: g++ -std=c++14 -O1 -Wall -Wextra   rc=%d' % p.returncode)
        if p.returncode != 0:
            buf.append(p.stderr[-4000:])
            buf.append('EDGE RESULT: COMPILE FAIL')
            buf.append('')
            continue
        if p.stderr.strip():
            buf.append('--- 编译告警 ---')
            buf.append(p.stderr.strip()[-2000:])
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
    buf.append('    故 UB 证据用三源：① 整数除零在 x86 上直接 SIGFPE ⇒ rc≠0；')
    buf.append('    ② 输出缓冲两端各 32 B（4 × int64）424242 哨兵抓越界写（另加 512 int64 护栏）；')
    buf.append('    ③ row1 必须落在 {(-1)} ∪ [0, 池大小)，池大小按各包语义（v228 = m、v218 = n）。')
    text = '\n'.join(buf) + '\n'
    assert '\r' not in text
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print(text)
    print('WROTE', LOG)


if __name__ == '__main__':
    main()
