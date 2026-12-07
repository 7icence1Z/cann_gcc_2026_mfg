# -*- coding: utf-8 -*-
"""[v2037] c3 鐪熷疄鎵ц璺緞瀹氫綅锛?0 绾跨▼鐪熷悓姝ワ紝**涓嶆槸**甯歌闂ㄧ锛夈€?
鐩殑锛氬湪 v2032b-csr-sortpool-fix 涓婃妸 c3 鐨勫垽棰樼敾鍍?      锛坣=16384 / m=1500 / D=2 / k=64 / fp16 / !seg / bn=40锛宧鈮?7锛?閫愯噦鎵撲竴閬嶏紝鍥炵瓟涓変欢浜嬶細
  鈶?`RadiusGlobalCSR` 鐨?*杩愯鏃?*闂ㄥ埌搴曟敹涓嶆敹 c3锛?0/40 ok锛燂級锛?  鈶?`RadiusTile4Scan` 浼氫笉浼氭敹锛堣繖鐩存帴缁欏嚭 c3 鐨?`k % 8 == 0` 涓庡惁锛夛紱
  鈶?`RadiusGridScan` 鏀朵笉鏀躲€?鍙﹀鎵撳嵃姣忚噦鐨?`g_n_*` 璁℃暟鍣紙鍚戦噺鎸囦护鏁?/ GatherMask 鏁?/ 鏍囬噺 UB 璇?/ 鍐?/ 灞忛殰鏁帮級锛?鐢ㄦ潵缁欎笅涓€姝ョ殑鏀剁泭璐﹀畾浠枫€?
鐢ㄦ硶锛?python -B build/v2037_c3/probe_c3.py
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v2032b-csr-sortpool-fix'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_probe')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

DRV = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <atomic>
#include <vector>

struct HostBar {
    std::mutex mu; std::condition_variable cv; int n; int cnt; int gen;
    explicit HostBar(int nn) : n(nn), cnt(0), gen(0) {}
    void wait() {
        std::unique_lock<std::mutex> lk(mu);
        const int g = gen; ++cnt;
        if (cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        if (!cv.wait_for(lk, std::chrono::seconds(20), [&] { return g != gen; })) {
            std::fprintf(stderr, "DEADLOCK@barrier gen=%d cnt=%d/%d\n", g, cnt, n);
            std::fflush(stderr); std::_Exit(8);
        }
    }
};
static HostBar g_bar(40);
struct HostSync40 { void operator()() const { g_bar.wait(); } };

static uint64_t g_seed = 1;
static inline uint32_t NextU() {
    g_seed = g_seed * 6364136223846793005ULL + 1442695040888963407ULL;
    return (uint32_t)(g_seed >> 33);
}
static inline float NextF(float lo, float hi) {
    const float u = (float)(int32_t)(NextU() & 16777215u) / 16777216.0f;
    return lo + (hi - lo) * u;
}
static uint16_t F2H(float f) {
    uint32_t u; std::memcpy(&u, &f, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    const int32_t e = (int32_t)((u >> 23) & 255u) - 127 + 15;
    const uint32_t mn = u & 0x7FFFFFu;
    if (e <= 0) { return (uint16_t)s; }
    if (e >= 31) { return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | (mn >> 13));
}

struct Cnt { long long vec, gath, get, set, bar, dc, getgm, sf, wait, put; };
static Cnt g_cnt[40];
static void snapc(int t) {
    g_cnt[t].vec = g_n_vec; g_cnt[t].gath = g_n_gath; g_cnt[t].get = g_n_get;
    g_cnt[t].set = g_n_set; g_cnt[t].bar = g_n_bar; g_cnt[t].dc = g_n_dc;
    g_cnt[t].getgm = g_n_get_gm; g_cnt[t].sf = g_n_sf; g_cnt[t].wait = g_n_wait;
    g_cnt[t].put = g_n_put;
}

int main(int argc, char **argv) {
    if (argc < 10) { std::fprintf(stderr, "usage: exe out.bin n m d k r fp16 ign same\n"); return 2; }
    const char *outp = argv[1];
    const int64_t n = std::atoll(argv[2]);
    const int64_t m = std::atoll(argv[3]);
    const int dd = std::atoi(argv[4]);
    const int64_t k = std::atoll(argv[5]);
    const float rr = (float)std::atof(argv[6]);
    const int fp16 = std::atoi(argv[7]);
    const int ign = std::atoi(argv[8]);
    const int same = std::atoi(argv[9]);
    (void)dd;
    g_seed = 20261113ULL + (uint64_t)(n * 131 + m * 7 + k * 3 + dd * 11 + fp16 * 5 + ign * 2 + same);

    std::vector<float> fx((size_t)(n * dd));
    for (size_t t = 0; t < fx.size(); ++t) { fx[t] = NextF(-1.0f, 1.0f); }
    std::vector<float> fy((size_t)(m * dd));
    for (size_t t = 0; t < fy.size(); ++t) {
        fy[t] = same ? fx[(t / (size_t)dd) % (size_t)n * (size_t)dd + (t % (size_t)dd)] : NextF(-1.0f, 1.0f);
    }
    std::vector<unsigned char> xb((size_t)(n * dd * (fp16 ? 2 : 4)));
    std::vector<unsigned char> yb((size_t)(m * dd * (fp16 ? 2 : 4)));
    for (size_t t = 0; t < (size_t)(n * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fx[t]); std::memcpy(&xb[t * 2], &h, 2); }
        else { std::memcpy(&xb[t * 4], &fx[t], 4); }
    }
    for (size_t t = 0; t < (size_t)(m * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fy[t]); std::memcpy(&yb[t * 2], &h, 2); }
        else { std::memcpy(&yb[t * 4], &fy[t], 4); }
    }
    std::vector<int64_t> segbuf(4, 0);

    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = 1; a.bx = 1; a.n = n; a.q0 = 0; a.q1 = m;
    a.r2 = rr * rr; a.r = rr; a.ignSame = (ign != 0);
    a.x = xb.data(); a.y = yb.data(); a.px = segbuf.data(); a.py = segbuf.data();
    a.seg = false; a.probe = false; a.bhead = false;
    a.o0 = NULL; a.o1 = NULL; a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = 1; a.bid = 0;
    const int64_t e = m * k;
    std::vector<int64_t> out((size_t)(2 * e), (int64_t)-999);
    a.o0 = out.data();
    a.o1 = out.data() + (size_t)e;

#ifdef RADIUS_HAVE_VEC
    const int ARM = (argc > 10) ? std::atoi(argv[10]) : 0;   // 0=CSR 1=Tile4 2=GridScan
    std::vector<int> okv(40, 0);
    std::vector<int64_t> nqv(40, 0);
    {
        std::vector<std::thread> th; th.reserve(40);
        for (int t = 0; t < 40; ++t) {
            th.emplace_back([&, t] {
                RadiusCoreArgs a2 = a;
                a2.bn = 40; a2.bid = (int64_t)t;
                a2.q0 = m * t / 40; a2.q1 = m * (t + 1) / 40;
                nqv[t] = a2.q1 - a2.q0;
                bool ok = false;
                if (ARM == 0) {
                    if (dd == 2) {
                        if (fp16) { ok = RadiusGlobalCSR<2, true>(a2, HostSync40{}); }
                        else { ok = RadiusGlobalCSR<2, false>(a2, HostSync40{}); }
                    } else {
                        if (fp16) { ok = RadiusGlobalCSR<3, true>(a2, HostSync40{}); }
                        else { ok = RadiusGlobalCSR<3, false>(a2, HostSync40{}); }
                    }
                } else if (ARM == 1) {
                    if (dd == 2) {
                        if (fp16) { ok = RadiusTile4Scan<2, true>(a2, a2.q0, a2.q1, 0, e, 0, e); }
                        else { ok = RadiusTile4Scan<2, false>(a2, a2.q0, a2.q1, 0, e, 0, e); }
                    }
                } else {
                    if (dd == 2) {
                        if (fp16) { ok = RadiusGridScan<2, true>(a2, a2.q0, a2.q1, 0, e, 0, e); }
                        else { ok = RadiusGridScan<2, false>(a2, a2.q0, a2.q1, 0, e, 0, e); }
                    } else {
                        if (fp16) { ok = RadiusGridScan<3, true>(a2, a2.q0, a2.q1, 0, e, 0, e); }
                        else { ok = RadiusGridScan<3, false>(a2, a2.q0, a2.q1, 0, e, 0, e); }
                    }
                }
                okv[t] = ok ? 1 : 0;
                snapc(t);
            });
        }
        for (size_t t = 0; t < th.size(); ++t) { th[t].join(); }
    }
    int nok = 0; int64_t nqsum = 0;
    Cnt s; std::memset(&s, 0, sizeof(s));
    int nonEmpty = 0;
    for (int t = 0; t < 40; ++t) {
        nok += okv[t]; nqsum += nqv[t];
        s.vec += g_cnt[t].vec; s.gath += g_cnt[t].gath; s.get += g_cnt[t].get;
        s.set += g_cnt[t].set; s.bar += g_cnt[t].bar; s.dc += g_cnt[t].dc;
        s.getgm += g_cnt[t].getgm; s.sf += g_cnt[t].sf; s.wait += g_cnt[t].wait;
        if (okv[t]) { ++nonEmpty; }
    }
    int64_t unw0 = 0, unw1 = 0;
    for (int64_t t = 0; t < e; ++t) {
        if (out[(size_t)t] == -999) { ++unw0; }
        if (out[(size_t)(e + t)] == -999) { ++unw1; }
    }
    std::printf("ok=%d/40 nqsum=%lld unwritten0=%lld unwritten1=%lld"
                " | vec=%lld gath=%lld get=%lld set=%lld bar=%lld dc=%lld getgm=%lld sf=%lld wait=%lld"
                " sort32=%lld mrgsort=%lld viol=%lld\n",
                nok, (long long)nqsum, (long long)unw0, (long long)unw1,
                s.vec, s.gath, s.get, s.set, s.bar, s.dc, s.getgm, s.sf, s.wait,
                (long long)g_n_sort32, (long long)g_n_mrgsort, (long long)g_viol);
#else
    {
        RadiusCoreArgs a2 = a;
        a2.bn = 1; a2.bid = 0; a2.q0 = 0; a2.q1 = m;
        if (dd == 2) {
            if (fp16) { RadiusRunRange<2, true>(a2); } else { RadiusRunRange<2, false>(a2); }
        } else {
            if (fp16) { RadiusRunRange<3, true>(a2); } else { RadiusRunRange<3, false>(a2); }
        }
    }
    std::printf("SCALAR ok=0 nqsum=%lld\n", (long long)m);
#endif
    FILE *fp = std::fopen(outp, "wb");
    if (fp == NULL) { std::fprintf(stderr, "open fail\n"); return 3; }
    std::fwrite(out.data(), sizeof(int64_t), out.size(), fp);
    std::fclose(fp);
    return 0;
}
'''


_S32 = os.path.join(ROOT, 'build', 'v1932_sort32', 'shim_sort32.h')
with io.open(_S32, encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 鎺掑簭鏃忔々')
_j = _s32.index('Cast 涓夋棌琛ュ厖')
_CAST2 = '\n'.join([
    '// [v2037] 琛ヤ竴鏉?Cast(float<-int32)锛坰him2dt 鍙湁 half<->float锛涢€愬瓧鎶?v1932 灏炬锛?,
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {',
    '    ++g_n_vec; (void)rm;',
    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
    '}',
]) + '\n'
_sb = _CAST2 + _s32[_i:_j]
# [v2037] v2032b 鎶?MrgSort 鎹㈡垚浜嗙湡鏈洪偅鐗?6 鍙傚舰鎬侊紙`elementLengths` + `sortedNum`锛夛紝
#   v1932 鐨勬々鏄?3 鍙傚舰鎬?鈬?杩欓噷鎶婃々鍗囩骇鍒?6 鍙?+ 4 鍙?ctor锛堣涔夋寜瀹樻柟 MrgSort4锛氶檷搴忋€佸悓鍒嗕繚搴忥級銆?_OLD_STRUCT = '''template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> src0;
    LocalTensor<T> src1;
    LocalTensor<T> src2;
    LocalTensor<T> src3;
};'''
_NEW_STRUCT = '''template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> src0;
    LocalTensor<T> src1;
    LocalTensor<T> src2;
    LocalTensor<T> src3;
    MrgSortSrcList() {}
    MrgSortSrcList(const LocalTensor<T> &a, const LocalTensor<T> &b,
                   const LocalTensor<T> &c, const LocalTensor<T> &d)
        : src0(a), src1(b), src2(c), src3(d) {}
};

template <typename T, bool stable = true>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementLengths[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint16_t repeatTimes) {
    ++g_n_vec; ++g_n_mrgsort;
    (void)stable;
    const LocalTensor<T> *sl[4] = {&srcList.src0, &srcList.src1, &srcList.src2, &srcList.src3};
    if ((ShimUbOff(dst) % 32) != 0) { ShimViol("MrgSort.dstAlign32", ShimUbOff(dst), 32); return; }
    if (validBit != 3 && validBit != 7 && validBit != 15) {
        ShimViol("MrgSort.validBit", validBit, 15); return;
    }
    if (repeatTimes != 1) { ShimViol("MrgSort.repeatTimes!=1", repeatTimes, 1); return; }
    const long long a0 = ShimUbOff(dst);
    long long tot = 0;
    int32_t cur[4] = {0, 0, 0, 0};
    for (int32_t k = 0; k < 4; ++k) {
        sortedNum[k] = elementLengths[k];
        if (!((validBit >> k) & 1)) { continue; }
        if (elementLengths[k] > 4095) { ShimViol("MrgSort.len4095", elementLengths[k], 4095); return; }
        const long long b0 = ShimUbOff(*sl[k]);
        if ((b0 % 8) != 0) { ShimViol("MrgSort.srcAlign8", b0, 8); return; }
        const long long b1 = b0 + 8 * (long long)elementLengths[k];
        const long long a1 = a0 + 8 * (long long)(tot + elementLengths[k]);
        if (!(a1 <= b0 || b1 <= a0)) { ShimViol("MrgSort.overlap", a0, b0); return; }
        tot += elementLengths[k];
    }
    for (long long s = 0; s < tot; ++s) {
        int32_t bk = -1;
        for (int32_t k = 0; k < 4; ++k) {
            if (!((validBit >> k) & 1)) { continue; }
            if (cur[k] >= (int32_t)elementLengths[k]) { continue; }
            if (bk < 0) { bk = k; continue; }
            const float a = sl[k]->p[2 * cur[k]];
            const float b = sl[bk]->p[2 * cur[bk]];
            if (a > b) { bk = k; }
        }
        if (bk < 0) { break; }
        const int32_t e = cur[bk]++;
        dst.p[2 * s]     = sl[bk]->p[2 * e];
        std::memcpy(&dst.p[2 * s + 1], &sl[bk]->p[2 * e + 1], 4u);
    }
}'''
if _OLD_STRUCT not in _sb:
    raise SystemExit('鎺掑簭鏃忔々鐨?MrgSortSrcList 褰㈡€佸彉浜嗭紝probe 闇€瑕佹洿鏂?)
_sb = _sb.replace(_OLD_STRUCT, _NEW_STRUCT)
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;',
             'static long long g_n_vec = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
SORT_STUB = (
    '\n// ---- [v2037] 鎺掑簭鏃忔々锛堥€愬瓧鎽樿嚜 build/v1932_sort32/shim_sort32.h锛?
    ' + 瀹冧緷璧栫殑 UB 鍋忕Щ helper ----\n'
    'namespace AscendC {\n'
    'template <typename T>\n'
    'inline long long ShimUbOff(const LocalTensor<T> &t) {\n'
    '    return (long long)(reinterpret_cast<const char *>(t.p)'
    ' - reinterpret_cast<const char *>(g_vec_ub));\n'
    '}\n' + _sb + '\n}\n')


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
        shim += SORT_STUB
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 鑷姩鐢熸垚锛屽嬁鎵嬫敼锛坆uild/v2037_c3/probe_c3.py锛? %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 鍒楋細涓嶅湪 RADIUS_HAVE_VEC 涓?鈬?鍑哄巶鏍囬噺閾?,
        core, DRV,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('缂栬瘧澶辫触: %s' % tag)
    return exe


# c3 鍒ら鐢诲儚锛歯=16384/m=1500/D=2/k=64/f16/!seg锛宧鈮?7 鈬?r=sqrt(4h/(pi*n)) 鈮?0.0539
CASES = [
    ('c3-judge-n16384', 16384, 1500, 2, 64, 0.0539, 1, 0, 0),
    ('c3-n24576',       24576, 1500, 2, 64, 0.0440, 1, 0, 0),
    ('c3-n20000-m512',  20000,  512, 2, 64, 0.0488, 1, 0, 0),
]
ARMS = [('CSR', 0), ('TILE4', 1), ('GRID', 2)]


def sweep():
    """鎴愭湰褰掑洜锛歝3 鐢诲儚锛坣=16384/m=1500/D=2/k=64/f16/!seg锛変笅鎵懡涓暟 h锛屽彧鐪?CSR 鑷傜殑鏍囬噺璁℃暟銆?       鑻?get/set 闅?h 绾挎€ф定 鈬?閫愬懡涓爣閲忔彃鍏ユ帓搴忔槸涓婚」锛堣鍐?64 妲斤級锛涜嫢鍩烘湰涓嶅姩 鈬?鏄瘡鏌ヨ鍥哄畾寮€閿€銆?""
    import math
    exeB = compose(True, 'B')
    n, m, d, k, f16 = 16384, 1500, 2, 64, 1
    print('h 鎵弿锛圕SR 鑷傦紝40 鏍哥湡鍚屾锛夛細n=%d m=%d k=%d' % (n, m, k))
    for h in (1, 8, 20, 37, 64, 96, 148):
        r = math.sqrt(float(h) / (math.pi * n))
        fb = os.path.join(OUTD, '_sweep_h%d.bin' % h)
        args = [exeB, fb, '%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '0', '0', '0']
        p = subprocess.run(args, capture_output=True, text=True, encoding='utf-8')
        print('  h~%-3d r=%.5f  %s' % (h, r, (p.stdout or p.stderr).strip()))


def main():
    if 'sweep' in sys.argv:
        sweep()
        return
    exeA = compose(False, 'A')
    exeB = compose(True, 'B')
    print('A = 鏍囬噺閾撅紙golden锛夛紝B = 鍚戦噺 + 40 绾跨▼鐪熷悓姝n')
    bad = 0
    for (name, n, m, d, k, r, f16, ign, same) in CASES:
        base = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r, '%d' % f16, '%d' % ign, '%d' % same]
        fa = os.path.join(OUTD, '_%s_A.bin' % name)
        pa = subprocess.run([exeA, fa] + base, capture_output=True, text=True, encoding='utf-8')
        print('%s  n=%d m=%d k=%d  [A] %s' % (name, n, m, k, pa.stdout.strip()))
        if pa.returncode != 0:
            print('   A 鍒楀け璐?rc=%d %s' % (pa.returncode, pa.stderr))
            bad += 1
            continue
        for (arm, code) in ARMS:
            fb = os.path.join(OUTD, '_%s_%s.bin' % (name, arm))
            pb = subprocess.run([exeB, fb] + base + ['%d' % code], capture_output=True, text=True,
                                encoding='utf-8')
            if pb.returncode != 0:
                print('   [%s] rc=%d %s' % (arm, pb.returncode, (pb.stderr or '')[:300]))
                bad += 1
                continue
            ab_same = ''
            if os.path.exists(fa) and os.path.exists(fb):
                with open(fa, 'rb') as f1, open(fb, 'rb') as f2:
                    ab_same = 'A/B 閫愬瓧鑺傜浉鍚? if f1.read() == f2.read() else 'A/B **涓嶅悓**'
            print('   [%s] %s  <%s>' % (arm, pb.stdout.strip(), ab_same))
        print()
    print('RESULT: %s' % ('OK' if bad == 0 else 'FAIL(%d)' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
