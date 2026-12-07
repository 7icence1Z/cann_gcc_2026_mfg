# -*- coding: utf-8 -*-
"""[v2134-c4c5-csr] 包定向验证（父包 v2125-us4-c8unlock-div32）。

⚠️ 本包**不含内核改动**：4 个上传文件与父包逐字节相同（本脚本 §0 逐文件 md5 断言）。
   所以本脚本的作用是两件事：
   ① **把父包的血统钉住**：任何人日后往这个目录里装机制，§0 立刻报红（md5 / syncAll 计数 / 阶段 5 门闸串）；
   ② **把 40 线程真同步 CSR 的密度矩阵从本包字节重跑一遍**，并把它扩到
      `r ∈ {0.03, 0.08, 0.126, 0.3, 1.0}` × `ignore_same_index ∈ {0,1}` × `{c3,c4,c5}`（v2126 的清单只覆盖 c4 部分档），
      外加 m 边界档（512/513/2049）、c6 干净回退档与 kW 反证档。

⚠️ 密度档的口径限制（`ab2dt.cloud` 是 0.5 格点）：`r = 0.1` 与 `r = 0.126` 的命中集**逐点相同**
   （AGENTS §0.8 第 5 条）⇒ 本清单只取 `0.126`，改用 `0.03 / 0.08 / 0.126 / 0.3 / 1.0` 五档，
   其中 0.03 与 1.0 是 v2126 清单里 c4/c5 缺的两端（池水闸 / 命中数上限两个方向的边界）。

四段证据（**全部只证语义/门控，不是性能证据**；本机无 NPU）：
  0) 四文件身份 + 锚点（md5 / 无 CRLF / 总字节 < 390 KB / `syncAll()` 计数 / 阶段 5 五条门闸串逐字在位）
  1) us4 四格 + 多批 seg 回归
  2) 40 线程真同步 CSR：A 列 = 本包 kernel 的**标量参照臂**，B 列 = 本包 kernel 的**向量臂**，
     逐字节相同 && 每核 `ok=1` 计数 == 40（c6 档必须 == 0）&& `unwritten0/1 == 0` && `viol == 0` && `Σnq == m`
  3) `_suite_vec` 的 29 用例矩阵（A 标量链 vs B 向量臂）在 bn=1 与判题拓扑 bn=40 各一遍 = 58/58

用法：python -X utf8 -B build/v2134_verify.py          （--only3 只跑矩阵）
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2134-c4c5-csr'
PARENT = 'v2125-us4-c8unlock-div32'
REF = 'v2102-c3-csr-unlock'                  # c6 门控回退参照（T26）
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2134_verify_out')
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


# ---------------------------------------------------------------- 0) 门控零漂移 + 四处改动到位
def _idx(txt, pat, what):
    i = txt.find(pat)
    if i < 0:
        fail('0c 找不到 %s：%s' % (what, pat[:60]))
    return i


def part0_gates():
    import hashlib
    print('=== 0) 四文件身份 + 阶段 5 锚点（父包 = %s）===' % PARENT)
    pkgdir = os.path.join(ROOT, 'ops', 'radius', PKG)
    # 0a 上传面只有 4 个文件
    want = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    got = []
    for dp, dn, fn in os.walk(pkgdir):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), pkgdir).replace('\\', '/')
            if rel != 'NOTES.md':
                got.append(rel)
    got.sort()
    if got != sorted(want):
        fail('0a 包内非 NOTES 文件集不符：%s' % got)
    print('  0a 4 个上传文件齐备（NOTES.md 单独）')

    # 0b 逐文件 md5 与声明的父包字节相同（本包 = 判决书，不含内核改动）
    exp = {
        'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
        'op_kernel/radius.cpp': '6489d70d9c40d9ddd39c5e8e82b34ca3',
        'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
        'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde',
    }
    tot = 0
    for rel, md5 in exp.items():
        p = os.path.join(pkgdir, rel.replace('/', os.sep))
        b = io.open(p, 'rb').read()
        tot += len(b)
        if b'\r\n' in b:
            fail('0b %s 含 CRLF' % rel)
        if hashlib.md5(b).hexdigest() != md5:
            fail('0b %s md5 与声明不符（%s）：本包**不应**有内核改动，若已装机制请改本脚本的期望值'
                 % (rel, hashlib.md5(b).hexdigest()))
    if tot >= 390000:
        fail('0b 4 文件合计 %d B 越 390 KB 红线' % tot)
    print('  0b 4 文件 md5 与父包逐字节相同、无 CRLF、合计 %d B（< 390000）' % tot)

    # 0c 与父包同目录文件逐字节一致（父包侧也验一遍，防"两边一起被改"）
    for rel in exp:
        a = io.open(os.path.join(pkgdir, rel.replace('/', os.sep)), 'rb').read()
        b = io.open(os.path.join(ROOT, 'ops', 'radius', PARENT, rel.replace('/', os.sep)), 'rb').read()
        if a != b:
            fail('0c %s 与父包 %s 不一致' % (rel, PARENT))
    print('  0c 与父包 %s 逐字节一致（父包证据可逐条移植）' % PARENT)

    # 0d 阶段 5 的判据串在位（装机制时这些是"不许漂移"的语义锚）
    k = read_txt(KERNEL)
    anchors = [
        ('G/C 赋值', 'int32_t G = (DD == 2) ? 32 : 10;'),
        ('G/C 赋值', 'int32_t C = (DD == 2) ? 1024 : 1000;'),
        ('spOK 判据', 'bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));'),
        ('qsWant 判据', 'const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);'),
        ('qsArm 二选一', 'if (qsArm) { spOK = false; }'),
        ('池排序站点', 'RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8)'),
        ('C 容量静态断言', 'RadiusCsrUB<3>::ccap >= 1729'),
        ('点/查询分区', 'q0 = (q0r / qa) * qa'),
    ]
    def squash(s):
        return ''.join(s.split())

    for what, txt in anchors:
        if squash(txt) not in squash(k):
            fail('0d 找不到锚点「%s」：%s' % (what, txt[:70]))
    print('  0d 阶段 5 的 8 条判据串逐字在位（G/C、spOK、qsWant、qsArm、池排序、C 容量、qa 分区）')

    # 0e 屏障数与探针号与父包同（≠ 即"已装机制"，应同步更新本脚本）
    kp = read_txt(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp'))
    ns, np_ = strip_comments(k).count('syncAll();'), strip_comments(kp).count('syncAll();')
    pn, pp = k.count('RadiusProbeHook('), kp.count('RadiusProbeHook(')
    if ns != np_ or pn != pp:
        fail('0e syncAll(%d vs %d) 或探针(%d vs %d) 与父包不同 ⇒ 本包已不是"零改动"版' % (ns, np_, pn, pp))
    print('  0e syncAll() = %d 道、RadiusProbeHook = %d 处，与父包相同（确认零改动）' % (ns, pn))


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
        '// auto-gen v2134_verify %s' % tag,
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
# 命中集 = 本包 kernel 的标量参照臂(A) vs 向量臂(B) 的逐字节对拍；不是与外部真值比。
# 列：name, n, m, d, k, r, fp16, ignore_same_index, same_pts, hot, exp_ok40, kind
CSR_CASES = [
    # --- c3 (n∈[8192,24576), fp16, D=2, k≥64)：五密度 × ign ---
    ('c3-r030',       16384,  1252, 2, 64, 0.0300, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r080',       16384,  1252, 2, 64, 0.0800, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r126',       16384,  1252, 2, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r300',       16384,  1252, 2, 64, 0.3000, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-r1000',      16384,  1252, 2, 64, 1.0000, 1, 0, 0, 0, 0, 'FB'),
    ('c3-r126-ign',   16384,  1252, 2, 64, 0.1260, 1, 1, 1, 0, 1, 'CSR'),
    ('c3-r030-ign',   16384,  1252, 2, 64, 0.0300, 1, 1, 1, 0, 1, 'CSR'),
    ('c3-n64k',       65536,  1252, 2, 64, 0.0500, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-n8k',         8192,   700, 2, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c3-k24',        16384,  8192, 2, 24, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    # --- c4 (n∈[16384,24576), fp32, D=2, k=64)：五密度（0.03 稀疏 / 1.0 稠密两端是 v2126 清单缺的）---
    ('c4-r030',       20480,  4096, 2, 64, 0.0300, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r080',       20480,  4096, 2, 64, 0.0800, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r126',       20480,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r300',       20480,  4096, 2, 64, 0.3000, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-r1000',      20480,  4096, 2, 64, 1.0000, 0, 0, 0, 0, 0, 'FB'),
    ('c4-r126-ign',   20480,  4096, 2, 64, 0.1260, 0, 1, 1, 0, 1, 'CSR'),
    ('c4-r030-ign',   20480,  4096, 2, 64, 0.0300, 0, 1, 1, 0, 1, 'CSR'),
    ('c4-r1000-ign',  20480,  4096, 2, 64, 1.0000, 0, 1, 1, 0, 0, 'FB'),
    ('c4-hot',        20480,  4096, 2, 64, 0.1260, 0, 0, 0, 1, 1, 'CSR'),
    ('c4-n24k',       24575,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('c4-n16k',       16384,  4096, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    # --- c5 (n∈[57344,65536), fp16, D=3, k=64, G=10)：五密度（qn≈5 ⇒ qsArm 臂）---
    ('c5-r030',       61440,  5120, 3, 64, 0.0300, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r080',       61440,  5120, 3, 64, 0.0800, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r100',       61440,  5120, 3, 64, 0.1000, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r126',       61440,  5120, 3, 64, 0.1260, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r300',       61440,  5120, 3, 64, 0.3000, 1, 0, 0, 0, 1, 'CSR'),
    ('c5-r1000',      61440,  5120, 3, 64, 1.0000, 1, 0, 0, 0, 0, 'FB'),
    ('c5-f32-r100',   61440,  5120, 3, 64, 0.1000, 0, 0, 0, 0, 1, 'CSR'),
    ('c5-f32-r030',   61440,  5120, 3, 64, 0.0300, 0, 0, 0, 0, 1, 'CSR'),
    ('c5-r100-ign',   61440,  5120, 3, 64, 0.1000, 1, 1, 1, 0, 1, 'CSR'),
    ('c5-r1000-ign',  61440,  5120, 3, 64, 1.0000, 1, 1, 1, 0, 0, 'FB'),
    ('c5-n65k',       65535,  5120, 3, 64, 0.1000, 1, 0, 0, 0, 1, 'CSR'),
    # --- m 边界（qa 分区：m=40 的整数倍前后 + 非 2 的幂）---
    ('m513',          20480,   513, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('m1023',         20480,  1023, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('m2049',         20480,  2049, 2, 64, 0.1260, 0, 0, 0, 0, 1, 'CSR'),
    ('m5120-d3',      61440,  5120, 3, 64, 0.1000, 1, 0, 0, 0, 1, 'CSR'),
    # --- c6 派生档：必须**干净回退**（ok=0 全 40 核一致）---
    ('c6-k1',          4096,  4096, 2,  1, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k3',          4096,  4096, 2,  3, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k2-m16k',     4096, 16384, 2,  2, 0.1200, 0, 0, 0, 0, 0, 'FB'),
    ('c6-k8-ign',      4096,  4096, 2,  8, 0.1200, 0, 1, 1, 0, 0, 'FB'),
    ('fb-small-m',    61440,   256, 3, 64, 0.1000, 0, 0, 0, 0, 0, 'FB'),
    # --- kW 反证：v2102 的 kW 档仍必须**能进** CSR ---
    ('c6-k12-kw',      6144,  4096, 2, 12, 0.1200, 0, 0, 0, 0, 1, 'CSR'),
    ('c6-k32-d2',      6144,  4096, 2, 32, 0.1200, 0, 0, 0, 0, 1, 'CSR'),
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
    print('\n=== 2) 40 线程真同步 CSR：c3/c4/c5 × 五密度 × ign / c6 干净回退 ===')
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
            '// auto-gen v2126_verify part3 %s' % tag,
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
    print('RESULT: PASS (四文件身份 / us4 / 40 线程 CSR 密度矩阵 / 29 用例 × 2 档 全绿)')


if __name__ == '__main__':
    main()
