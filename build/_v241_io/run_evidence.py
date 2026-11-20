# -*- coding: utf-8 -*-
"""v241-bf16 私有证据链（bf16build 自建，不碰共享的 build/radius_io.* / tools/radius_hostsim.py）。

用法：python build/_v241_io/run_evidence.py [A|B|C|all]

做法
----
1. 从每个包的 op_kernel/radius.cpp 里抽出 [CORE-BEGIN]..[CORE-END] 之间的**原样代码**，
   外面套自己的 PC 驱动（main），用 g++ -O1 -std=c++17 各自编一个 exe（文件名带包名，私有目录）。
   → 共享工具里"固定临时文件名 + 内容无关缓存签名"的串味风险（纪律 8.3）在这里不存在。
2. 驱动完全复刻 host 的语义：r2 = (r > 0) ? r*r : 0（host:71）、seg = (bx > 1)（kernel SetTiling:312）、
   o1 = o0 + m*k、核数 bn 按 m*bid/bn 切查询（kernel Process:326-339）。
   分派代码**逐字来自真实 Process()**（脚本里 assert 它确实在源文件中），不是另写一份。
3. 输出缓冲：两侧各 64 个 424242 哨兵（能否写坏），正文预填 777（是否漏写）；
   x/y 缓冲额外留 4*nx + 8192 字节零尾，供 v218 在 bf16 输入上按 f32 误解码时不越界。
4. 用例格式（自己定，9 个 token 起）：N M D K IGN DTYPE R_HEX BX BY | px | py | x | y
   DTYPE ∈ {f32, f16, bf16}；x/y 给**该 dtype 的原始位型**（f32 8 位十六进制，f16/bf16 4 位）。
"""
import hashlib
import io
import os
import struct
import subprocess
import sys
import zlib

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', '_v241_io')
sys.path.insert(0, os.path.join(ROOT, 'tools'))

V218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
V241 = os.path.join(ROOT, 'ops', 'radius', 'v241-bf16', 'op_kernel', 'radius.cpp')

BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

# ---- 真实 Process() 里的分派块（逐字；下面会 assert 它在源文件中） ----
DISPATCH_V218 = '''    const bool fp16 = (td_.isFp16 != 0u);
    const bool d3 = (td_.d == 3u);
    if (fp16) {
        if (d3) { RadiusRunRange<3, true>(args_); } else { RadiusRunRange<2, true>(args_); }
    } else {
        if (d3) { RadiusRunRange<3, false>(args_); } else { RadiusRunRange<2, false>(args_); }
    }'''

DISPATCH_V241 = '''    uint32_t dt = td_.dt;
    if (dt == 0u && td_.isFp16 != 0u) {
        dt = 1u;
    }
    if (dt > 2u) {
        dt = 0u;
    }
    const bool d3 = (td_.d == 3u);
    if (dt == 2u) {
        if (d3) { RadiusRunRange<3, 2u>(args_); } else { RadiusRunRange<2, 2u>(args_); }
    } else if (dt == 1u) {
        if (d3) { RadiusRunRange<3, 1u>(args_); } else { RadiusRunRange<2, 1u>(args_); }
    } else {
        if (d3) { RadiusRunRange<3, 0u>(args_); } else { RadiusRunRange<2, 0u>(args_); }
    }'''

DRIVER = r'''#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#define __aicore__
#define __gm__

@CORE@

static float bits2f(uint32_t u)
{
    union { uint32_t uu; float f; } x;
    x.uu = u;
    return x.f;
}

static bool slurp(const char *path, std::vector<std::string> &toks)
{
    FILE *f = std::fopen(path, "rb");
    if (f == nullptr) { std::fprintf(stderr, "open fail: %s\n", path); return false; }
    std::string s;
    char buf[65536];
    size_t got = 0;
    while ((got = std::fread(buf, 1, sizeof(buf), f)) > 0) { s.append(buf, got); }
    std::fclose(f);
    size_t i = 0;
    while (i < s.size()) {
        while (i < s.size() && static_cast<unsigned char>(s[i]) <= 32u) { ++i; }
        size_t j = i;
        while (j < s.size() && static_cast<unsigned char>(s[j]) > 32u) { ++j; }
        if (j > i) { toks.push_back(s.substr(i, j - i)); }
        i = j;
    }
    return true;
}

static long long dec(const std::string &s) { return std::strtoll(s.c_str(), nullptr, 10); }
static uint32_t hex32(const std::string &s) { return static_cast<uint32_t>(std::strtoull(s.c_str(), nullptr, 16)); }

int main(int argc, char **argv)
{
    if (argc < 4) { std::fprintf(stderr, "usage: exe <case> <out> <bn>\n"); return 2; }
    std::vector<std::string> t;
    if (!slurp(argv[1], t)) { return 2; }
    if (t.size() < 9) { std::fprintf(stderr, "bad case (%d tokens)\n", static_cast<int>(t.size())); return 2; }
    const int64_t n = dec(t[0]);
    const int64_t m = dec(t[1]);
    const int64_t dim = dec(t[2]);
    const int64_t k = dec(t[3]);
    const int64_t ign = dec(t[4]);
    const std::string dts = t[5];
    const float rv = bits2f(hex32(t[6]));
    const int64_t bx = dec(t[7]);
    const int64_t by = dec(t[8]);
    const uint32_t dt = (dts == "f16") ? 1u : ((dts == "bf16") ? 2u : 0u);
    const bool wide = (dt == 0u);
    const size_t nx = static_cast<size_t>(n) * static_cast<size_t>(dim);
    const size_t ny = static_cast<size_t>(m) * static_cast<size_t>(dim);
    std::vector<int64_t> px(static_cast<size_t>(bx) + 1, 0);
    std::vector<int64_t> py(static_cast<size_t>(by) + 1, 0);
    size_t p = 9;
    for (size_t i = 0; i < px.size(); ++i) { px[i] = dec(t[p++]); }
    for (size_t i = 0; i < py.size(); ++i) { py[i] = dec(t[p++]); }
    if (t.size() != p + nx + ny) {
        std::fprintf(stderr, "token count mismatch: have %d want %d\n",
                     static_cast<int>(t.size()), static_cast<int>(p + nx + ny));
        return 2;
    }
    std::vector<uint8_t> xbuf(nx * 4 + 8192, 0);
    std::vector<uint8_t> ybuf(ny * 4 + 8192, 0);
    for (size_t i = 0; i < nx; ++i) {
        const uint32_t u = hex32(t[p++]);
        if (wide) { std::memcpy(&xbuf[i * 4], &u, 4); }
        else { const uint16_t h = static_cast<uint16_t>(u); std::memcpy(&xbuf[i * 2], &h, 2); }
    }
    for (size_t i = 0; i < ny; ++i) {
        const uint32_t u = hex32(t[p++]);
        if (wide) { std::memcpy(&ybuf[i * 4], &u, 4); }
        else { const uint16_t h = static_cast<uint16_t>(u); std::memcpy(&ybuf[i * 2], &h, 2); }
    }

    const int64_t E = m * k;
    const int64_t PAD = 64;
    std::vector<int64_t> big(static_cast<size_t>(E) * 2u + static_cast<size_t>(PAD) * 2u, 424242);
    for (int64_t i = 0; i < E * 2; ++i) { big[static_cast<size_t>(PAD + i)] = 777; }

    RadiusCoreArgs a;
    std::memset(&a, 0, sizeof(a));
    a.m = m;
    a.k = k;
    a.by = by;
    a.bx = bx;
    a.n = n;
    a.r2 = (rv > 0.0f) ? (rv * rv) : 0.0f;
    a.ignSame = (ign != 0);
    a.x = xbuf.data();
    a.y = ybuf.data();
    a.px = px.data();
    a.py = py.data();
    a.seg = (bx > 1);
    a.o0 = big.data() + PAD;
    a.o1 = a.o0 + E;

    const int64_t bn = dec(argv[3]);
    int64_t ran = 0;
    if (m > 0 && k != 0 && bn > 0) {
        const uint32_t dd_in = static_cast<uint32_t>(dim);
        const uint32_t dt_in = dt;
        const uint32_t fp16_in = (dt == 1u) ? 1u : 0u;
        (void)dd_in;
        (void)dt_in;
        (void)fp16_in;
        for (int64_t bid = 0; bid < bn; ++bid) {
            a.q0 = m * bid / bn;
            a.q1 = m * (bid + 1) / bn;
            if (a.q0 >= a.q1) { continue; }
@DISPATCH@
            ++ran;
        }
    }

    int64_t canary = 0;
    for (int64_t i = 0; i < PAD; ++i) {
        if (big[static_cast<size_t>(i)] != 424242) { ++canary; }
        if (big[static_cast<size_t>(PAD) + static_cast<size_t>(E) * 2u + static_cast<size_t>(i)] != 424242) { ++canary; }
    }
    int64_t res777 = 0;
    for (int64_t i = 0; i < E * 2; ++i) {
        if (big[static_cast<size_t>(PAD + i)] == 777) { ++res777; }
    }

    FILE *fo = std::fopen(argv[2], "wb");
    if (fo == nullptr) { std::fprintf(stderr, "write fail: %s\n", argv[2]); return 2; }
    std::fprintf(fo, "%lld\n", static_cast<long long>(E));
    for (int r = 0; r < 2; ++r) {
        for (int64_t i = 0; i < E; ++i) {
            std::fprintf(fo, "%lld", static_cast<long long>(big[static_cast<size_t>(PAD) + static_cast<size_t>(r) * static_cast<size_t>(E) + static_cast<size_t>(i)]));
            if (i + 1 != E) { std::fputc(' ', fo); }
        }
        std::fputc('\n', fo);
    }
    std::fclose(fo);
    std::printf("E=%lld ran=%lld canary=%lld res777=%lld\n",
                static_cast<long long>(E), static_cast<long long>(ran),
                static_cast<long long>(canary), static_cast<long long>(res777));
    return (canary != 0 || res777 != 0) ? 1 : 0;
}
'''


def read_text(path):
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write_text(path, s):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def md5_file(path):
    with io.open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def extract_core(path):
    src = read_text(path)
    if BEGIN not in src or END not in src:
        raise SystemExit('缺 CORE 段标记: %s' % path)
    return src, src.split(BEGIN, 1)[1].split(END, 1)[0]


def make_dispatch(real):
    s = real.replace('td_.isFp16', 'fp16_in').replace('td_.dt', 'dt_in').replace('td_.d', 'dd_in')
    return s.replace('args_', 'a')


def build_exe(pkg_kernel, tag):
    src, core = extract_core(pkg_kernel)
    real = DISPATCH_V218 if tag == 'v218' else DISPATCH_V241
    if real not in src:
        raise SystemExit('[%s] Process() 分派块与脚本登记的不一致，拒绝出证据' % tag)
    disp = make_dispatch(real)
    code = DRIVER.replace('@CORE@', core).replace('@DISPATCH@', disp)
    cpp = os.path.join(HERE, 'drv_%s.cpp' % tag)
    write_text(cpp, code)
    exe = os.path.join(HERE, 'drv_%s.exe' % tag)
    cmd = ['g++', '-O1', '-std=c++17', '-o', exe, cpp]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.stdout.write(r.stdout or '')
        sys.stdout.write(r.stderr or '')
        raise SystemExit('[%s] 编译失败' % tag)
    if r.stderr.strip():
        print('[%s] 编译告警:\n%s' % (tag, r.stderr.strip()))
    return exe


# ------------------------------------------------------------------ 位型工具
def u32_of(a):
    return np.ascontiguousarray(np.asarray(a, dtype='<f4')).view('<u4').ravel()


def f32_tokens(a):
    return ['%08x' % int(v) for v in u32_of(a)]


def f16_tokens(a):
    return ['%04x' % int(v) for v in np.ascontiguousarray(np.asarray(a, dtype='<f2')).view('<u2').ravel()]


def bf16_rne(a):
    """fp32 -> bf16 位型（就近偶数，numpy/框架的默认舍入）。"""
    u = u32_of(a).astype(np.uint32)
    rnd = (u >> 16) & 1
    u2 = u + np.uint32(0x7FFF) + rnd
    return (u2 >> 16).astype(np.uint16)


def widen_bf16(h):
    """bf16 位型 -> fp32 位型（零扩展左移 16）。"""
    return (np.asarray(h, dtype=np.uint32) << 16).astype(np.uint32)


def bits_to_f32(u):
    return np.ascontiguousarray(np.asarray(u, dtype='<u4')).view('<f4').reshape(-1)


def tokens_of(dtype, arr):
    if dtype == 'f32':
        return f32_tokens(arr)
    if dtype == 'f16':
        return f16_tokens(arr)
    if dtype == 'bf16':
        return ['%04x' % int(v) for v in bf16_rne(arr)]
    raise SystemExit('bad dtype %s' % dtype)


# ------------------------------------------------------------------ 用例
class Case(object):
    def __init__(self, name, n, m, d, k, r, px, py, ign, dtype, x=None, y=None):
        self.name = name
        self.n, self.m, self.d, self.k = n, m, d, k
        self.r = r
        self.px, self.py = list(px), list(py)
        self.ign = int(ign)
        self.dtype = dtype
        rng = np.random.default_rng(zlib.crc32(name.encode('utf-8')))
        self.x = rng.uniform(-1.0, 1.0, size=(n, d)).astype(np.float32) if x is None else np.asarray(x, np.float32)
        self.y = rng.uniform(-1.0, 1.0, size=(m, d)).astype(np.float32) if y is None else np.asarray(y, np.float32)

    def write(self, path=None):
        path = path or os.path.join(HERE, 'case_%s.txt' % self.name)
        rbits = int(u32_of(np.array([self.r], np.float32))[0])
        toks = ['%d' % self.n, '%d' % self.m, '%d' % self.d, '%d' % self.k, '%d' % self.ign,
                self.dtype, '%08x' % rbits, '%d' % (len(self.px) - 1), '%d' % (len(self.py) - 1)]
        toks += ['%d' % v for v in self.px] + ['%d' % v for v in self.py]
        toks += tokens_of(self.dtype, self.x) + tokens_of(self.dtype, self.y)
        write_text(path, ' '.join(toks) + '\n')
        return path


def run(exe, case, bn, tag):
    case_path = case.write()
    out = os.path.join(HERE, 'out_%s_%s_bn%d.txt' % (tag, case.name, bn))
    r = subprocess.run([exe, case_path, out, str(bn)], cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    info = (r.stdout or '').strip()
    return r.returncode, out, info


def load_out(path):
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        lines = f.read().split('\n')
    E = int(lines[0]) if lines[0] else 0
    if E == 0:
        return np.zeros((2, 0), np.int64)
    row0 = [int(v) for v in lines[1].split()] if lines[1] else []
    row1 = [int(v) for v in lines[2].split()] if lines[2] else []
    return np.array([row0, row1], np.int64)


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else 'all'
    os.makedirs(HERE, exist_ok=True)
    print('kernel v218 md5 = %s' % md5_file(V218))
    print('kernel v241 md5 = %s' % md5_file(V241))
    exe218 = build_exe(V218, 'v218')
    exe241 = build_exe(V241, 'v241')
    print('exe: %s / %s' % (os.path.basename(exe218), os.path.basename(exe241)))

    import radius_ref
    CELL = None
    for c in radius_ref.MATRIX:
        if c['name'] == 'wrap-attrlocal-global-scan':
            CELL = c
    if CELL is None:
        raise SystemExit('参照实现里找不到 wrap-attrlocal-global-scan')

    def golden(case, x_f32, y_f32):
        cc = radius_ref.CASE(x=np.asarray(x_f32, np.float32), y=np.asarray(y_f32, np.float32),
                             r=np.float32(case.r), k=case.k,
                             ptr_x=np.asarray(case.px, np.int64), ptr_y=np.asarray(case.py, np.int64),
                             ignore_same=bool(case.ign), dtype='f32')
        return radius_ref.golden(cc, CELL)

    lines_report = []
    def out(s=''):
        print(s)
        lines_report.append(s)

    out('# v241-bf16 私有证据（build/_v241_io/run_evidence.py）')
    out('')
    out('- v218 kernel md5 `%s`' % md5_file(V218))
    out('- v241 kernel md5 `%s`' % md5_file(V241))
    out('- 参照语义格：`wrap-attrlocal-global-scan`（= v218，`tools/radius_ref.py` md5 `%s`）' % md5_file(os.path.join(ROOT, 'tools', 'radius_ref.py')))
    out('')

    BNS = (1, 3, 7)

    if which in ('all', 'A'):
        A = [
            Case('A01_f32_single', 64, 32, 2, 8, 1.0, [0, 64], [0, 32], 0, 'f32'),
            Case('A02_f16_single', 64, 32, 2, 8, 1.0, [0, 64], [0, 32], 0, 'f16'),
            Case('A03_f32_bx3by3', 64, 32, 3, 8, 1.5, [0, 20, 45, 64], [0, 10, 20, 32], 0, 'f32'),
            Case('A04_f16_bx3by3', 64, 32, 3, 8, 1.5, [0, 20, 45, 64], [0, 10, 20, 32], 0, 'f16'),
            Case('A05_f32_k_gt_n', 5, 7, 2, 16, 10.0, [0, 5], [0, 7], 0, 'f32'),
            Case('A06_f16_k_gt_n_d3', 5, 7, 3, 16, 10.0, [0, 5], [0, 7], 0, 'f16'),
            Case('A07_f32_m_gt_n', 8, 200, 3, 4, 1.0, [0, 8], [0, 200], 0, 'f32'),
            Case('A08_f16_n_gt_m', 500, 3, 2, 32, 2.0, [0, 250, 500], [0, 3], 0, 'f16'),
            Case('A09_f32_emptybatch', 40, 20, 2, 4, 1.0, [0, 15, 15, 40], [0, 8, 8, 20], 0, 'f32'),
            Case('A10_f32_r0', 30, 10, 2, 4, 0.0, [0, 30], [0, 10], 0, 'f32'),
            Case('A11_f16_k128', 200, 50, 3, 128, 1.2, [0, 120, 200], [0, 25, 50], 0, 'f16'),
            Case('A12_f32_n1m1', 1, 1, 2, 1, 5.0, [0, 1], [0, 1], 0, 'f32'),
            Case('A13_f16_ignsame', 50, 50, 2, 6, 1.2, [0, 30, 50], [0, 25, 50], 1, 'f16'),
        ]
        out('## A 组：f32/f16 无回归（v218 与 v241 逐字节相同）')
        out('')
        out('| 用例 | dtype | E | bn | v218==v241 | v241==参照 |')
        out('|---|---|---|---|---|---|')
        a_ok = 0
        a_tot = 0
        for case in A:
            for bn in BNS:
                rc18, o18, _ = run(exe218, case, bn, 'v218')
                rc41, o41, _ = run(exe241, case, bn, 'v241')
                b18 = io.open(o18, 'rb').read()
                b41 = io.open(o41, 'rb').read()
                same = (b18 == b41) and rc18 == 0 and rc41 == 0
                note = 'n/a'
                if case.r > 0:
                    g = golden(case, case.x, case.y)
                    got = load_out(o41)
                    if got.shape == g.shape:
                        note = 'yes' if int((got == g).all()) else 'NO(%d)' % int((got != g).sum())
                    else:
                        note = 'shape'
                else:
                    note = 'skip(r=0)'
                a_tot += 1
                if same and note in ('yes', 'n/a', 'skip(r=0)'):
                    a_ok += 1
                out('| %s | %s | %d | %d | %s | %s |' % (case.name, case.dtype, case.m * case.k, bn,
                                                          'yes' if same else 'NO', note))
        out('')
        out('A 组合计 %d/%d 逐字节相同（且与参照一致或 r=0 跳过）' % (a_ok, a_tot))
        out('')

    if which in ('all', 'B'):
        # bf16 用例：数值先量化成 bf16（RNE），再以「bf16 位型」和「精确扩宽后的 f32 位型」两种形式落盘。
        rng = np.random.default_rng(241)
        B = []
        specs = [
            ('B1_bf16_single_d2', 16, 8, 2, 3, 0.75, [0, 16], [0, 8], 0),
            ('B2_bf16_by2_d3', 32, 16, 3, 4, 1.0, [0, 20, 32], [0, 8, 16], 0),
            ('B3_bf16_bx3by3_d3', 24, 12, 3, 5, 0.6, [0, 8, 16, 24], [0, 4, 8, 12], 0),
            ('B4_bf16_single_d2_k6', 12, 10, 2, 6, 1.5, [0, 12], [0, 10], 0),
            ('B5_bf16_by2_d3_k8', 40, 20, 3, 8, 1.1, [0, 25, 40], [0, 10, 20], 0),
            ('B6_bf16_single_d2_k4', 8, 6, 2, 4, 2.0, [0, 8], [0, 6], 0),
        ]
        for (nm, n, m, d, k, r, px, py, ign) in specs:
            xr = rng.uniform(-2.0, 2.0, size=(n, d)).astype(np.float32)
            yr = rng.uniform(-2.0, 2.0, size=(m, d)).astype(np.float32)
            hx = bf16_rne(xr)
            hy = bf16_rne(yr)
            xw = bits_to_f32(widen_bf16(hx)).reshape(n, d).copy()
            yw = bits_to_f32(widen_bf16(hy)).reshape(m, d).copy()
            B.append((nm, Case(nm, n, m, d, k, r, px, py, ign, 'f32', x=xw, y=yw),
                      Case(nm + '_bf16in', n, m, d, k, r, px, py, ign, 'bf16', x=xr, y=yr)))
        out('## B 组：bf16 真实分岔（与 numpy fp32 精确参照比，并量 v218 的命中率）')
        out('')
        out('| 用例 | E | golden 命中槽 | v241(bf16) 命中率 | v241(f32 孪生) 命中率 | v218 误解码命中率 |')
        out('|---|---|---|---|---|---|')
        b_ok = 0
        for (nm, twin, bcase) in B:
            g = golden(twin, twin.x, twin.y)
            E = bcase.m * bcase.k
            D2 = 2 * E
            hits = int((g != -1).sum()) // 2
            stat = {}
            for tag, case in (('v241bf16', bcase), ('v241f32', twin), ('v218bf16', bcase)):
                exe = exe218 if tag == 'v218bf16' else exe241
                rc, o, info = run(exe, case, 3, tag)
                got = load_out(o)
                same_shape = (got.shape == g.shape)
                matched = int((got == g).sum()) if same_shape else -1
                stat[tag] = (rc, matched, D2, same_shape, info)
            p41 = stat['v241bf16'][1] / float(D2) if stat['v241bf16'][1] >= 0 else -1.0
            p32 = stat['v241f32'][1] / float(D2) if stat['v241f32'][1] >= 0 else -1.0
            p18 = stat['v218bf16'][1] / float(D2) if stat['v218bf16'][1] >= 0 else -1.0
            exact = (stat['v241bf16'][1] == D2) and (stat['v241f32'][1] == D2) and stat['v241bf16'][0] == 0
            if exact:
                b_ok += 1
            out('| %s | %d | %d | %.6f | %.6f | %.6f |' % (nm, E, hits, p41, p32, p18))
            print('  %s: v241bf16=%s v241f32=%s v218bf16=%s' % (nm, stat['v241bf16'][4], stat['v241f32'][4], stat['v218bf16'][4]))
        out('')
        out('B 组：%d/%d 例 `v241(bf16)` 与 `v241(f32 孪生)` 都**逐元素 = numpy 精确参照**（命中率 1.0）' % (b_ok, len(B)))
        out('')

    if which in ('all', 'C'):
        C = [
            Case('C1_bx0', 10, 5, 2, 3, 1.0, [0], [0, 5], 0, 'f32'),
            Case('C2_by0', 10, 5, 2, 3, 1.0, [0, 10], [0], 0, 'f32'),
            Case('C3_n0', 0, 5, 2, 3, 1.0, [0, 0], [0, 5], 0, 'f32'),
            Case('C4_m0', 10, 0, 2, 3, 1.0, [0, 10], [0, 0], 0, 'f32'),
            Case('C5_k0', 10, 5, 2, 0, 1.0, [0, 10], [0, 5], 0, 'f32'),
            Case('C6_r0', 10, 5, 2, 3, 0.0, [0, 10], [0, 5], 0, 'f32'),
            Case('C7_nm0', 0, 0, 2, 3, 1.0, [0, 0], [0, 0], 0, 'f32'),
        ]
        # r=0 的用例里塞一对完全重合的点，让「d2 <= 0」这条边被真正踩到（仍与 v218 比即可）
        C[5].x[0] = np.float32(0.5)
        C[5].y[0] = np.float32(0.5)
        out('## C 组：退化输入（rc / 哨兵 / 777 残留；v241 与 v218 逐字节对比）')
        out('')
        out('| 用例 | dtype | bn | v241 rc | canary | 777 残留 | v241==v218 |')
        out('|---|---|---|---|---|---|---|')
        c_ok = 0
        c_tot = 0
        for base in C:
            for dtp in ('f32', 'f16', 'bf16'):
                case = Case(base.name + '_' + dtp, base.n, base.m, base.d, base.k, base.r,
                            base.px, base.py, base.ign, dtp,
                            x=None if base.n == 0 else np.zeros((base.n, base.d), np.float32),
                            y=None if base.m == 0 else np.zeros((base.m, base.d), np.float32))
                if base.name == 'C6_r0':
                    case.x = np.zeros((base.n, base.d), np.float32)
                    case.y = np.zeros((base.m, base.d), np.float32)
                for bn in (1, 3):
                    rc41, o41, info41 = run(exe241, case, bn, 'v241')
                    rc18, o18, info18 = run(exe218, case, bn, 'v218')
                    canary = 0
                    res = 0
                    for kv in info41.split():
                        if kv.startswith('canary='):
                            canary = int(kv.split('=')[1])
                        if kv.startswith('res777='):
                            res = int(kv.split('=')[1])
                    same = io.open(o41, 'rb').read() == io.open(o18, 'rb').read()
                    c_tot += 1
                    if rc41 == 0 and canary == 0 and res == 0 and same:
                        c_ok += 1
                    out('| %s | %s | %d | %d | %d | %d | %s |' % (base.name, dtp, bn, rc41, canary, res,
                                                                  'yes' if same else 'NO'))
        out('')
        out('C 组：%d/%d 组 rc=0、哨兵完好、无 777 残留、且与 v218 逐字节相同' % (c_ok, c_tot))
        out('')

    write_text(os.path.join(HERE, 'REPORT.md'), '\n'.join(lines_report) + '\n')


if __name__ == '__main__':
    main()
