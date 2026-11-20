# -*- coding: utf-8 -*-
"""v115 vs v192：本地 519 条内置用例的**逐元素直接对拍**（kernel 输出对 kernel 输出）。

做法：复用 tools/radius_hostsim.py 的 DRIVER（CaseIn / run_kernel / 519 条用例生成代码），
只把 main 换成"对每条用例、每个核数 bn∈{1,3,7,40} 输出一个 128-bit 哈希"。
两条 kernel 用同一份生成代码（同 seed 20261116u）⇒ 用例集合逐条一致。

对拍口径严格按 host 的 SetTiling：
  a.seg    = (a.bx > 1)        （v115 L275 / v192 L260）
  a.ignSame= c.ign             （host tiling->ignoreSame）
  a.bx/by  = len(ptr_x)-1 / len(ptr_y)-1
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_hostsim as hs  # noqa: E402

K115 = os.path.join(ROOT, 'ops', 'radius', 'v115-suffixlocal', 'op_kernel', 'radius.cpp')
K192 = os.path.join(ROOT, 'ops', 'radius', 'v192-equalbatch', 'op_kernel', 'radius.cpp')

DUMP_DECL = ('static int g_cases = 0;',
             'static int g_cases = 0;\n'
             'static void dump(const CaseIn& c, const char* tag);')

PROLOG = r'''
// ===== 直接对拍用：哈希 + 每条用例每个 bn 打一行 =====
static uint64_t fnv64(uint64_t h, const std::vector<int64_t>& v) {
    const unsigned char* p = (const unsigned char*)v.data();
    const size_t nb = v.size() * sizeof(int64_t);
    for (size_t t = 0; t < nb; ++t) { h ^= (uint64_t)p[t]; h *= 1099511628211ULL; }
    return h;
}
static void dump(const CaseIn& c, const char* tag) {
    ++g_cases;
    const int64_t bx = (int64_t)c.px.size() - 1;
    const int64_t by = (int64_t)c.py.size() - 1;
    std::string py;
    for (size_t t = 0; t < c.py.size(); ++t) { py += std::to_string((long long)c.py[t]); py += (t + 1 < c.py.size() ? "," : ""); }
    if (c.K <= 0 || c.M <= 0) {           // 与 check() 同样的退化守卫：不跑核心段
        printf("R %s D=%lld K=%lld r=%g ign=%d fp16=%d N=%lld M=%lld bx=%lld by=%lld bn=0 E=0 h1=0 h2=0 py=%s\n",
               tag, (long long)c.D, (long long)c.K, (double)c.r, (int)c.ign, (int)c.fp16,
               (long long)c.N, (long long)c.M, (long long)bx, (long long)by, py.c_str());
        return;
    }
    for (int bn : {1, 3, 7, 40}) {
        std::vector<int64_t> got;
        if (c.D == 3) {
            if (c.fp16) run_kernel<3, true>(c, got, bn);
            else        run_kernel<3, false>(c, got, bn);
        } else {
            if (c.fp16) run_kernel<2, true>(c, got, bn);
            else        run_kernel<2, false>(c, got, bn);
        }
        const uint64_t h1 = fnv64(1469598103934665603ULL, got);
        const uint64_t h2 = fnv64(14695981039346656037ULL, got);
        printf("R %s D=%lld K=%lld r=%g ign=%d fp16=%d N=%lld M=%lld bx=%lld by=%lld bn=%d E=%lld h1=%016llx h2=%016llx py=%s\n",
               tag, (long long)c.D, (long long)c.K, (double)c.r, (int)c.ign, (int)c.fp16,
               (long long)c.N, (long long)c.M, (long long)bx, (long long)by, bn,
               (long long)got.size(), (unsigned long long)h1, (unsigned long long)h2, py.c_str());
    }
}
'''

TAIL = r'''
int main() {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    std::mt19937 rng(20261116u);
    // ---- 0. 题面样例（不吃 rng）----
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
                    .replace('__G_POLICY__', '16')          # suffixlocal = v115 语义（本对拍不用 ref，只为让占位符有值）
                    .replace('__G_CAPR__', '456')
                    .replace('__SEG_ASSIGN__', 'a.seg = (a.bx > 1);'))
    assert DUMP_DECL[0] in driver
    driver = driver.replace(DUMP_DECL[0], DUMP_DECL[1], 1)
    cut = driver.index('int main(')
    body = driver[:cut].replace('check(c, tag);', 'dump(c, tag);')
    core = hs.extract_core(kernel)
    main = TAIL.replace('__BLOCK__', build_main_block())
    return hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + body + PROLOG + main


def run_kernel(kernel, tag):
    srcp = os.path.join(HERE, 'sim_%s.cpp' % tag)
    exe = os.path.join(HERE, 'sim_%s.exe' % tag)
    with open(srcp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(make_src(kernel))
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, srcp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败 [%s]:\n%s\n%s' % (tag, (p.stderr or '')[:6000], (p.stdout or '')[:2000]))
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        raise SystemExit('运行失败 [%s] rc=%d\n%s' % (tag, r.returncode, (r.stderr or '')[-4000:]))
    if r.stderr.strip():
        print('stderr[%s]: %s' % (tag, r.stderr.strip()[:800]), file=sys.stderr)
    return [ln for ln in r.stdout.splitlines() if ln.startswith('R ')]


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


def main():
    a = run_kernel(K115, 'v115')
    b = run_kernel(K192, 'v192')
    with open(os.path.join(HERE, 'dump_v115.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(a) + '\n')
    with open(os.path.join(HERE, 'dump_v192.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(b) + '\n')
    da = parse(a)
    db = parse(b)
    assert len(da) == len(db), '两条 kernel 的用例集合长度不一致! %d vs %d' % (len(da), len(db))
    for i in range(len(da)):
        for f in ('tag', 'D', 'K', 'r', 'ign', 'fp16', 'N', 'M', 'bx', 'by', 'bn', 'E'):
            assert da[i][f] == db[i][f], '第 %d 条元数据不一致: %s %r vs %r' % (i, f, da[i][f], db[i][f])
    # 逐条用例分段（每条用例的第一行 bn 一定是 1；退化用例只有一行 bn=0）
    N = len(da)
    starts = [i for i in range(N) if da[i]['bn'] in ('0', '1')]
    starts.append(N)
    pairs = diff_pairs = 0
    hist = {}
    per_cell = {}       # (bx,by) -> [用例数, 有差用例数, 差异行数]
    cases_diff = []
    info = []           # (by, m, py, n_diff)
    for s in range(len(starts) - 1):
        start, end = starts[s], starts[s + 1]
        x = da[start]
        cell = (int(x['bx']), int(x['by']))
        by = int(x['by'])
        hist[by] = hist.get(by, 0) + 1
        d = per_cell.setdefault(cell, [0, 0, 0])
        d[0] += 1
        n_diff = 0
        for t in range(start, end):
            pairs += 1
            if (da[t]['h1'], da[t]['h2']) != (db[t]['h1'], db[t]['h2']):
                diff_pairs += 1
                n_diff += 1
        d[2] += n_diff
        if n_diff:
            d[1] += 1
            cases_diff.append((x['tag'], x['D'], x['K'], x['r'], x['ign'], x['fp16'],
                               x['N'], x['M'], x['bx'], x['by'], n_diff, end - start))
        info.append((by, int(x['M']), x.get('py', ''), n_diff))
    print('本地用例实例数: %d' % sum(hist.values()))
    print('by 直方图: %s' % dict(sorted(hist.items())))
    print('(用例,bn) 行对总数: %d ; 其中输出不同: %d' % (pairs, diff_pairs))
    print('\n按 (bx,by) 分格： 格 / 用例数 / 至少一个 bn 不同的用例数 / 差异行数')
    for cell in sorted(per_cell):
        d = per_cell[cell]
        print('  %s : %d 例 / %d 例有差 / %d 行' % (cell, d[0], d[1], d[2]))
    n1 = sum(per_cell[c][0] for c in per_cell if c[1] == 1)
    p1 = sum(per_cell[c][2] for c in per_cell if c[1] == 1)
    c1 = sum(per_cell[c][1] for c in per_cell if c[1] == 1)
    print('\nby==1: %d 例 / 有差 %d 例 / 差异行 %d' % (n1, c1, p1))
    n2 = sum(per_cell[c][0] for c in per_cell if c[1] > 1)
    p2 = sum(per_cell[c][2] for c in per_cell if c[1] > 1)
    c2 = sum(per_cell[c][1] for c in per_cell if c[1] > 1)
    print('by>1 : %d 例 / 有差 %d 例 / 差异行 %d' % (n2, c2, p2))
    if cases_diff:
        print('\n有差的用例明细 (tag,D,K,r,ign,fp16,N,M,bx,by) 差异行数/总行数：')
        for c in cases_diff:
            print('  %s' % (c,))
    # 交叉验证「充要条件」：py[b] == ceil(b*m/by)（∀b）⇔ 两版批号恒等 ⇒ 必逐元素相同
    print('\n[充要条件交叉表] py 是否恰为「查询区间均分」的边界（py[b]==ceil(b*m/by)）:')
    tab = {}
    for by, m, pys, n_diff in info:
        if by < 2:
            continue
        py = [int(v) for v in pys.split(',') if v != '']
        ok = len(py) == by + 1 and all(py[b] == -(-b * m // by) for b in range(by + 1))
        tab.setdefault((ok, n_diff > 0), []).append((by, m, pys, n_diff))
    for ok in (True, False):
        for dd in (False, True):
            v = tab.get((ok, dd), [])
            print('  py均分=%-5s 有差=%-5s : %d 例' % (ok, dd, len(v)))
            for e in v:
                print('        by=%d m=%d py=[%s] 差异行=%d' % e)
    return 0


if __name__ == '__main__':
    sys.exit(main())
