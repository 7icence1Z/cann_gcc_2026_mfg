# -*- coding: utf-8 -*-
"""v273 验收装置 v2：走**真实入口 Process()**，按用户 19:0x 的判据重做。

v1 装置的两个盲点（被用户从完整 kernel 入口复现出来）：
  ① BUF 强制 64 B 对齐 ⇒ 基址偏 8 B 时"切点落在行中间"完全看不见；
  ② 用"跨核累积缓冲区的前后差分"认写者 ⇒ 两个核写同一个值（-1/-1 最常见）时只记到一次，
     重复写被吃掉。

v2 装置：
  1. 输出指针按**真实绝对偏移** 0/8/…/56 B 逐个构造（八个 int64 相位）；
  2. **每核前把整块重新灌哨兵**，只跑该核 ⇒ 槽被改过 = 该核写过，与写进去的值无关；
  3. 缓存行按**绝对地址** 64 B 对齐分桶（不是按张量内相对偏移）；
  4. 文本注入 `++g_scan;` 统计每核扫了多少条查询（用户度量：旧包 M=75,K=32,39 块 ≤2 条）；
  5. 断言：无漏槽 / 每槽恰一写者 / 每行恰一核 / 无越界 / 与 bn=1 逐位相同 /
     bn=1 在八个偏移下逐位相同（顺带验快路与慢路等价）/ 每核查询数不超过份额+4。
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'build')
BEGIN = '// ======== [CORE-BEGIN] ========'
ENDMK = 'template <typename DT_X>'

HARNESS_HEAD = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <vector>
#include <algorithm>
#define __aicore__
#define __gm__
typedef uint8_t *GM_ADDR;
static int64_t g_bn = 1;
static int64_t g_bid = 0;
static int64_t GetBlockNum() { return g_bn; }
static int64_t GetBlockIdx() { return g_bid; }
#include "radius_tiling.h"

static long g_scan = 0;          // 文本注入：每次调用扫描器 +1

// ===================== 以下为算子 [CORE-BEGIN]..Process() 原样代码 =====================
// 抽段起点在 `namespace {` 内部，这里补上开括号（body 尾部自带 `}  // namespace`）
namespace {
'''

HARNESS_MAIN = r'''
// ===================== 以下为验收装置 =====================
static const int64_t SENT = 0x1234567890ABCDEFLL;
static const int64_t CANARY = 0x0FEDCBA987654321LL;
static const int64_t MAXSLOT = 8192;

static std::vector<int64_t> g_arena;
static int64_t *g_out = 0;

static int64_t g_M, g_K, g_N, g_E, g_D, g_BX, g_BY;
static std::vector<float> g_x, g_y;
static std::vector<int64_t> g_px, g_py;
static RadiusTilingData g_td;

static void make_data(unsigned seed) {
    g_x.assign((size_t)(g_N * g_D), 0.0f);
    g_y.assign((size_t)(g_M * g_D), 0.0f);
    srand(seed);
    for (size_t i = 0; i < g_x.size(); ++i) g_x[i] = (float)rand() / (float)RAND_MAX;
    for (size_t i = 0; i < g_y.size(); ++i) g_y[i] = (float)rand() / (float)RAND_MAX;
    g_px.resize((size_t)g_BX + 1);
    g_py.resize((size_t)g_BY + 1);
    for (int64_t b = 0; b <= g_BX; ++b) g_px[(size_t)b] = g_N * b / g_BX;
    for (int64_t b = 0; b <= g_BY; ++b) g_py[(size_t)b] = g_M * b / g_BY;
}

static void mk_tiling() {
    memset(&g_td, 0, sizeof(g_td));
    g_td.n = (uint32_t)g_N; g_td.m = (uint32_t)g_M; g_td.d = (uint32_t)g_D; g_td.k = (uint32_t)g_K;
    g_td.bx = (uint32_t)g_BX; g_td.by = (uint32_t)g_BY;
    g_td.isFp16 = 0; g_td.ignoreSame = 0;
    g_td.r = 0.5f; g_td.r2 = 0.25f;
}

// 把输出指针摆到**绝对**偏移 = shift（必须是 8 的倍数）
static void set_shift(int64_t shift) {
    if ((int64_t)g_arena.size() < MAXSLOT + 32) { g_arena.assign((size_t)(MAXSLOT + 32), 0); }
    uintptr_t base = (uintptr_t)g_arena.data();
    int64_t cur = (int64_t)(base % 64);
    int64_t delta = ((shift - cur) % 64 + 64) % 64;
    g_out = g_arena.data() + delta / 8;
    if ((int64_t)(((uintptr_t)g_out) % 64) != shift) { printf("SHIFT_SETUP_FAIL\n"); exit(9); }
}

static void fill_sent() {
    for (int64_t i = 0; i < 2 * g_E; ++i) { g_out[i] = SENT; }
    for (int64_t i = 2 * g_E; i < 2 * g_E + 8; ++i) { g_out[i] = CANARY; }
}

static void run_core(int64_t bn, int64_t bid) {
    KernelRadius<float> op;
    op.Init((GM_ADDR)g_x.data(), (GM_ADDR)g_y.data(), (GM_ADDR)g_px.data(), (GM_ADDR)g_py.data(),
            (GM_ADDR)g_out);
    op.SetTiling(g_td);
    g_bn = bn;
    g_bid = bid;
    op.Process();
}

static uint64_t fnv(const int64_t *p, int64_t n) {
    uint64_t h = 1469598103934665603ULL;
    const unsigned char *b = (const unsigned char *)p;
    for (int64_t i = 0; i < n * 8; ++i) { h ^= (uint64_t)b[i]; h *= 1099511628211ULL; }
    return h;
}

int main(int argc, char **argv) {
    if (argc < 9) { printf("need m k n d bx by bn seed\n"); return 2; }
    g_M = atoll(argv[1]); g_K = atoll(argv[2]); g_N = atoll(argv[3]);
    g_D = atoll(argv[4]); g_BX = atoll(argv[5]); g_BY = atoll(argv[6]);
    const int64_t BN = atoll(argv[7]); unsigned seed = (unsigned)atoll(argv[8]);
    g_E = g_M * g_K;
    if (2 * g_E + 16 > MAXSLOT) { printf("ARENA_TOO_SMALL\n"); return 2; }
    make_data(seed);
    mk_tiling();

    // ---- 参考：基址对齐、单核 ----
    set_shift(0);
    fill_sent();
    g_scan = 0;
    run_core(1, 0);
    std::vector<int64_t> ref(g_out, g_out + 2 * g_E);
    int64_t ref_missing = 0;
    for (int64_t i = 0; i < 2 * g_E; ++i) { if (ref[(size_t)i] == SENT) { ++ref_missing; } }
    const uint64_t refhash = fnv(g_out, 2 * g_E);
    printf("CFG m=%lld k=%lld bn=%lld e=%lld bytes=%lld\n",
           (long long)g_M, (long long)g_K, (long long)BN, (long long)g_E, (long long)(2 * g_E * 8));
    printf("REF_MISSING %lld\n", (long long)ref_missing);
    printf("REFHASH %016llx\n", (unsigned long long)refhash);

    // ---- 八个 int64 基址相位逐个验 ----
    std::vector<int> wcnt((size_t)(2 * g_E), 0);
    std::vector<int> winner((size_t)(2 * g_E), -1);
    std::vector<int64_t> wval((size_t)(2 * g_E), 0);
    std::vector<int64_t> fin((size_t)(2 * g_E), 0);
    const int64_t nlines = (2 * g_E * 8 + 64) / 64 + 2;
    std::vector<int> linew((size_t)nlines, -1);
    const int64_t baseline = (int64_t)(((uintptr_t)g_out) >> 6);

    for (int si = 0; si < 8; ++si) {
        const int64_t shift = si * 8;
        set_shift(shift);

        // (0) bn=1 在该偏移下重跑：与参考逐位相同 ⇒ 快路/慢路语义一致
        fill_sent();
        g_scan = 0;
        run_core(1, 0);
        int64_t refdiff = 0, refmiss2 = 0;
        for (int64_t i = 0; i < 2 * g_E; ++i) {
            if (g_out[i] != ref[(size_t)i]) { ++refdiff; }
            if (g_out[i] == SENT) { ++refmiss2; }
        }
        const uint64_t rh = fnv(g_out, 2 * g_E);

        // (1) 逐核独立跑：每核前重新灌哨兵
        std::fill(wcnt.begin(), wcnt.end(), 0);
        std::fill(winner.begin(), winner.end(), -1);
        std::fill(linew.begin(), linew.end(), -1);
        int64_t active = 0, oob = 0, maxscan = 0, totalscan = 0;
        for (int64_t bid = 0; bid < BN; ++bid) {
            fill_sent();
            g_scan = 0;
            run_core(BN, bid);
            if (g_scan > maxscan) { maxscan = g_scan; }
            totalscan += g_scan;
            for (int64_t i = 2 * g_E; i < 2 * g_E + 8; ++i) { if (g_out[i] != CANARY) { ++oob; } }
            bool any = false;
            for (int64_t i = 0; i < 2 * g_E; ++i) {
                if (g_out[i] != SENT) {
                    ++wcnt[(size_t)i];
                    if (wcnt[(size_t)i] == 1) { winner[(size_t)i] = (int)bid; wval[(size_t)i] = g_out[i]; }
                    any = true;
                }
            }
            if (any) { ++active; }
        }

        // (2) 汇总
        int64_t missing = 0, multi = 0, diff = 0;
        for (int64_t i = 0; i < 2 * g_E; ++i) {
            if (wcnt[(size_t)i] == 0) { ++missing; }
            if (wcnt[(size_t)i] > 1) { ++multi; }
            fin[(size_t)i] = (wcnt[(size_t)i] == 1) ? wval[(size_t)i] : 0;
            if (fin[(size_t)i] != ref[(size_t)i]) { ++diff; }
        }
        // (3) 绝对 64 B 行上的写者数
        int64_t shared = 0, linetotal = 0;
        for (int64_t i = 0; i < 2 * g_E; ++i) {
            if (winner[(size_t)i] < 0) { continue; }
            int64_t ln = (int64_t)(((uintptr_t)(g_out + i)) >> 6) - baseline;
            if (ln < 0 || ln >= nlines) { continue; }
            int &w = linew[(size_t)ln];
            if (w == -1) { w = winner[(size_t)i]; }
            else if (w != -2 && w != winner[(size_t)i]) { w = -2; }
        }
        for (int64_t ln = 0; ln < nlines; ++ln) {
            if (linew[(size_t)ln] == -2) { ++shared; }
            if (linew[(size_t)ln] != -1) { ++linetotal; }
        }

        printf("SHIFT %lld MISSING %lld MULTI %lld SHARED %lld LINES %lld ACTIVE %lld DIFF %lld OOB %lld MAXSCAN %lld TOTALSCAN %lld REFDIFF %lld REFMISS %lld REFHASH %016llx\n",
               (long long)shift, (long long)missing, (long long)multi, (long long)shared,
               (long long)linetotal, (long long)active, (long long)diff, (long long)oob,
               (long long)maxscan, (long long)totalscan, (long long)refdiff, (long long)refmiss2,
               (unsigned long long)rh);
    }
    return 0;
}
'''


def extract(pkg):
    path = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    raw = open(path, 'rb').read().decode('utf-8')
    return raw[raw.index(BEGIN):raw.index(ENDMK)], path


def instrument(body, pkg):
    """在扫描器调用前插 `++g_scan;`，用来数每核扫了几条查询。"""
    pat = re.compile(r'(\n(\s*))RadiusScanQuery<DD, FP16>\(i, xb, xe, yb,')
    new, n = pat.subn(r'\1++g_scan;\1RadiusScanQuery<DD, FP16>(i, xb, xe, yb,', body)
    assert n == 1, '%s: 注入点命中 %d 次（应为 1）' % (pkg, n)
    return new


def build(pkg, exe):
    body, path = extract(pkg)
    body = instrument(body, pkg)
    cpp = os.path.join(BUILD, '_acc_v273_%s.cpp' % pkg)
    with open(cpp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(HARNESS_HEAD)
        f.write(body)
        f.write('\n')
        f.write(HARNESS_MAIN)
    inc = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel')
    r = subprocess.run(['g++', '-O2', '-std=c++17', '-I', inc, cpp, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr[:4000])
        raise SystemExit('编译失败：%s' % pkg)
    return cpp, path


CFGS = [
    (40, 4, 200, 3, 1, 1, 20),     # 用户点名的 M=40,K=4
    (40, 4, 200, 3, 1, 1, 40),
    (41, 5, 200, 3, 1, 1, 40),     # 用户点名的 M=41,K=5
    (75, 32, 200, 3, 1, 1, 39),    # 用户实测"一核扫 75 条"的那一格
    (75, 32, 200, 3, 1, 1, 20),
    (40, 8, 200, 3, 1, 1, 40),     # k%8==0 ⇒ 基址对齐时走快路
    (41, 8, 200, 3, 1, 1, 20),
    (40, 4, 200, 3, 2, 2, 40),     # 打开 seg 分支（闭窗）
    (41, 5, 200, 2, 1, 1, 40),     # D=2
    (4, 1, 50, 2, 1, 1, 20),       # 退化：2E=4 槽 = 1 条行
    (2, 1, 10, 2, 1, 1, 40),
]


def run(exe, cfg, seed=7):
    args = [exe] + [str(v) for v in cfg] + [str(seed)]
    r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        raise SystemExit('装置运行失败 %s: %s %s' % (cfg, r.stdout, r.stderr[:2000]))
    head = {}
    rows = []
    for ln in r.stdout.strip().split('\n'):
        if ln.startswith('SHIFT '):
            parts = ln.split()
            d = {}
            for i in range(0, len(parts) - 1, 2):
                d[parts[i]] = parts[i + 1]
            rows.append(d)
        else:
            k, _, v = ln.partition(' ')
            head[k] = v
    return head, rows


def main():
    pkgs = ['v202-faithful', 'v273-v202-lineowner']
    exes = {}
    for p in pkgs:
        exe = os.path.join(BUILD, '_acc_v273_%s.exe' % p)
        cpp, _ = build(p, exe)
        exes[p] = exe
        print('编译 ok：%-22s → %s' % (p, os.path.basename(cpp)))

    print('\n每行 = 一个 (包, 配置, 基址偏移)。共享行按**绝对** 64 B 行统计。')
    print('%-22s %-22s %6s %7s %7s %7s %7s %7s %6s' %
          ('包', '配置(m,k,d,bx,by,bn)', '偏移B', '漏槽', '重复写', '共享行', '越界', '每核最多', '活动核'))
    print('-' * 108)
    data = {}
    ok = True
    for p in pkgs:
        for cfg in CFGS:
            head, rows = run(exes[p], cfg)
            short = '(%d,%d,%d,%d,%d,%d)' % (cfg[0], cfg[1], cfg[3], cfg[4], cfg[5], cfg[6])
            for d in rows:
                print('%-22s %-22s %6s %7s %7s %7s %7s %7s %6s' % (
                    p, short, d['SHIFT'], d['MISSING'], d['MULTI'], d['SHARED'],
                    d['OOB'], d['MAXSCAN'], d['ACTIVE']))
            data[(p, cfg)] = (head, rows)

    print('\n断言：')
    m_of = {cfg: cfg[0] for cfg in CFGS}
    bn_of = {cfg: cfg[6] for cfg in CFGS}
    for p in pkgs:
        for cfg in CFGS:
            head, rows = data[(p, cfg)]
            m, bn = m_of[cfg], bn_of[cfg]
            quota = (m + bn - 1) // bn if bn > 0 else m
            if head['REF_MISSING'] != '0':
                print('  FAIL %s %s 单核参考就漏槽 %s' % (p, cfg, head['REF_MISSING']))
                ok = False
            refhash0 = None
            for d in rows:
                tag = '%s %s 偏移%s' % (p, cfg, d['SHIFT'])
                # (a) 无漏槽
                if d['MISSING'] != '0':
                    print('  FAIL %s 漏槽 %s' % (tag, d['MISSING'])); ok = False
                # (b) 每槽恰一个写者（值与值相同也算重复）
                if d['MULTI'] != '0':
                    print('  FAIL %s 重复写 %s' % (tag, d['MULTI'])); ok = False
                # (c) 每条绝对缓存行恰一个写核（只对 v273 断言；v202 的共享行正是待修机制）
                if p != 'v202-faithful' and d['SHARED'] != '0':
                    print('  FAIL %s 共享行 %s' % (tag, d['SHARED'])); ok = False
                # (d) 无越界
                if d['OOB'] != '0':
                    print('  FAIL %s 越界 %s' % (tag, d['OOB'])); ok = False
                # (e) 组装结果 == 单核参考
                if d['DIFF'] != '0':
                    print('  FAIL %s 与单核差 %s' % (tag, d['DIFF'])); ok = False
                # (f) 单核在任意基址偏移下与参考逐位相同（快路/慢路等价）
                if d['REFDIFF'] != '0' or d['REFMISS'] != '0':
                    print('  FAIL %s 单核在该偏移下变了（REFDIFF %s REFMISS %s）'
                          % (tag, d['REFDIFF'], d['REFMISS'])); ok = False
                # (g) 每核查询数不超过份额 + 4（杜绝"一个核扫全部"）
                #     退化 shape（整个张量不足一条缓存行）另有上下限：末核要额外扫 row1 头段，
                #     而两段查询区在这种 shape 上会重叠 ⇒ 允许到 2m+2。
                lines0 = (2 * m * cfg[1] * 8 + 63) // 64
                cap = (quota + 4) if lines0 >= 2 else (2 * m + 2)
                if int(d['MAXSCAN']) > cap:
                    print('  FAIL %s 每核最多扫 %s 条查询 > 上限 %d' % (tag, d['MAXSCAN'], cap))
                    ok = False
                if m > 8 and int(d['MAXSCAN']) >= m:
                    print('  FAIL %s 有核扫了全部 %d 条查询' % (tag, m)); ok = False
                # (h) 多核确实活动
                lines = (2 * m * cfg[1] * 8 + 63) // 64
                if bn > 1 and lines > 1 and int(d['ACTIVE']) <= 1:
                    print('  FAIL %s 多核没被用起来（活动核 %s）' % (tag, d['ACTIVE'])); ok = False
                if refhash0 is None:
                    refhash0 = d['REFHASH']
                elif d['REFHASH'] != refhash0:
                    print('  FAIL %s 单核输出随基址偏移变化 %s vs %s'
                          % (tag, d['REFHASH'], refhash0)); ok = False

    # 跨包：同一配置的单核输出必须逐位相同
    for cfg in CFGS:
        a = data[('v202-faithful', cfg)][0]['REFHASH']
        b = data[('v273-v202-lineowner', cfg)][0]['REFHASH']
        if a != b:
            print('  FAIL 跨包单核输出不一致 %s: v202=%s v273=%s' % (cfg, a, b))
            ok = False

    print('\n机制对照（M=40,K=4,bn=40，八个基址偏移）：')
    for p in pkgs:
        _, rows = data[(p, (40, 4, 200, 3, 1, 1, 40))]
        print('  %-22s 共享行 ' % p + ' '.join('%s:%s' % (d['SHIFT'], d['SHARED']) for d in rows))
    print('查询数对照（M=75,K=32,bn=39，旧包每核 ≤2 条；v1 有一核扫了 75 条）：')
    for p in pkgs:
        _, rows = data[(p, (75, 32, 200, 3, 1, 1, 39))]
        print('  %-22s 每核最多/合计 ' % p + ' '.join('%s:%s/%s' % (d['SHIFT'], d['MAXSCAN'], d['TOTALSCAN'])
                                                  for d in rows))

    print('\nRESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
