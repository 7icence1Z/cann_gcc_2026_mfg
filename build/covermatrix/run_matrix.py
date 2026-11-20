# -*- coding: utf-8 -*-
"""build/covermatrix/run_matrix.py —— 把生成的用例矩阵一次性喂进 hostsim 的参考判定。

为什么需要它
------------
`tools/radius_hostsim.py` 只有两种模式：
  * `--all`      ：跑它自己硬编码在 C++ `main()` 里的 519 条，带 numpy/C++ 参考对拍；
  * `--io-case`  ：读**一个**外部用例文件，但**不做参考对拍**（只把 kernel 输出 dump 出来）。
所以"把 178 条新用例批量对拍"用现成 CLI 做不到：逐条 `--io-case` 要重编译 178 次（约 9 分钟），
而且拿不到 PASS/FAIL。

本脚本**不改 hostsim**，复用它的做法（`build/check_v211/mk_cases.py` 也是同一手法）：
用 importlib 把 `tools/radius_hostsim.py` 当模块加载，取出它自己的
`PRELUDE / HELPER / HALF_REF / extract_core / DRIVER`，只把 DRIVER 里的 `int main(...)` 截掉、
换成"读用例文件 → 填 CaseIn → 调 check()"的加载器。于是我们**免费得到 hostsim 自己的
`ref_run` 参考实现和 `check()` 的 bn ∈ {1,3,7,40} 多核对拍**，且只需编译一次。

⚠️ 缓存纪律（AGENTS.md §8.3：固定临时文件名 + 不含内容的缓存签名会静默串味，
症状恰恰是"和基线一模一样"）：exe 文件名里带 **生成源码的 FNV-1a 哈希**，
源码一变就不可能复用旧 exe。`--no-cache` 连哈希命中也不用。

用法（这就是交给 lead 的那条命令）
----------------------------------
    python build/covermatrix/run_matrix.py --kernel ops/radius/v195-nearestk/op_kernel/radius.cpp

    # 旧 519 也走同一条路，方便同口径对比：
    python build/covermatrix/run_matrix.py --cases-dir build/check_v211/cases \
        --kernel ops/radius/v195-nearestk/op_kernel/radius.cpp

    # 只跑几条 / 只跑某几条：
    python build/covermatrix/run_matrix.py --limit 20
    python build/covermatrix/run_matrix.py --cases build/covermatrix/cases/case0007.txt ...

关键参数（必须与 kernel 的 op_host/SetTiling 对齐，否则参考窗口错、全是假 FAIL）
    --seg / --no-seg   默认 --seg（G_SEG=1，bx/by 从 ptr 长度取，bx!=by 才成立）
    --policy NAME      ref_run 的窗口/剔除策略，默认 spec
    --seg-assign EXPR  默认 (a.bx > 1)；v151 类现成可选 `a.by > 1`
"""

import argparse
import hashlib
import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', 'covermatrix')


def load_hostsim():
    p = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
    spec = importlib.util.spec_from_file_location('radius_hostsim_mod', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# --------------------------------------------------------------------------
# 注入的加载器：读用例文件 -> CaseIn -> check()（= hostsim 自己的参考对拍）
# --------------------------------------------------------------------------
LOADER = r'''
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static std::string g_lb;
static size_t g_lp = 0;

static bool l_tok(std::string& out) {
    while (g_lp < g_lb.size()) {
        char ch = g_lb[g_lp];
        if (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n') ++g_lp;
        else break;
    }
    if (g_lp >= g_lb.size()) return false;
    size_t st = g_lp;
    while (g_lp < g_lb.size()) {
        char ch = g_lb[g_lp];
        if (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n') break;
        ++g_lp;
    }
    out.assign(g_lb, st, g_lp - st);
    return true;
}

static std::vector<uint8_t> l_unhex(const std::string& h) {
    if (h == "-" || h.empty()) return std::vector<uint8_t>();
    std::vector<uint8_t> r(h.size() / 2);
    for (size_t i = 0; i < r.size(); ++i)
        r[i] = (uint8_t)strtoul(h.substr(2 * i, 2).c_str(), 0, 16);
    return r;
}

static bool l_load(const char* path, CaseIn& c) {
    FILE* f = fopen(path, "rb");
    if (!f) { printf("LOADFAIL %s (cannot open)\n", path); return false; }
    std::string s; char buf[65536]; size_t n;
    while ((n = fread(buf, 1, sizeof(buf), f)) > 0) s.append(buf, n);
    fclose(f);
    g_lb.swap(s); g_lp = 0;
    std::string t;
    if (!l_tok(t)) { printf("LOADFAIL %s (empty)\n", path); return false; }
    c.N = strtoll(t.c_str(), 0, 10);
    if (!l_tok(t)) return false; c.M  = strtoll(t.c_str(), 0, 10);
    if (!l_tok(t)) return false; c.D  = strtoll(t.c_str(), 0, 10);
    if (!l_tok(t)) return false; c.K  = strtoll(t.c_str(), 0, 10);
    if (!l_tok(t)) return false; c.ign = (int)strtol(t.c_str(), 0, 10);
    if (!l_tok(t)) return false; c.fp16 = (t == "f16");
    if (!l_tok(t)) return false; c.r = (float)strtod(t.c_str(), 0);
    if (!l_tok(t)) return false; long long bx = strtoll(t.c_str(), 0, 10);
    if (!l_tok(t)) return false; long long by = strtoll(t.c_str(), 0, 10);
    if (bx < 1 || by < 1 || bx > 4096 || by > 4096) {
        printf("LOADFAIL %s (bad bx/by %lld/%lld)\n", path, bx, by);
        return false;
    }
    c.B = bx;
    c.px.assign((size_t)bx + 1, 0);
    c.py.assign((size_t)by + 1, 0);
    for (long long q = 0; q <= bx; ++q) {
        if (!l_tok(t)) { printf("LOADFAIL %s (px %lld)\n", path, q); return false; }
        c.px[(size_t)q] = strtoll(t.c_str(), 0, 10);
    }
    for (long long q = 0; q <= by; ++q) {
        if (!l_tok(t)) { printf("LOADFAIL %s (py %lld)\n", path, q); return false; }
        c.py[(size_t)q] = strtoll(t.c_str(), 0, 10);
    }
    if (!l_tok(t)) { printf("LOADFAIL %s (x hex)\n", path); return false; }
    c.xbuf = l_unhex(t);
    if (!l_tok(t)) { printf("LOADFAIL %s (y hex)\n", path); return false; }
    c.ybuf = l_unhex(t);
    const size_t isz = c.fp16 ? 2u : 4u;
    if (c.xbuf.size() != (size_t)c.N * (size_t)c.D * isz) {
        printf("LOADFAIL %s (xbuf %zu != N*D*isz %zu) N=%lld D=%lld fp16=%d\n", path,
               c.xbuf.size(), (size_t)c.N * (size_t)c.D * isz,
               (long long)c.N, (long long)c.D, (int)c.fp16);
        return false;
    }
    if (c.ybuf.size() != (size_t)c.M * (size_t)c.D * isz) {
        printf("LOADFAIL %s (ybuf %zu != M*D*isz %zu)\n", path, c.ybuf.size(),
               (size_t)c.M * (size_t)c.D * isz);
        return false;
    }
    if (c.B != (long long)c.px.size() - 1) { printf("LOADFAIL %s (B)\n", path); return false; }
    if (!c.py.empty() && c.py.back() != c.M) {
        printf("LOADFAIL %s (py.back %lld != M %lld)\n", path,
               (long long)c.py.back(), (long long)c.M);
        return false;
    }
    if (!c.px.empty() && c.px.back() != c.N) {
        printf("LOADFAIL %s (px.back %lld != N %lld)\n", path,
               (long long)c.px.back(), (long long)c.N);
        return false;
    }
    return true;
}

int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s <listfile>\n", argv[0]); return 2; }
    FILE* lf = fopen(argv[1], "rb");
    if (!lf) { fprintf(stderr, "cannot open list %s\n", argv[1]); return 2; }
    char line[4096];
    int nfile = 0, nbad = 0, npass = 0, nfail = 0;
    while (fgets(line, (int)sizeof(line), lf)) {
        std::string p(line);
        while (!p.empty() && (p.back() == '\n' || p.back() == '\r' || p.back() == ' '))
            p.pop_back();
        if (p.empty() || p[0] == '#') continue;
        ++nfile;
        CaseIn c;
        if (!l_load(p.c_str(), c)) { ++nbad; continue; }
        const int before = g_fail;
        check(c, p.c_str());
        if (g_fail == before) { ++npass; printf("PASS   %s\n", p.c_str()); }
        else ++nfail;
    }
    fclose(lf);
    printf("\n== SUMMARY: files=%d passed=%d failed=%d loadfail=%d ==\n",
           nfile, npass, nfail, nbad);
    return (g_fail || nbad) ? 1 : 0;
}
'''


def build_src(hs, kernel, seg_on, pol_val, capr, seg_assign):
    core = hs.extract_core(kernel)
    driver = hs.DRIVER
    marker = 'int main('
    if marker not in driver:
        raise SystemExit('DRIVER 里找不到 int main(，工具已变，先更新本脚本')
    head = driver[:driver.index(marker)]
    for ph, val in (('__G_SEG__', str(seg_on)), ('__G_POLICY__', str(pol_val)),
                    ('__G_CAPR__', str(capr)),
                    ('__SEG_ASSIGN__', 'a.seg = %s;' % seg_assign)):
        head = head.replace(ph, val)
    for ph in ('__G_SEG__', '__G_POLICY__', '__SEG_ASSIGN__', '__G_CAPR__'):
        assert ph not in head, '占位符 %s 没替换干净' % ph
    return hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + head + LOADER


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default=os.path.join(
        'ops', 'radius', 'v195-nearestk', 'op_kernel', 'radius.cpp'))
    ap.add_argument('--cases-dir', default=os.path.join(HERE, 'cases'))
    ap.add_argument('--cases', nargs='*', default=None,
                    help='直接点名几个用例文件（优先于 --cases-dir）')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--seg', dest='seg', action='store_true', default=True,
                    help='G_SEG=1：bx/by 从 ptr 长度取（默认开，bx!=by 靠它）')
    ap.add_argument('--no-seg', dest='seg', action='store_false')
    ap.add_argument('--policy', default='spec')
    ap.add_argument('--capr', default='456')
    ap.add_argument('--seg-assign', default='(a.bx > 1)',
                    help='默认 (a.bx > 1)；v151 类用 (a.by > 1)')
    ap.add_argument('--no-cache', action='store_true')
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()

    hs = load_hostsim()
    pol_val = {'spec': 0, 'full': 1, 'v25': 2, 'v22': 3, 'v12': 4, 'bjlocal': 5,
               'suffix': 6, 'pxquery': 7, 'pywin': 8, 'suffixcap': 9, 'clast': 10,
               'bclamp': 11, 'localj': 12, 'selfpair': 13, 'pxwin': 14,
               'suffixskip': 15, 'suffixlocal': 16, 'suffixlj': 17, 'ring': 18,
               'yframe': 19, 'localgate': 20, 'closedg': 21, 'capfill': 22,
               'closedlocal': 23, 'closedlocalfull': 24, 'closedlocalclamp': 25,
               'prefixg': 26, 'prefixnone': 27, 'pyslice': 28, 'hparith': 29,
               'closedby': 30, 'slotbl': 31}
    if a.policy not in pol_val:
        raise SystemExit('未知 --policy %r' % a.policy)

    kernel = a.kernel if os.path.isabs(a.kernel) else os.path.join(ROOT, a.kernel)
    if not os.path.exists(kernel):
        raise SystemExit('kernel 不存在: %s' % kernel)
    src = build_src(hs, kernel, 1 if a.seg else 0, pol_val[a.policy],
                    a.capr, a.seg_assign)

    h = hashlib.sha256(src.encode('utf-8')).hexdigest()[:16]
    os.makedirs(HERE, exist_ok=True)
    cpp = os.path.join(HERE, 'matrix_%s.cpp' % h)
    exe = os.path.join(HERE, 'matrix_%s.exe' % h)

    if a.cases:
        files = [f if os.path.isabs(f) else os.path.join(ROOT, f) for f in a.cases]
    else:
        d = a.cases_dir if os.path.isabs(a.cases_dir) else os.path.join(ROOT, a.cases_dir)
        if not os.path.isdir(d):
            raise SystemExit('用例目录不存在: %s' % d)
        files = sorted(os.path.join(d, f) for f in os.listdir(d)
                       if f.startswith('case') and f.endswith('.txt'))
    if a.limit:
        files = files[:a.limit]
    if not files:
        raise SystemExit('没有用例文件')

    need = a.no_cache or not os.path.exists(exe) or not os.path.exists(cpp)
    if need:
        with open(cpp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(src)
        print('编译中（一次编译吃全部 %d 条）... %s' % (len(files), os.path.basename(cpp)))
        p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, cpp],
                           capture_output=True, text=True)
        if p.returncode != 0:
            print('编译失败:\n' + (p.stderr or '')[:6000])
            return 2
    else:
        print('复用已编译的可执行文件（源码哈希 %s，内容不变）' % h)

    listf = os.path.join(HERE, 'cases_%s.list' % h)
    with open(listf, 'w', encoding='utf-8', newline='\n') as f:
        for p_ in files:
            f.write(p_.replace('\\', '/') + '\n')

    print('kernel = %s' % os.path.relpath(kernel, ROOT).replace('\\', '/'))
    print('seg=%d policy=%s seg-assign=%s  →  %d 条用例'
          % (1 if a.seg else 0, a.policy, a.seg_assign, len(files)))
    print('每条都跑 bn ∈ {1,3,7,40}（hostsim check() 的固定网格），参考实现 = hostsim ref_run')
    print('-' * 72)
    p = subprocess.run([exe, listf], capture_output=True, text=True)
    out = (p.stdout or '') + (p.stderr or '')
    print(out)

    if not a.keep:
        for f_ in (cpp, listf):
            try:
                os.remove(f_)
            except OSError:
                pass
    print('退出码 %d（0 = 全部 PASS / 无参考差）' % p.returncode)
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
