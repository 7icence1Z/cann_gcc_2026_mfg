# -*- coding: utf-8 -*-
"""[v227] C 组：退化 shape 亲测（直接按 hostsim 的写法构造 RadiusCoreArgs 调 RadiusRunRange）。

IO 用例文件格式表达不了的输入（bx=0 / ptr 只有 1 项 / by=0 / k=0 / m=0 / n=0 / i 超出 ptr_x 尾）
在 cell_diff 与 A/B 里都进不去，这里直连核心函数验证四件事：
  ① 不崩：rc == 0（整数除零在 x86 上直接 SIGFPE ⇒ rc≠0；段错误同理）；
  ② 不越界写：输出缓冲两端各 64 个 424242 哨兵一个字节都不许被改；
  ③ 不写半空槽：row0/row1 要么都填、要么都是 (-1,-1)；
  ④ 语义退化符合预期：空池 ⇒ 全 (-1,-1)；by==0 ⇒ **不剔除**（self 仍被列出）；
     by>0 ⇒ 剔除生效（self 不在列表里）；r2==0 ⇒ 全 (-1,-1)；k==0 ⇒ 一个字节都不写。
"""
import hashlib
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, 'build')
WORK = os.path.join(HERE, '_v227_edge')
SRC = os.path.join(WORK, 'main.cpp')
EXE = os.path.join(WORK, 'edge.exe')
LOG = os.path.join(HERE, '_v227_edge.log')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v227-pxbatchk', 'op_kernel', 'radius.cpp')

PRELUDE = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <cstdlib>
#include <vector>
#include <limits>
#define __aicore__
#define __gm__
'''

MAIN = r'''
// ---------------- [v227] 退化 shape 探针 ----------------
static const int64_t PAD = 64;
static const int64_t UNTOUCHED = 777;
static const int64_t SENT = 424242;
static int g_fail = 0;

// exp_self: 0 = 不检查； 1 = 查询 0 的 self(j=0) 必须**在**槽里； -1 = 必须**不在**
static void run_one(const char *tag, int64_t m, int64_t k, int64_t bx, int64_t by, int64_t n,
                    int64_t q0, int64_t q1, bool seg, bool ign, float r2,
                    const int64_t *px, int64_t pxlen, const int64_t *py, int64_t pylen,
                    int64_t exp_filled, int64_t exp_empty, int exp_self, const char *why) {
    const int64_t E = m * k;
    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), SENT);
    for (int64_t t = 0; t < 2 * E; ++t) big[(size_t)(PAD + t)] = UNTOUCHED;
    // 坐标全 0 ⇒ 池里每个点的 d2 都是 0 ⇒ 命中集合 = 整个池（便于推断期望值）
    std::vector<float> xbuf((size_t)(n > 1 ? n * 2 : 2), 0.0f);
    std::vector<float> ybuf((size_t)(m > 1 ? m * 2 : 2), 0.0f);
    int64_t pxs[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    int64_t pys[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    for (int64_t t = 0; t < pxlen && t < 8; ++t) pxs[t] = px[t];
    for (int64_t t = 0; t < pylen && t < 8; ++t) pys[t] = py[t];

    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = by; a.bx = bx; a.n = n;
    a.q0 = q0; a.q1 = q1; a.r2 = r2;
    a.ignSame = ign;
    a.seg = seg;
    a.x = (__gm__ uint8_t *)xbuf.data();
    a.y = (__gm__ uint8_t *)ybuf.data();
    a.px = (__gm__ int64_t *)pxs;
    a.py = (__gm__ int64_t *)pys;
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
    bool oob = false;
    for (int64_t t = 0; t < PAD; ++t) {
        if (big[(size_t)t] != SENT || big[(size_t)(2 * E + PAD + t)] != SENT) {
            oob = true;
            break;
        }
    }
    // 查询 0 的 self（x 全 0 ⇒ j = 0 与 self 同坐标，但 self 的 j 就是 q0）
    bool self_in = false;
    if (k > 0 && m > 0) {
        for (int64_t c = 0; c < k; ++c) {
            if (big[(size_t)(PAD + E + c)] == q0) { self_in = true; }
        }
    }
    bool self_ok = true;
    if (exp_self == 1) self_ok = self_in;
    if (exp_self == -1) self_ok = !self_in;
    const bool ok = (filled == exp_filled && empt == exp_empty && half == 0 && !oob &&
                     self_ok && !(exp_filled > 0 && untouched > 0));
    if (!ok) ++g_fail;
    printf("  %-22s m=%-2lld k=%-3lld bx=%-2lld by=%-2lld n=%-2lld seg=%d ign=%d r2=%-4.1f "
           "E=%-4lld 填充=%-4lld 空=%-4lld 未写=%-3lld 半空=%lld 越界=%s self=%s "
           "期望(填充=%lld,空=%lld,self=%d) %s\n",
           tag, (long long)m, (long long)k, (long long)bx, (long long)by, (long long)n,
           (int)seg, (int)ign, (double)r2, (long long)E, (long long)filled,
           (long long)empt, (long long)untouched, (long long)half, oob ? "!!" : "无",
           self_in ? "在" : "不在", (long long)exp_filled, (long long)exp_empty, exp_self,
           ok ? "OK" : "FAIL");
    printf("        %s\n", why);
}

int main() {
    printf("==== kernel = %s ====\n", __KVER__);
    const int64_t P0[] = {0, 0};            // bx = 0（ptr_x 只有 1 项）
    const int64_t P2[] = {0, 3, 6};         // bx = 2
    const int64_t P3[] = {0, 2, 4, 6};      // bx = 3
    const int64_t PN[] = {0, 10};           // bx = 1, n = 10
    const int64_t PY1[] = {0, 6};           // by = 1
    const int64_t PY2[] = {0, 3, 6};        // by = 2
    const int64_t PYH[] = {0, 5, 10};       // by = 2, m = 10
    const int64_t PY0[] = {0};              // by = 0（ptr_y 只有 1 项）
    const int64_t PY00[] = {};

    printf("-- 1) bx=1, by=2（x 单批、y 多批） --\n");
    run_one("bx=1 by=2 seg=0", 10, 4, 1, 2, 10, 0, 10, false, true, 1.0f,
            PN, 2, PYH, 3, 40, 0, -1,
            "真机 seg=(bx>1)=0；池=10，剔除 self ⇒ 每查询 min(10-1,4)=4");
    run_one("bx=1 by=2 seg=1(不一致)", 10, 4, 1, 2, 10, 0, 10, true, true, 1.0f,
            PN, 2, PYH, 3, 40, 0, -1,
            "把 seg 强行置 1（b=0<bx=1 ⇒ xb=px[0]=0,xe=n）⇒ 与上一行同为满填");

    printf("-- 2) bx>1, by=1（剔除基准只有 1 组） --\n");
    run_one("bx=3 by=1 k=8", 6, 8, 3, 1, 6, 0, 6, true, true, 1.0f,
            P3, 4, PY1, 2, 34, 14, -1,
            "b=0 的查询剔除 self（5 填充）；b>=1 时 b>=by ⇒ 不剔除（6 填充）⇒ 2*5+4*6=34");

    printf("-- 3) bx>by（b 可能 >= by ⇒ 不许读 py[b]） --\n");
    run_one("bx=3 by=2 k=8", 6, 8, 3, 2, 6, 0, 6, true, true, 1.0f,
            P3, 4, PY2, 3, 32, 16, -1,
            "b=0:剔 self, b=1:剔 j=i-1(b=2 起 yb/xb 错位但仍在界内), b=2:不剔 ⇒ 2*(5+5+6)=32");

    printf("-- 4) ptr_y 只有 1 项（by=0）⇒ 退化成「不剔除」 --\n");
    run_one("by=0 ign=1", 6, 8, 3, 0, 6, 0, 6, true, true, 1.0f,
            P3, 4, PY0, 1, 36, 12, 1,
            "by=0 ⇒ 不读 py、不剔除 ⇒ 每查询整池 6 个 + 2 个空槽，self 仍被列出");
    run_one("by=0 空指针也不读", 6, 8, 3, 0, 6, 0, 6, true, true, 1.0f,
            P3, 4, PY00, 0, 36, 12, 1,
            "pylen=0（内部缓冲仍合法）⇒ 与上一行逐位相同");

    printf("-- 5) bx=0（ptr_x 只有 1 项） --\n");
    run_one("bx=0 seg=0", 3, 4, 0, 2, 6, 0, 3, false, true, 1.0f,
            P0, 2, PY2, 3, 12, 0, -1,
            "seg=0 ⇒ xb=0,xe=n（真机形态）⇒ 满填；b 恒 0，pyOk 用 by 判 ⇒ 剔除仍然生效");
    run_one("bx=0 seg=1", 3, 4, 0, 2, 6, 0, 3, true, true, 1.0f,
            P0, 2, PY2, 3, 0, 12, 0,
            "seg=1 且 b=0 >= bx=0 ⇒ xb=xe=0 ⇒ 空池，全 (-1,-1)，不越界");

    printf("-- 6) 查询号超出 ptr_x 尾（i >= ptr_x[bx]） --\n");
    run_one("m=10 > n=6", 10, 4, 2, 2, 6, 0, 10, true, false, 1.0f,
            P2, 3, PY2, 3, 40, 0, 0,
            "b 钳到 bx-1=1 ⇒ xb=px[1]=3、池=6 ⇒ 每查询 4 填充；不越界");
    run_one("m > n, k=4 空池?" , 10, 4, 2, 2, 6, 0, 10, true, true, 1.0f,
            P2, 3, PY2, 3, 40, 0, 0,
            "同上但 ign=1：pyOk 决定是否剔除，恒在界内 ⇒ 仍是 4 填充/查询");

    printf("-- 7) k=0 / m=0 / q 区间为空 --\n");
    run_one("k=0", 4, 0, 2, 2, 10, 0, 4, true, true, 1.0f,
            P0, 2, PY2, 3, 0, 0, 0,
            "E=0 ⇒ 一个元素都不写（早退由 Process 的 k==0 守卫 + 槽循环 cnt<0 双保险）");
    run_one("m=0", 0, 4, 2, 2, 10, 0, 0, true, true, 1.0f,
            P0, 2, PY2, 3, 0, 0, 0,
            "无查询 ⇒ 什么都不写（真机由 Process 的 m<=0 守卫早退）");
    run_one("q0==q1", 4, 4, 2, 2, 10, 2, 2, true, true, 1.0f,
            P0, 2, PY2, 3, 0, 0, 0, "空区间 ⇒ 什么都不写");

    printf("-- 8) r2 == 0 / n == 0 --\n");
    run_one("r2=0", 3, 4, 3, 2, 6, 0, 3, true, true, 0.0f,
            P3, 4, PY2, 3, 0, 12, 0,
            "r<=0 ⇒ 题面要求整段 (-1,-1)；分派条件 r2>0 不成立 ⇒ 走扫描路径且不扫");
    run_one("n=0", 3, 2, 1, 2, 0, 0, 3, false, true, 1.0f,
            PN, 2, PY2, 3, 0, 6, 0, "空点集 ⇒ 空池，全 (-1,-1)");

    printf("-- 9) k > 128 的退化路径（k=200） --\n");
    run_one("k=200 退化", 2, 200, 1, 1, 4, 0, 2, false, false, 1.0f,
            P3, 2, PY1, 2, 8, 392, 0,
            "k>kRadiusDistCap ⇒ 退回 v218 扫描序前 K；池 4 ⇒ 每查询 4 填充 + 196 空");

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
        return hashlib.md5(fh.read()).hexdigest()


def main():
    os.makedirs(WORK, exist_ok=True)
    buf = []
    buf.append('=' * 78)
    buf.append('[v227] C 组：退化 shape（直连 RadiusRunRange；32 字节级 424242 哨兵）')
    buf.append('kernel = %s' % KERNEL)
    buf.append('kernel md5 = %s  bytes = %d' % (md5(KERNEL), os.path.getsize(KERNEL)))
    with io.open(SRC, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(PRELUDE + core_of(KERNEL) + MAIN.replace('__KVER__', '"v227"'))
    cmd = ['g++', '-std=c++14', '-O1', '-g', '-Wall', '-Wextra', '-o', EXE, SRC]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace')
    buf.append('compile: g++ -std=c++14 -O1 -Wall -Wextra   rc=%d' % p.returncode)
    if p.returncode != 0:
        buf.append(p.stderr[-4000:])
        buf.append('EDGE RESULT: COMPILE FAIL')
    else:
        if p.stderr.strip():
            buf.append('--- 编译告警 ---')
            buf.append(p.stderr.strip())
        q = subprocess.run([EXE], capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        buf.append('run rc=%d' % q.returncode)
        buf.append(q.stdout.rstrip())
        if q.returncode != 0 and 'FAIL' not in q.stdout:
            buf.append('!! 非 0 退出且没有断言失败行 ⇒ 疑似崩溃（除零 SIGFPE / 越界段错误）')
            if q.stderr.strip():
                buf.append(q.stderr.strip()[-2000:])
    buf.append('')
    buf.append('注：本机 MinGW 无 libasan/libubsan（ld: cannot find -lasan / -lubsan），')
    buf.append('    故 UB 证据用两条：① 整数除零在 x86 上直接 SIGFPE ⇒ rc≠0；')
    buf.append('    ② 输出缓冲两端各 64 个 424242 哨兵抓越界写。')
    text = '\n'.join(buf) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print(text)
    print('WROTE', LOG)


if __name__ == '__main__':
    main()
