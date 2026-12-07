# -*- coding: utf-8 -*-
"""[v2122-t32-clean-c3c4c5] T32 止损包（c6 kAny 回退）定向验证。

唯一变量：`op_kernel/radius.cpp` `kAny = false` + `op_host/radius.cpp` `kAny_h` 删除 / `kW_h` 回退
⇒ c6 形状回到 T26（v2102）的 CSR 准入门，T31 的 c3/c4/c5 收益逐字保留。

四道证据（全部本机 CPU 桩，只证语义/门控，不是性能证据）：

0) **门控等价性（静态）**
   - host：本包 `kW_h` + `csr_shaped` 表达式（去注释、压空白）必须与 `v2102-c3-csr-unlock` **逐字相同**；
   - kernel：`kAny == false`，且 `if (!kAny)` 块内的四条形状闸与 `v2102` 的同名闸**逐字相同**
     （v2102 是 `n < 4096 || m > 131072` 合写、无 wrapper；本包拆成两条 + wrapper，语义等价）。

1) **40 线程真同步 CSR（ch.DRV，真 40 线程 + HostBar 栅栏）**
   - c3/c4/c5 形状：40/40 核 ok=1（全进 CSR）、A/B 两列逐字节相同、unwritten=0、viol=0；
   - c6 形状（k ∈ {1,2,3,4,8,12,16,32} 与 m 放大档）：干净回退（ok=0 全核一致、无崩溃、
     A/B 逐字节相同、unwritten=0、viol=0）。
   - 保留 v2102 `kW` 档（k=12, n<=8192）**仍能进** CSR 的对照格 ⇒ 证明本包不是"把 CSR 全关掉"。

2) **us4 四格 + 多批 seg 回归（T31 已验形状不退化）**：单批/多批、fp16/fp32、D=2/3、ign=0/1。

3) **`_suite_vec` 的 29 用例矩阵（A 列标量链 vs B 列向量臂，逐字节）**：冻结的
   `build/_suite_vec.py` 的 **B 列在本机编不过**，缺的全是**冻结 shim 的缺口**
   （`build/research/2dtile/shim2dt.h` 缺 `HardEvent::MTE2_S`、`Sort32`/`MrgSort`/`MrgSortSrcList`
   与一个 `Cast` 重载），父包 `v2121-t31-combo` / 祖父 `v2116-t29-combo` 报**同一族** error
   ⇒ 与本包无关（本脚本把两列 error 计数打印出来作对照）。这一段在**生成的 TU 里**补两处
   （`shim2dt.h` 后追加 `_run_v2120_child.py` 的 `SORT_STUB`；`HardEvent::MTE2_S` 文本替换成
   `MTE2_V`，做法同 `build/v1988_c6_lanes.py`），**不动任何冻结文件**，然后按 `_suite_vec` 的
   原判据（A 与 B 落盘逐字节相同）跑同一组 29 用例，bn=1 与判题拓扑 bn=40 各一遍。

用法：python -X utf8 -B build/v2122_verify.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2122-t32-clean-c3c4c5'
PARENT = 'v2121-t31-combo'
REF = 'v2102-c3-csr-unlock'                  # c6 门控回退参照（T26）
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2122_verify_out')
os.makedirs(OUTD, exist_ok=True)

AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

# 复用 v2120 的 SORT_STUB / PROBE_STUB / 40 线程真同步 CSR 驱动（只读引用）
CHILD_PY = os.path.join(ROOT, 'build', 'v2120_verify_fp16', '_run_v2120_child.py')
spec2 = importlib.util.spec_from_file_location('_child2120', CHILD_PY)
ch = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(ch)

DRV_CSR = ch.DRV

DRV_US4 = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <vector>
#include <string>

static void fill_pts(std::vector<float> &v, int64_t n, int d, uint32_t seed) {
    v.resize((size_t)(n * d));
    uint32_t s = seed;
    for (int64_t i = 0; i < n * d; ++i) {
        s = s * 1664525u + 1013904223u;
        v[(size_t)i] = (float)(s & 0xFFFFu) * (1.0f / 65536.0f);
    }
}

static void pack_pts(const std::vector<float> &src, std::vector<uint8_t> &dst, bool fp16) {
    if (!fp16) {
        dst.resize(src.size() * sizeof(float));
        std::memcpy(dst.data(), src.data(), dst.size());
    } else {
        dst.resize(src.size() * sizeof(uint16_t));
        uint16_t *p = reinterpret_cast<uint16_t *>(dst.data());
        for (size_t i = 0; i < src.size(); ++i) { p[i] = half_quant(src[i]); }
    }
}

static bool run_us4_case(const char *name, int64_t n, int64_t m, int d, int64_t k,
                         float rr, bool fp16, bool ign, int bx, int by, int bn) {
    std::vector<float> xf, yf;
    fill_pts(xf, n, d, 1337u + (uint32_t)n + (uint32_t)(m * 7));
    fill_pts(yf, m, d, 7331u + (uint32_t)m + (uint32_t)(k * 13));
    std::vector<uint8_t> xb, yb;
    pack_pts(xf, xb, fp16);
    pack_pts(yf, yb, fp16);

    std::vector<int64_t> px((size_t)(bx + 1), 0), py((size_t)(by + 1), 0);
    for (int i = 0; i <= bx; ++i) px[(size_t)i] = n * i / bx;
    for (int i = 0; i <= by; ++i) py[(size_t)i] = m * i / by;

    const bool seg = (bx > 1 || by > 1);
    std::vector<int64_t> oRef((size_t)(m * k * 2 + 16), -999);
    std::vector<int64_t> oVec((size_t)(m * k * 2 + 16), -999);
    int64_t *r0 = (int64_t *)((((uintptr_t)oRef.data()) + 63u) & ~(uintptr_t)63u);
    int64_t *v0 = (int64_t *)((((uintptr_t)oVec.data()) + 63u) & ~(uintptr_t)63u);

    for (int64_t b = 0; b < by; ++b) {
        const int64_t yb0 = py[(size_t)b], yb1 = py[(size_t)(b + 1)];
        const int64_t xb_idx = (b < bx) ? b : (bx - 1);
        const int64_t xb0 = seg ? px[(size_t)xb_idx] : 0;
        for (int64_t qi = yb0; qi < yb1; ++qi) {
            int64_t cnt = 0;
            float qv[3] = {0, 0, 0};
            for (int t = 0; t < d; ++t) {
                qv[t] = fp16 ? ref_half(reinterpret_cast<const uint16_t *>(yb.data())[qi * d + t])
                             : reinterpret_cast<const float *>(yb.data())[qi * d + t];
            }
            for (int pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jlo = (pass == 0) ? xb0 : 0;
                const int64_t jhi = (pass == 0) ? n : xb0;
                for (int64_t j = jlo; j < jhi && cnt < k; ++j) {
                    if (ign && j == qi) continue;
                    float d2 = 0.0f;
                    for (int t = 0; t < d; ++t) {
                        float xv = fp16 ? ref_half(reinterpret_cast<const uint16_t *>(xb.data())[j * d + t])
                                        : reinterpret_cast<const float *>(xb.data())[j * d + t];
                        float df = xv - qv[t];
                        d2 += df * df;
                    }
                    if (d2 <= rr * rr) {
                        r0[qi * k + cnt] = qi;
                        r0[m * k + qi * k + cnt] = j;
                        ++cnt;
                    }
                }
            }
            for (; cnt < k; ++cnt) {
                r0[qi * k + cnt] = -1;
                r0[m * k + qi * k + cnt] = -1;
            }
        }
    }

    int smOk = 0;
    for (int bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = m; a.k = k; a.by = by; a.bx = bx; a.n = n;
        a.q0 = m * bid / bn; a.q1 = m * (bid + 1) / bn;
        a.r2 = rr * rr; a.r = rr; a.ignSame = ign;
        a.x = xb.data(); a.y = yb.data();
        a.px = px.data(); a.py = py.data();
        a.seg = seg; a.probe = false; a.bhead = false;
        a.o0 = v0; a.o1 = v0 + (size_t)(m * k);
        a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = bn; a.bid = bid;

        bool done = false;
        if (!a.seg) {
            if (d == 2) {
                done = fp16 ? RadiusSmallDirect<2, true>(a, a.q0, a.q1, 0, n, 0, n, true)
                            : RadiusSmallDirect<2, false>(a, a.q0, a.q1, 0, n, 0, n, true);
            } else {
                done = fp16 ? RadiusSmallDirect<3, true>(a, a.q0, a.q1, 0, n, 0, n, true)
                            : RadiusSmallDirect<3, false>(a, a.q0, a.q1, 0, n, 0, n, true);
            }
            if (done) ++smOk;
        }
        if (!done) {
            if (d == 2) {
                if (fp16) RadiusRunRange<2, true>(a); else RadiusRunRange<2, false>(a);
            } else {
                if (fp16) RadiusRunRange<3, true>(a); else RadiusRunRange<3, false>(a);
            }
        }
    }

    int64_t diff = 0;
    for (int64_t i = 0; i < m * k * 2; ++i) {
        if (r0[i] != v0[i]) ++diff;
    }
    std::printf("US4 %-18s n=%-5lld m=%-4lld d=%d k=%-2lld f16=%d seg=%d(%d/%d) bn=%-2d smOk=%d/%d diff=%lld %s\n",
                name, (long long)n, (long long)m, d, (long long)k, (int)fp16, (int)seg, bx, by, bn,
                smOk, bn, (long long)diff, diff == 0 ? "PASS" : "FAIL");
    return diff == 0;
}

int main() {
    bool ok = true;
    ok &= run_us4_case("c1-f32-n256",  256, 75, 3, 32, 0.35f, false, false, 1, 1, 15);
    ok &= run_us4_case("c1-f32-n300",  300, 75, 3, 32, 0.35f, false, true,  1, 1, 15);
    ok &= run_us4_case("c7-f16-n256",  256, 75, 3, 32, 0.35f, true,  false, 1, 1, 15);
    ok &= run_us4_case("c7-f16-n300",  300, 75, 3, 32, 0.35f, true,  true,  1, 1, 15);
    ok &= run_us4_case("c2-seg-f32",   512, 48, 2, 16, 0.25f, false, false, 4, 4, 16);
    ok &= run_us4_case("c2-seg-ign",   512, 48, 2, 16, 0.25f, false, true,  4, 4, 16);
    ok &= run_us4_case("c8-seg-f16",   512, 48, 2, 16, 0.25f, true,  false, 1, 4, 16);
    ok &= run_us4_case("c8-seg-bx4",   512, 48, 2, 16, 0.25f, true,  false, 4, 4, 16);
    return ok ? 0 : 1;
}
'''

FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('  FAIL ' + msg)


def strip_comments(t):
    """行级去注释（// 与 /* */），行号保持不变（等长空格替换）。"""
    res = []
    inblk = False
    for line in t.split('\n'):
        keep = []
        i = 0
        n = len(line)
        while i < n:
            if inblk:
                j = line.find('*/', i)
                if j < 0:
                    keep.append(' ' * (n - i)); i = n
                else:
                    keep.append(' ' * (j + 2 - i)); i = j + 2; inblk = False
            else:
                j = line.find('//', i)
                k = line.find('/*', i)
                if j < 0 and k < 0:
                    keep.append(line[i:]); i = n
                elif k < 0 or (j >= 0 and j < k):
                    keep.append(line[i:j]); i = n
                else:
                    keep.append(line[i:k]); i = k; inblk = True
        res.append(''.join(keep))
    return '\n'.join(res)


def norm(s):
    return ' '.join(s.split())


def read_txt(p):
    return io.open(p, encoding='utf-8').read()


def slice_between(txt, a, b):
    i = txt.find(a)
    if i < 0:
        return None
    j = txt.find(b, i + len(a))
    if j < 0:
        return None
    return txt[i:j]


# ---------------------------------------------------------------- 0) 门控等价性
def part0_gates():
    print('=== 0) 门控等价性（host csr_shaped / kernel kAny 闸 vs %s）===' % REF)
    h_new = strip_comments(read_txt(HOST))
    h_ref = strip_comments(read_txt(os.path.join(ROOT, 'ops', 'radius', REF, 'op_host', 'radius.cpp')))
    a = slice_between(h_new, 'const bool kW_h', 'const uint32_t USE_CSR')
    b = slice_between(h_ref, 'const bool kW_h', 'const uint32_t USE_CSR')
    if a is None or b is None:
        fail('0a 抽不到 csr_shaped 块（本包=%s 参照=%s）' % (a is not None, b is not None))
    elif norm(a) != norm(b):
        fail('0a host csr_shaped 与 %s 不一致：\n   new=%s\n   ref=%s' % (REF, norm(a), norm(b)))
    else:
        print('  0a host `kW_h`+`csr_shaped` 与 %s 逐字相同（去注释/压空白后 %d B）' % (REF, len(norm(a))))

    k_new = read_txt(KERNEL)
    k_ref = read_txt(os.path.join(ROOT, 'ops', 'radius', REF, 'op_kernel', 'radius.cpp'))
    if 'const bool kAny = false;' not in strip_comments(k_new):
        fail('0b 本包 kernel 里 `const bool kAny = false;` 不成立（kAny 又活了？）')
    else:
        print('  0b kernel `kAny == false` 确认（c6 新放行门关闭）')
    cn = strip_comments(k_new)
    cr = strip_comments(k_ref)
    checks = [
        ('n 下界 4096', 'if (a.n < 4096) { return false; }', 'a.n < 4096'),
        ('m 上界 131072', 'if (a.m > 131072) { return false; }', 'a.m > 131072'),
        ('m 下界 (kW?1024:512)',
         'if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }',
         'a.m < (kW ? (int64_t)1024 : (int64_t)512)'),
        ('kW 档 k in [9,31] ∧ n<=8192',
         'if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }',
         'a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192'),
        ('!kW 档 k 下界/上界',
         'else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {',
         '? (a.k < 16) : (a.k < 32)'),
    ]
    for name, txt_new, txt_ref in checks:
        if norm(txt_new) not in norm(cn):
            fail('0c kernel 缺 %s 闸：%s' % (name, txt_new[:70]))
        elif norm(txt_ref) not in norm(cr):
            fail('0c 参照包 %s 里找不到同名闸（判据失效）：%s' % (REF, txt_ref[:60]))
        else:
            print('  0c kernel 闸「%s」= %s 逐字同形' % (name, REF))
    print('  （v2102 把 n/m 合写成 `a.n < 4096 || a.m > 131072`；本包拆两条，语义等价）')


# ---------------------------------------------------------------- 编译
def compile_tu(tag, vec, drv):
    with io.open(os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h'), encoding='utf-8') as f:
        shim = f.read()
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
        shim += ch.SORT_STUB
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// auto-gen v2122_verify %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// scalar ref',
        '#define RADIUS_PROBE 1' if vec else '',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('Compile failed: %s' % tag)
    print('  Compile OK: %s.exe' % tag)
    return exe


# c6 形状在 T32 必须**一致回退**（ok=0），c3/c4/c5 必须 40/40 进 CSR（ok=1）。
# 末尾多一列说明：'CSR' / 'FB'（fallback）。
CSR_CASES = [
    # --- c6 派生档：T31 的 kAny 放行区（现在必须干净回退）---
    ('c6-k1-fb',       4096,  4096, 2,  1, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k2-fb',       4096,  4096, 2,  2, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k3-fb',       4096,  4096, 2,  3, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k1-m16k',     4096, 16384, 2,  1, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k2-m16k',     4096, 16384, 2,  2, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k3-m16k',     4096, 16384, 2,  3, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k2-m64k',     4096, 65536, 2,  2, 0.1200, 0, 0, 0, 0, 0, 'FB'),   # T31 的 m<=163840 档
    ('c6-k3-m32k',     4096, 32768, 2,  3, 0.1200, 0, 0, 0, 0, 0, 'FB'),   # C6-2 qInO0 拆分区
    ('c6-k4-d2',       4096,  4096, 2,  4, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k8-d2',       4096,  4096, 2,  8, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k16-d2',      6144,  4096, 2, 16, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k8-ign',      4096,  4096, 2,  8, 0.1200, 0, 1, 1, 0, 0, 'FB'),
    # --- 反证：v2102 的 kW 档仍必须**能进** CSR（证明不是把 CSR 全关掉）---
    ('c6-k12-kw',      6144,  4096, 2, 12, 0.1200, 0, 0, 0, 0, 1, 'CSR'),
    ('c6-k9-kw',       4096,  4096, 2,  9, 0.1200, 0, 0, 0, 0, 1, 'CSR'),
    ('c6-k32-d2',      6144,  4096, 2, 32, 0.1200, 0, 0, 0, 0, 1, 'CSR'),
    # --- c3 / c4 / c5：T31 已验形状仍必须 40/40 进 CSR ---
    ('c3-f16-k64',    16384,  1252, 2, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-f16-k24',    16384,  8192, 2, 24, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-f16-n4k',     4096,   512, 2, 16, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-d3-f16',     61440,  5120, 3, 64, 0.1000, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-d3-f32',     61440,  5120, 3, 64, 0.1000, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-d2-k64',     20480,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-d2-dense',   20480,  4096, 2, 64, 0.2500, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-d2-hot',     20480,  4096, 2, 64, 0.1260, 0, 0, 1, 1, 1, 'CSR'),
    ('c4-d2-ign',     20480,  4096, 2, 64, 0.1260, 0, 1, 1, 0, 1, 'CSR'),
    # --- 其它薄路径回退一致性 ---
    ('fb-small-m',    61440,   256, 3, 64, 0.1000, 0, 0, 0, 0, 0, 'FB'),
]


def part1_us4(exeU):
    print('\n=== 1) us4 四格 + 多批 seg 回归（T31 已验形状）===')
    pu = subprocess.run([exeU], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(pu.stdout.rstrip())
    if pu.returncode != 0:
        if pu.stderr:
            print('STDERR:', pu.stderr[-2000:])
        fail('1 us4 回归失败')


def part2_csr(exeA, exeB):
    print('\n=== 2) 40 线程真同步 CSR（c3/c4/c5 进 / c6 干净回退）===')
    ncsr = nfb = 0
    for (name, n, m, d, k, r, f16, ign, same, hot, exp_csr, kind) in CSR_CASES:
        outA = os.path.join(OUTD, '%s_A.bin' % name)
        outB = os.path.join(OUTD, '%s_B.bin' % name)
        args = [str(n), str(m), str(d), str(k), '%.6f' % r, str(f16), str(ign), str(same), str(hot)]
        pA = subprocess.run([exeA, outA] + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
        pB = subprocess.run([exeB, outB] + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if pA.returncode != 0 or pB.returncode != 0:
            fail('%s: exec rcA=%d rcB=%d errB=%s' % (name, pA.returncode, pB.returncode,
                                                     (pB.stderr or '').strip()[-300:]))
            continue
        bA = open(outA, 'rb').read()
        bB = open(outB, 'rb').read()
        eq = (bA == bB)
        csr_line = ''
        for ln in (pB.stdout or '').splitlines():
            if ln.startswith('CSR '):
                csr_line = ln
        ok_cnt = -1
        unw0 = unw1 = viol = -1
        nqsum = -1
        for tok in csr_line.split():
            if tok.startswith('ok='):
                ok_cnt = int(tok.split('=')[1])
            elif tok.startswith('unwritten0='):
                unw0 = int(tok.split('=')[1])
            elif tok.startswith('unwritten1='):
                unw1 = int(tok.split('=')[1])
            elif tok.startswith('viol='):
                viol = int(tok.split('=')[1])
            elif tok.startswith('nqsum='):
                nqsum = int(tok.split('=')[1])
        exp_ok = 40 if exp_csr else 0
        passed = eq and (ok_cnt == exp_ok) and (unw0 == 0) and (unw1 == 0) and (viol == 0) and (nqsum == m)
        if exp_csr:
            ncsr += 1
        else:
            nfb += 1
        print('  %-14s %-3s n=%-5d m=%-5d d=%d k=%-2d f16=%d ign=%d A==B:%-5s ok=%2d/40 unw=%d/%d viol=%d nq=%d %s' % (
            name, kind, n, m, d, k, f16, ign, str(eq), ok_cnt, unw0, unw1, viol, nqsum,
            'PASS' if passed else 'FAIL'))
        if not passed:
            fail('%s(eq=%s,ok=%d/%d,unw=%d/%d,viol=%d,nq=%d/%d)' % (
                name, eq, ok_cnt, exp_ok, unw0, unw1, viol, nqsum, m))
    print('  汇总：进 CSR %d 例 / 一致回退 %d 例' % (ncsr, nfb))


# ---------------------------------------------------------------- 3) 29 用例矩阵
MATRIX = [
    ('n256-d2-k8', 256, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n257-d3-k32', 257, 97, 3, 32, 6.0, 'f32', False, False, 400),
    ('n1025-d2-k8', 1025, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n1025-d3-k8', 1025, 33, 3, 8, 6.0, 'f32', False, False, 400),
    ('n1025-d3-f16-k32', 1025, 97, 3, 32, 6.0, 'f16', False, False, 400),
    ('n2048-d2-k8', 2048, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n2049-d2-k16', 2049, 33, 2, 16, 6.0, 'f32', False, False, 400),
    ('n4097-d2-k8', 4097, 40, 2, 8, 6.0, 'f32', False, False, 400),
    ('n4097-d3-k8', 4097, 40, 3, 8, 6.0, 'f32', False, False, 400),
    ('n4097-d2-f16-k8', 4097, 40, 2, 8, 6.0, 'f16', False, False, 400),
    ('n4097-d3-k64', 4097, 40, 3, 64, 6.0, 'f32', False, False, 400),
    ('n16385-d2-k32', 16385, 33, 2, 32, 6.0, 'f32', False, False, 400),
    ('dense-d2-n4097', 4097, 33, 2, 8, 2.0, 'f32', False, False, 4),
    ('dense-d3-n1025', 1025, 97, 3, 8, 2.0, 'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097, 33, 2, 8, 2.0, 'f16', False, False, 4),
    ('fullk8-d2-n4097', 4097, 4097, 2, 8, 100.0, 'f32', False, True, 4),
    ('fullk64-d3-n1025', 1025, 1025, 3, 64, 100.0, 'f32', False, True, 4),
    ('r0-d2-n4097', 4097, 40, 2, 8, 0.0, 'f32', False, False, 400),
    ('r0-d3-n1025', 1025, 97, 3, 8, 0.0, 'f32', False, False, 400),
    ('ign-d2-n1025', 1025, 1025, 2, 16, 6.0, 'f32', True, True, 400),
    ('ign-d3-n1025-f16', 1025, 1025, 3, 8, 6.0, 'f16', True, True, 400),
    ('f16-d3-n4097-k32', 4097, 97, 3, 32, 6.0, 'f16', False, False, 400),
    ('f16-d2-n2049-k4', 2049, 33, 2, 4, 6.0, 'f16', False, False, 400),
    ('sparse-k64-d2-n2049', 2049, 33, 2, 64, 6.0, 'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256', 256, 75, 2, 64, 6.0, 'f32', False, False, 400),
    ('m75-k128-d2-n256', 256, 75, 2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097', 4097, 33, 2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097', 4097, 33, 2, 16, 6.0, 'f32', False, False, 100),
]


def part3_matrix():
    print('\n=== 3) _suite_vec 的 29 用例矩阵（A 标量链 vs B 向量臂，逐字节）===')
    # 冻结 _suite_vec 的 B 列在本机编不过（shim2dt.h 缺口，父包同族同样报错）⇒ 只在生成的 TU 里补：
    #   ① 追加 SORT_STUB（排序族桩，来自 build/v2120_verify_fp16/_run_v2120_child.py）；
    #   ② B 列 core 里 `HardEvent::MTE2_S` → `MTE2_V`（同 build/v1988_c6_lanes.py 的做法）。
    shim2 = read_txt(ab.SHIM)
    drv = read_txt(ab.DRV)
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    coreB = core.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')

    def compose3(vec, tag):
        sh = shim2
        if vec:
            for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
                sh = sh.replace(pat, 'static thread_local ' + pat[len('static '):])
            sh += ch.SORT_STUB
        parts = [
            '// auto-gen v2122_verify part3 %s' % tag,
            ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
            sh,
            'using namespace AscendC;',
            '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
            coreB if vec else core, drv,
        ]
        tu = os.path.join(OUTD, '_tu_suite_%s.cpp' % tag)
        with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(parts))
        exe = os.path.join(OUTD, '_suite_%s.exe' % tag)
        p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            sys.stderr.write((p.stdout or '') + (p.stderr or ''))
            fail('3 编译 %s 失败' % tag)
            return None
        print('  编译 OK: %s' % os.path.basename(exe))
        return exe

    exA = compose3(False, 'A')
    exB = compose3(True, 'B')
    if exA is None or exB is None:
        print('  （冻结 _suite_vec.py 的 B 列 error 数：见 build/v2122_suite_vec_log.txt）')
        return
    npass = nfail = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in MATRIX:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        line = '  %-22s ' % name
        case_ok = True
        for bn in (1, 40):
            oA = os.path.join(OUTD, 'suite.%s.bn%d.A.bin' % (name, bn))
            oB = os.path.join(OUTD, 'suite.%s.bn%d.B.bin' % (name, bn))
            rA, eA = ab.run(exA, c, oA, bn)
            rB, eB = ab.run(exB, c, oB, bn)
            if rA is None or rB is None:
                fail('3 %s bn=%d 运行失败 A=%s B=%s' % (name, bn, (eA or '')[-160:], (eB or '')[-160:]))
                line += ' bn%d=CRASH' % bn
                case_ok = False
                continue
            eq = (rA == rB)
            tail = ''
            if not eq:
                lim = min(len(rA), len(rB))
                p0 = next((t for t in range(lim) if rA[t] != rB[t]), lim)
                tail = ' 首个差异@%d' % p0
                case_ok = False
            line += ' bn%d[A==B:%s%s]' % (bn, eq, tail)
        if case_ok:
            npass += 1
        else:
            nfail += 1
        print(line)
    print('  29 用例 × 2 档（bn=1 / bn=40）= %d 次逐字节对拍：PASS %d / FAIL %d'
          % (2 * len(MATRIX), 2 * npass, 2 * nfail))


def main():
    if '--only3' in sys.argv:
        part3_matrix()
    else:
        part0_gates()
        print('\n=== 编译（scalar A / vector B / us4）===')
        exeA = compile_tu('csr_A', False, DRV_CSR)
        exeB = compile_tu('csr_B', True, DRV_CSR)
        exeU = compile_tu('us4_B', True, DRV_US4)
        part1_us4(exeU)
        part2_csr(exeA, exeB)
        part3_matrix()
    print('\n=== SUMMARY ===')
    if FAILS:
        print('RESULT: FAIL (%d)' % len(FAILS))
        for f in FAILS[:20]:
            print('   - ' + f)
        sys.exit(1)
    print('RESULT: PASS (门控等价 / us4 / 40 线程 CSR / 29 用例矩阵 全绿)')


if __name__ == '__main__':
    main()
