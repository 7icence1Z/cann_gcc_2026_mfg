# -*- coding: utf-8 -*-
"""v2123 / v2124 定向验证（本机 CPU 桩，只证语义 / 门控 / 分支覆盖，**不是性能证据**）。

被验的两个包（同一个父包链：v2122-t32-clean-c3c4c5）：
  A) `v2123-us4-c2segrot`  = v2122 + v2111 的 segRot/multiB 薄路径（gate 到 bx>1 ∧ D==2 ∧ !fp16）
                              + 入口 `tvSpin` 未初始化读的清理（K3/K4 + H1）+ `qseg<=qcur` 的 fail-closed 硬化
  B) `v2124-us4-fastentry` = v2123 + 入口 tiling 读取形态（48 B `DataCopyPad` ⇒ 64 B `DataCopy`）

四道证据：
  0) 门控等价性（静态）：CSR 门控与 v2102 逐字同（v2122 的 T32 止损不许被踩）、`kAny == false`、
     `segB`/`fastOK` 的唯一变量落点、`multiB` 的 fail-closed 闸、`tvSpin`/`td_.spin` 零读者、
     v2124 的 64 B ABI（sizeof 断言 + 16 槽偏移 + 普通 `DataCopy` 落点）。
  1) us4 多批矩阵（`DRV_US4`，逐字节对 C++ golden）：**插桩 `-DV2111_PROBE`**，报
     `g_v2111_mb_enter/_seg/_rot/_q` 的真实执行增量 —— 只看"全绿"无法判断新支到底跑没跑（AGENTS §9 ⑳）。
     覆盖：`bx>1` 多批 / `by=1`（rb≡0）/ `bx<by` / `bx>by` / 末 x 批为空（rb≡n）/ 不均匀 ptr /
     空 y 批（ptr 相邻相等）/ `n=64` 与 `n=2048` 边界 / `k%8!=0`（含 64 B 对齐部分回退）/
     `ignore_same_index` / `r=0` / 稠密 / **每核查询数 16↔17 边界**（薄路径的 `nq>16` fail-closed 闸）/
     bn=1、2、7、20。
  2) 40 线程真同步 CSR（c3/c4/c5 40/40 进、c6 一致回退）—— v2123/v2124 不该动它，必须逐例与父包同结论。
  3) 冻结 `_suite_vec.py` 的 29 用例矩阵 × (bn=1, bn=40) A/B 逐字节（B 列在生成的 TU 里补冻结 shim 的缺口，
     不动任何冻结文件；父包 v2122 报同一族 shim error ⇒ 与本包无关）。

用法：python -X utf8 -B build\v2123_v2124_verify.py [v2123] [v2124] [--skip3]
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKGS = ['v2123-us4-c2segrot', 'v2124-us4-fastentry']

AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)

CHILD = os.path.join(ROOT, 'build', 'v2120_verify_fp16', '_run_v2120_child.py')
spec2 = importlib.util.spec_from_file_location('_child2120', CHILD)
ch = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(ch)

# 父包（v2122）的验证脚本：复用它的 DRV_CSR / CSR_CASES / MATRIX / part2 / part3 / 文本工具。
V22 = os.path.join(ROOT, 'build', 'v2122_verify.py')
spec3 = importlib.util.spec_from_file_location('_v22', V22)
v22 = importlib.util.module_from_spec(spec3); spec3.loader.exec_module(v22)

FAILS = v22.FAILS
fail = v22.fail
read_txt = v22.read_txt
strip_comments = v22.strip_comments
norm = v22.norm


def paths(pkg):
    d = os.path.join(ROOT, 'ops', 'radius', pkg)
    return (os.path.join(d, 'op_kernel', 'radius.cpp'),
            os.path.join(d, 'op_host', 'radius.cpp'),
            os.path.join(d, 'op_kernel', 'radius_tiling.h'),
            os.path.join(ROOT, 'build', 'v2123_v2124_out', pkg))


# ============================================================ 1) us4 驱动（多批 / 空批 / 边界）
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

//   pmode: 0 = 均匀切分；1 = 不均匀但严格递增；2 = 第 0 批为空（ptr 相邻元素相等）；
//          3 = 只有最后一批非空；4 = 末批之前的最后一段为空（⇒ 末批 `rb == n` 的恒等旋转边界）。
static void build_ptr(std::vector<int64_t> &p, int64_t total, int cnt, int pmode) {
    p.assign((size_t)(cnt + 1), 0);
    if (cnt <= 0) { p[0] = total; return; }
    if (pmode == 1) {
        p[0] = 0;
        for (int i = 1; i < cnt; ++i) {
            int64_t base = total * (int64_t)i / (int64_t)cnt;
            int64_t jit  = (int64_t)((i * 37) % 11) - 5;        // [-5, 5]
            int64_t v    = base + jit;
            if (v < p[(size_t)i - 1] + 1) { v = p[(size_t)i - 1] + 1; }
            if (v > total - (int64_t)(cnt - i)) { v = total - (int64_t)(cnt - i); }
            p[(size_t)i] = v;
        }
        p[(size_t)cnt] = total;
    } else if (pmode == 2 && cnt >= 2) {
        for (int i = 0; i <= cnt; ++i) { p[(size_t)i] = total * (int64_t)i / (int64_t)cnt; }
        p[1] = p[0];                                            // 第 0 批空
    } else if (pmode == 3 && cnt >= 2) {
        for (int i = 0; i < cnt; ++i) { p[(size_t)i] = 0; }     // 前 cnt-1 批全空
        p[(size_t)cnt] = total;
    } else if (pmode == 4 && cnt >= 2) {
        for (int i = 0; i <= cnt; ++i) { p[(size_t)i] = total * (int64_t)i / (int64_t)cnt; }
        p[(size_t)(cnt - 1)] = total;                           // 最后一个 x 批也空 ⇒ px[cnt-1] == n
    } else {
        for (int i = 0; i <= cnt; ++i) { p[(size_t)i] = total * (int64_t)i / (int64_t)cnt; }
    }
}

static bool run_us4_case(const char *name, int64_t n, int64_t m, int d, int64_t k, float rr,
                         bool fp16, bool ign, int bx, int by, int bn, int pmode) {
    std::vector<float> xf, yf;
    fill_pts(xf, n, d, 1337u + (uint32_t)n + (uint32_t)(m * 7));
    fill_pts(yf, m, d, 7331u + (uint32_t)m + (uint32_t)(k * 13));
    std::vector<uint8_t> xb, yb;
    pack_pts(xf, xb, fp16);
    pack_pts(yf, yb, fp16);

    std::vector<int64_t> px, py;
    build_ptr(px, n, bx, pmode);
    build_ptr(py, m, by, pmode);

    const bool seg = (bx > 1 || by > 1);
    std::vector<int64_t> oRef((size_t)(m * k * 2 + 64), -999);
    std::vector<int64_t> oVec((size_t)(m * k * 2 + 64), -999);
    int64_t *r0 = (int64_t *)((((uintptr_t)oRef.data()) + 63u) & ~(uintptr_t)63u);
    int64_t *v0 = (int64_t *)((((uintptr_t)oVec.data()) + 63u) & ~(uintptr_t)63u);
    for (int64_t i = 0; i < m * k * 2; ++i) { r0[i] = -999; v0[i] = -999; }

    // ---------------- golden（题面口径：批内按 x 扫描序、批内截断、禁止跨批配对）----------------
    for (int64_t b = 0; b < by; ++b) {
        const int64_t yb0 = py[(size_t)b], yb1 = py[(size_t)(b + 1)];
        const int64_t xbi = (b < bx) ? b : (bx - 1);
        const int64_t xb0 = seg ? px[(size_t)xbi] : 0;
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

    // ---------------- 入口门控的**逐条镜像**（用来算"这一核本该进薄路径吗"）----------------
    const int64_t kk8  = ((k + 7) / 8) * 8;
    const int64_t nqMx = (m + bn - 1) / bn;
    bool gate = seg && (bx > 1) && (bx <= 64) && (by >= 1) && (d == 2) && (!fp16) && (rr > 0.0f) &&
                (n >= 64) && (n <= 2048) && (k >= 1) && (k <= 64) &&
                ((nqMx * (int64_t)(d * 4)) <= 1536);
    if (gate) {
        if (kk8 == k) { gate = (nqMx <= 16); }
        else          { gate = (nqMx * kk8 <= 1024); }
    }

    const int64_t e = m * k;                                    // 入口传的 `ze`
    const long long e0 = g_v2111_mb_enter, s0 = g_v2111_mb_seg, t0 = g_v2111_mb_rot, q0 = g_v2111_mb_q;
    int segRotDone = 0, expCores = 0, coreWithQ = 0;
    for (int bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = m; a.k = k; a.by = by; a.bx = bx; a.n = n;
        a.q0 = m * bid / bn; a.q1 = m * (bid + 1) / bn;
        const bool hasQ = (a.q1 > a.q0);
        if (hasQ) { ++coreWithQ; }
        a.r2 = rr * rr; a.r = rr; a.ignSame = ign;
        a.x = xb.data(); a.y = yb.data();
        a.px = px.data(); a.py = py.data();
        a.seg = seg; a.probe = false; a.bhead = false;
        a.o0 = v0; a.o1 = v0 + (size_t)(m * k);
        a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = bn; a.bid = bid;

        // 这一核是否**本该**被放行（与 ① L2309 的 n≥64/n≤2048/k/… ② L2320 的 bx/by/nq ③ L2329 的
        // nq≤16（或 tot8≤1024）④ 32 B（kk%8==0）/ 64 B（kk%8!=0）**两个**输出基址对齐 逐条对应。
        //   ★ `o1 = out + m*k`（int64 元素）⇒ `m*k % 8 != 0` 时 `o1` 天然不满足 64 B ⇒ k%8!=0 的
        //     形状会整体 fail-closed（这是 v1990 就有的既有闸，不是本包新加）。
        const int64_t off0 = (a.q0 * k) * 8;
        const int64_t off1 = ((m * k) + a.q0 * k) * 8;
        const bool alignOK = (kk8 == k) ? (((off0 | off1) & 31) == 0) : (((off0 | off1) & 63) == 0);
        const bool expect = gate && hasQ && alignOK;
        if (expect) { ++expCores; }

        bool done = false;
        const bool trySegRot = gate || (seg && (d == 2) && (!fp16) && bx > 1 && rr > 0.0f);
        if (trySegRot) {
            // 生产入口对 multiB 支传的是 `0, ze, 0, ze`（`ze = m*k`）⇒ 这里逐字照抄
            done = RadiusSmallDirect<2, false>(a, a.q0, a.q1, 0, e, 0, e, true, true);
            if (done) { ++segRotDone; }
        } else if (!seg) {
            if (d == 2) {
                done = fp16 ? RadiusSmallDirect<2, true>(a, a.q0, a.q1, 0, n, 0, n, true)
                            : RadiusSmallDirect<2, false>(a, a.q0, a.q1, 0, n, 0, n, true);
            } else {
                done = fp16 ? RadiusSmallDirect<3, true>(a, a.q0, a.q1, 0, n, 0, n, true)
                            : RadiusSmallDirect<3, false>(a, a.q0, a.q1, 0, n, 0, n, true);
            }
        }
        if (!done && hasQ) {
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
    const long long dE = g_v2111_mb_enter - e0, dS = g_v2111_mb_seg - s0;
    const long long dT = g_v2111_mb_rot - t0, dQ = g_v2111_mb_q - q0;
    bool ok = (diff == 0);
    if (segRotDone != expCores) { ok = false; }                // 该进的必须进、不该进的必须回退
    if (expCores > 0) {
        if (!(dE > 0)) { ok = false; }                         // 插桩证明真的执行过
        if (expCores == coreWithQ && dQ != m) { ok = false; }  // 全覆盖时查询总数必须 == m
    }
    std::printf("US4 %-15s n=%-4lld m=%-3lld d=%d k=%-2lld f16=%d ign=%d seg=%d(%d/%d) pm=%d bn=%-2d "
                "segrot=%d/%d(q=%d) diff=%lld | mb +%lld/+%lld/+%lld/+%lld %s\n",
                name, (long long)n, (long long)m, d, (long long)k, (int)fp16, (int)ign, (int)seg,
                bx, by, pmode, bn, segRotDone, expCores, coreWithQ, (long long)diff,
                dE, dS, dT, dQ, ok ? "PASS" : "FAIL");
    if (!ok) {
        std::printf("     px[0..%d]=", bx);
        for (int i = 0; i <= bx; ++i) { std::printf("%lld,", (long long)px[(size_t)i]); }
        std::printf(" py[0..%d]=", by);
        for (int i = 0; i <= by; ++i) { std::printf("%lld,", (long long)py[(size_t)i]); }
        std::printf("\n");
    }
    return ok;
}

int main() {
    bool ok = true;
    // ---- 父包已验的四格形状（回归：c1/c7 单批 + c8 多批 fp16）----
    ok &= run_us4_case("c1-f32-n256",    256, 75, 3, 32, 0.35f, false, false, 1, 1, 15, 0);
    ok &= run_us4_case("c1-f32-n300",    300, 75, 3, 32, 0.35f, false, true,  1, 1, 15, 0);
    ok &= run_us4_case("c7-f16-n256",    256, 75, 3, 32, 0.35f, true,  false, 1, 1, 15, 0);
    ok &= run_us4_case("c7-f16-n300",    300, 75, 3, 32, 0.35f, true,  true,  1, 1, 15, 0);
    ok &= run_us4_case("c8-seg-f16",     512, 48, 2, 16, 0.25f, true,  false, 1, 4, 16, 0);
    ok &= run_us4_case("c8-seg-f16-ign", 512, 48, 2, 16, 0.25f, true,  true,  1, 4, 16, 0);
    ok &= run_us4_case("c8-f16-bx4",     512, 48, 2, 16, 0.25f, true,  false, 4, 4, 16, 0);
    // ---- c2：v2123 的唯一变量（bx>1 ∧ fp32 ∧ D=2 进薄路径）----
    ok &= run_us4_case("c2-base",        512, 48, 2, 16, 0.25f, false, false, 4, 4, 16, 0);
    ok &= run_us4_case("c2-ign",         512, 48, 2, 16, 0.25f, false, true,  4, 4, 16, 0);
    ok &= run_us4_case("c2-bx2",         512, 48, 2, 16, 0.25f, false, false, 2, 2, 16, 0);
    ok &= run_us4_case("c2-bxltby",      512, 48, 2, 16, 0.25f, false, false, 3, 6, 16, 0);
    ok &= run_us4_case("c2-bxgtby",      512, 48, 2, 16, 0.25f, false, false, 6, 3, 16, 0);
    ok &= run_us4_case("c2-lastxempty",  512, 48, 2, 16, 0.25f, false, false, 4, 4, 16, 4);
    ok &= run_us4_case("c2-by1-rb0",     512, 40, 2, 12, 0.25f, false, false, 5, 1, 20, 0);
    ok &= run_us4_case("c2-k12-ok",      300, 32, 2, 12, 0.35f, false, false, 3, 3,  2, 0);
    ok &= run_us4_case("c2-k12-misalign",300, 33, 2, 12, 0.35f, false, false, 3, 3,  3, 0);
    ok &= run_us4_case("c2-uneven",      600, 36, 2, 24, 0.30f, false, false, 3, 3, 12, 1);
    ok &= run_us4_case("c2-empty-b0",    512, 40, 2, 16, 0.25f, false, false, 4, 4, 20, 2);
    ok &= run_us4_case("c2-only-last",   512, 40, 2, 16, 0.25f, false, false, 4, 4, 20, 3);
    ok &= run_us4_case("c2-n64",          64, 16, 2,  8, 0.50f, false, false, 2, 2,  8, 0);
    ok &= run_us4_case("c2-n2048",      2048, 40, 2, 64, 0.35f, false, false, 8, 5, 20, 0);
    ok &= run_us4_case("c2-bx64",       1024,  8, 2,  8, 0.90f, false, false,64, 2,  8, 0);
    ok &= run_us4_case("c2-k64",         512, 32, 2, 64, 0.60f, false, false, 4, 4, 16, 0);
    ok &= run_us4_case("c2-dense",       512, 64, 2, 16, 2.00f, false, false, 4, 4, 16, 0);
    ok &= run_us4_case("c2-r0",          512, 32, 2, 16, 0.00f, false, false, 4, 4, 16, 0);
    // ---- 薄路径 fail-closed 的**边界对**：每核 16 条查询 ⇒ 放行；17 条 ⇒ 必须整体回退（且仍逐字节对）----
    ok &= run_us4_case("c2-nq16-ok",     512, 32, 2, 16, 0.25f, false, false, 4, 4,  2, 0);
    ok &= run_us4_case("c2-nq17-reject", 512, 34, 2, 16, 0.25f, false, false, 4, 4,  2, 0);
    ok &= run_us4_case("c2-bn1-reject",  512, 32, 2, 16, 0.25f, false, false, 4, 4,  1, 0);
    ok &= run_us4_case("c2-bn7",         512, 40, 2, 16, 0.25f, false, false, 4, 4,  7, 0);
    std::printf("PROBE tot enter=%lld seg=%lld rot=%lld q=%lld\n",
                g_v2111_mb_enter, g_v2111_mb_seg, g_v2111_mb_rot, g_v2111_mb_q);
    return ok ? 0 : 1;
}
'''


def compile_tu(tag, vec, drv, kern, outd):
    with io.open(os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h'), encoding='utf-8') as f:
        shim = f.read()
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
        shim += ch.SORT_STUB
    core = ab.SIM.extract_core(kern)
    parts = [
        '// auto-gen v2123_v2124_verify %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// scalar ref',
        '#define RADIUS_PROBE 1' if vec else '',
        '#define V2111_PROBE 1' if vec else '',
        core, drv,
    ]
    tu = os.path.join(outd, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(outd, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('Compile failed: %s' % tag)
    print('  Compile OK: %s' % os.path.basename(exe))
    return exe


# ============================================================ 0) 静态门控
def part0(pkg, kern, host):
    print('\n=== 0) 静态门控（%s）===' % pkg)
    # 0a/0b：父包 v2122 的 T32 止损必须原样保留（CSR 门控 vs v2102 逐字 + kAny == false）
    v22.KERNEL, v22.HOST, v22.OUTD = kern, host, os.path.join(os.path.dirname(kern), 'x')
    v22.part0_gates()

    kt = read_txt(kern)
    kc = strip_comments(kt)
    ht = read_txt(host)
    hc = strip_comments(ht)

    # 0c：v2123 的唯一变量 —— segB 的落点与形状
    segb = 'const bool segB = (tvBx > 1u) && (tvD == 2u) && (tvFp16 == 0u) && (tvBy >= 1u);'
    if norm(segb) not in norm(kc):
        fail('0c kernel 里找不到 `segB` 的定义（或形状被改动）：%s' % segb)
    else:
        print('  0c `segB` 定义 = bx>1 ∧ D==2 ∧ !fp16 ∧ by>=1（与 v2111 同形）')
    if norm('((tvBx == 1u) || segB) &&') not in norm(kc):
        fail('0c `fastOK` 首项不是 `((tvBx == 1u) || segB)`（入口没放行 c2）')
    else:
        print('  0c `fastOK` 首项 = `((tvBx == 1u) || segB)`（c2 放行、c8 仍走 bx==1）')

    # 0d：multiB 的 fail-closed 闸 + 环序机制
    for nm, txt in [
        ('multiB 定义', 'const bool multiB = segRot && (DD == 2) && (!FP16);'),
        ('入口闸放宽', 'if (!((!a.seg) || (a.bx == 1) || multiB)'),
        ('批数/查询数闸', 'if (multiB && (a.bx < 2 || a.bx > 64 || a.by < 1 ||'),
        ('每核查询数闸', 'if (nq > 16) { return false; }'),
        ('ixT 32 B 对齐', 'static_assert((oIXT & 31u) == 0u'),
        ('ptr 单调 hardened', 'if (qseg <= qcur) { return false; }'),
        ('环序 Gather', 'Gather(c0, raw, ixT.template ReinterpretCast<uint32_t>(), 0u, nvu);'),
    ]:
        if norm(txt) not in norm(kc):
            fail('0d 缺 %s：%s' % (nm, txt[:70]))
        else:
            print('  0d %s 就位' % nm)
    if 'if (qseg <= qcur) { qseg = nq; }' in kc:
        fail('0d 旧的非硬化防呆还在（`qseg = nq` 会带 rbCur!=0 写错序）')

    # 0e：入口未初始化读清理（v2123 的附赠清理，两包都必须零残留）
    for nm, txt in [('kernel tvSpin 声明', 'uint32_t tvSpin;'),
                    ('kernel tvSpin 读', 'tvSpin = tilUb.GetValue(10u);'),
                    ('kernel td_.spin 读者', 'if (td_.spin != 0u)')]:
        if txt in norm(kt):
            fail('0e %s 仍在（未初始化读没清干净）：%s' % (nm, txt))
    if norm('tiling->spin = spin;') not in norm(hc):
        fail('0e host 没有写 `tiling->spin`（字段仍未完整初始化）')
    else:
        print('  0e `tvSpin`/`td_.spin` 零残留；host 已写 `tiling->spin`')

    # 0f：v2124 的 64 B ABI
    tz = read_txt(os.path.join(os.path.dirname(kern), 'radius_tiling.h'))
    if pkg.startswith('v2124'):
        for nm, txt in [
            ('sizeof 断言 64', 'static_assert(sizeof(RadiusTilingData) == 64u'),
            ('入口 64 B DataCopy', 'DataCopy(tilUb, tilGm, 16u);'),
            ('4 个保留槽', 'uint32_t rsv3;'),
            ('host 写零', 'tiling->rsv3 = 0u;'),
        ]:
            if norm(txt) not in norm(kc) and norm(txt) not in norm(hc) and norm(txt) not in norm(tz):
                fail('0f 缺 %s：%s' % (nm, txt))
        if 'DataCopyPad(tilUb' in kc:
            fail('0f 旧的 `DataCopyPad(tilUb, ...)` 还在')
        if norm('DataCopyExtParams cpTil;') in norm(kc):
            fail('0f `DataCopyExtParams cpTil` 没删掉')
        if norm('static_assert(sizeof(RadiusTilingData) == 64u') not in norm(tz):
            fail('0f tiling 头里没有 64 B 断言（ABI 无保护）')
        for fld, off in [('n', 0), ('m', 4), ('d', 8), ('k', 12), ('bx', 16), ('by', 20),
                         ('isFp16', 24), ('ignoreSame', 28), ('r2', 32), ('r', 36),
                         ('spin', 40), ('qblk', 44)]:
            if norm('__builtin_offsetof(RadiusTilingData, %s) == %du' % (fld, off)) not in norm(kc):
                fail('0f 偏移断言漂移：%s @%d' % (fld, off))
        print('  0f 64 B ABI：sizeof 断言 + 12 条偏移不变 + 普通 `DataCopy(...,16u)`')
    else:
        if norm('static_assert(sizeof(RadiusTilingData) == 48u') not in norm(kc):
            fail('0f v2123 的 48 B 断言不见了')
        elif norm('DataCopyPad(tilUb, tilGm, cpTil, padTil);') not in norm(kc):
            fail('0f v2123 应保留 48 B `DataCopyPad`（唯一变量是别的）')
        else:
            print('  0f 48 B `DataCopyPad` 形态保留（v2124 才换）')


# ============================================================ 1) us4
def part1(exe):
    print('\n=== 1) us4 多批矩阵（含插桩执行计数）===')
    p = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = p.stdout or ''
    print(out.rstrip())
    ncase = npass = 0
    for ln in out.splitlines():
        if ln.startswith('US4 '):
            ncase += 1
            if ln.endswith(' PASS'):
                npass += 1
        elif ln.startswith('PROBE'):
            toks = dict(t.split('=') for t in ln.split() if '=' in t)
            e, s, t, q = (int(toks['enter']), int(toks['seg']), int(toks['rot']), int(toks['q']))
            if not (e > 0 and s > 0 and t > 0 and q > 0):
                fail('1 插桩计数为 0（薄路径根本没跑）：enter=%d seg=%d rot=%d q=%d' % (e, s, t, q))
            else:
                print('  PROBE 合计 enter=%d seg=%d rot=%d q=%d（均 > 0 ⇒ 新支真执行、旋转真发生）'
                      % (e, s, t, q))
    if npass != ncase or ncase == 0:
        fail('1 us4 %d/%d PASS（rc=%d）' % (npass, ncase, p.returncode))
    else:
        print('  us4 %d/%d PASS' % (npass, ncase))


# ============================================================ main
def run_pkg(pkg, skip3):
    kern, host, tl, outd = paths(pkg)
    if not os.path.isdir(outd):
        os.makedirs(outd)
    part0(pkg, kern, host)
    print('\n=== 编译（us4 / CSR A / CSR B）===')
    exeU = compile_tu('us4', True, DRV_US4, kern, outd)
    part1(exeU)

    v22.KERNEL, v22.HOST, v22.OUTD = kern, host, outd
    exeA = compile_tu('csr_A', False, v22.DRV_CSR, kern, outd)
    exeB = compile_tu('csr_B', True, v22.DRV_CSR, kern, outd)
    v22.part2_csr(exeA, exeB)

    if not skip3:
        v22.KERNEL, v22.HOST, v22.OUTD = kern, host, outd
        v22.part3_matrix()


def main():
    argv = [a for a in sys.argv[1:] if not a.startswith('--')]
    skip3 = '--skip3' in sys.argv
    pkgs = [p for p in PKGS if (not argv) or any(a in p for a in argv)]
    for pkg in pkgs:
        print('\n' + '=' * 78)
        print('### %s' % pkg)
        print('=' * 78)
        run_pkg(pkg, skip3)
    print('\n=== SUMMARY ===')
    if FAILS:
        print('RESULT: FAIL (%d)' % len(FAILS))
        for f in FAILS[:25]:
            print('   - ' + f)
        sys.exit(1)
    print('RESULT: PASS（静态门控 / us4 多批+插桩 / 40 线程 CSR / 29 用例 × bn=1,40）')


if __name__ == '__main__':
    main()
