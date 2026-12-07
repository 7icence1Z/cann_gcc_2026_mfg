#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""40-thread full gate for v2074-c5-slab-c4-wb（v2071 基线 + Stage 5 x 连续段池装载）.

本文件由 build/v2074_gate/make_gate.py 从 build/v2071_gate/gate_v2071_csr.py 改锚点生成；
用例矩阵 30 条、PROBE 11 槽、T9 光环翻转断言**一字未改**（唯一变量原则）。
v2071 的原始说明：

本文件由 build/v2071_gate/make_gates.py 从 build/v2066_c6csr_gate/gate_v2066.py 改锚点生成（冻结源一字未改），
并追加 T9 的 halo 断言翻转：本包 `bool haloG = false;` ⇒ 探针 id5 必须全 0.

用法：python -X utf8 -B build/v2071_gate/gate_v2071_csr.py [用例名筛选...]

三步：
  [0] `RadiusCsrPrefixVec` 单元测试（继承 v2062；顺带复核 12 条 UB 布局 static_assert 仍成立）
  [1] `build/_prefire_check.py --parent=v2058-t8-halo2d-ycast`（体积 / CRLF / 新增行约束）
  [2] 把 `build/v2056_gate/test_v2056.py`（40 线程真同步 A/B 逐字节对拍）文本改成 v2066 口径：
      · PKG 指向本包、输出目录 build/v2066_c6csr_gate/_out
      · 父包 18 个用例（c4 光环族 / c5 / cid fail-open / 退化门）**全部保留** ⇒ 先证「k%8==0 路径一字未动」
      · 新增 11 个 `kW-*` 用例：D=2/fp32/n∈{4096,8192}/k∈{9,15,17,25,31}/r∈{0.1,0.126,2.0}，
        外加 ign/same/hot 三个旁路 + 四个 fail-closed（k<9 / 预算不足 / 稠密 r=2.0 网格退化）
      · 断言：`kW-*` 里 hit=1 必须 `pfx=80`（= 40 核 × 2 次 `RadiusCsrPrefixVec` ⇒ 真进了 CSR）、
        hit=0 必须 `pfx=0`（段 3 之前就 fail-closed）；剩下的 ok=40/nqsum=m/unwritten=0/逐字节相同沿用父包断言
"""
import importlib.util
import io
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build/v2074_gate"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2074-c5-slab-c4-wb"
KER = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
OUTD = "os.path.join(ROOT, 'build', 'v2074_gate', '_out')"

SRC = ROOT / "build/v2056_gate/test_v2056.py"

# ---- ① 探针数组 8 槽 → 11 槽（内核新增 id=10 一路证据）----
PROBE_PATCHES = [
    ("std::vector<long long> pbv(40 * 8, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);",
     "std::vector<long long> pbv(40 * 11, 0), pbu_v(40 * 24, 0), pbs_v(40 * 24, 0), pba_v(40 * 24, 0);"),
    ("                for (int i = 0; i < 8; ++i) { pbv[t * 8 + i] = g_pb[i]; }",
     "                for (int i = 0; i < 11; ++i) { pbv[t * 11 + i] = g_pb[i]; }"),
    ("        long long pb[8] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};",
     "        long long pb[11] = {0}, pbu[24] = {0}, pbs[24] = {0}, pba[24] = {0};"),
    ("            for (int i = 0; i < 8; ++i) { pb[i] += pbv[t * 8 + i]; }",
     "            for (int i = 0; i < 11; ++i) { pb[i] += pbv[t * 11 + i]; }"),
    ('        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5]);',
     '        std::printf("PROBE spok=%lld nosok=%lld batch=%lld qs=%lld qsok=%lld qsfb=%lld halo=%lld'
     ' cache=%lld fon=%lld pfx=%lld used_spOK:",\n'
     '                    pb[2], pb[1], pb[3], pb[6], pb[7], pb[4], pb[5], pb[8], pb[9], pb[10]);'),
    ("static thread_local long long g_pb[8] = {0};",
     "static thread_local long long g_pb[11] = {0};"),
    ("    if (id < 0 || id >= 8) { return; }",
     "    if (id < 0 || id >= 11) { return; }"),
]

# ---- ② 用例表：沿用 v2060 的 c5 判题形状 + 两条 cid fail-open 用例 ----
CASE_PATCHES = [
    ("    ('c5-d3-f16-n57k',      57344,  5376,  3, 64,  0.10,  1,  0,  0,  0, 1),",
     "    ('c5-d3-f16-n61k',      61440,  5120,  3, 64,  0.10,  1,  0,  0,  0, 1),"),
    ("    ('c5-d3-f32-n57k',      57344,  5376,  3, 64,  0.10,  0,  0,  0,  0, 1),",
     "    ('c5-d3-f32-n61k',      61440,  5120,  3, 64,  0.10,  0,  0,  0,  0, 1),"),
    ("    ('k2048-d3-degrade',    16384,  4096,  3, 2048, 0.10,  1,  0,  0,  0, 0),",
     "    ('k2048-d3-degrade',    16384,  4096,  3, 2048, 0.10,  1,  0,  0,  0, 0),\n"
     "    # ---- [v2060 沿用] cid 缓存 fail-open 用例 ----\n"
     "    ('nofit-cid-d3',        81920,  5376,  3, 64,  0.10,  1,  0,  0,  0, 1),\n"
     "    ('nofit-cid-d2',       163840,  1024,  2, 512, 0.02,  0,  0,  0,  0, 1),\n"
     "    # ---- [v2066] kW 档：k%8!=0 的 c6 形状（rst = ceil8(k) ∈ {16,24,32}）----\n"
     "    ('kW-k31-n4k-m8k',       4096,  8192,  2, 31,  0.126, 0,  0,  0,  0, 1),  # kk=31 rst=32 qa=4\n"
     "    ('kW-k31-hot',           4096,  8192,  2, 31,  0.126, 0,  0,  0,  1, 1),  # 聚簇热点\n"
     "    ('kW-k31-dense-r2',      4096,  8192,  2, 31,  2.00,  0,  0,  0,  0, 0),  # 稠密 r=2.0 ⇒ 2D 格退化\n"
     "    #      （r >= 点云跨度/G ⇒ 每维只剩 1~2 格 ⇒ `bad` ⇒ 40 核一致 fail-closed；此档网格本就剪不掉枝）\n"
     "    ('kW-k25-n4k-m16k',      4096, 16384,  2, 25,  0.100, 0,  0,  0,  0, 1),  # kk=25 rst=32\n"
     "    ('kW-k25-same',          4096, 16384,  2, 25,  0.126, 0,  0,  1,  0, 1),  # 同点集（不剔 j==i）\n"
     "    ('kW-ign-k25',           4096, 16384,  2, 25,  0.126, 0,  1,  1,  0, 1),  # ignSame 罚项路\n"
     "    ('kW-k17-n4k-m32k',      4096, 32768,  2, 17,  0.126, 0,  0,  0,  0, 1),  # kk=17 rst=24 nwp=3\n"
     "    ('kW-k15-hf',            4096, 16384,  2, 15,  0.100, 0,  0,  0,  0, 1),  # rst=16 + 光环被预算挤掉\n"
     "    ('kW-k31-n8k-m12k',      8192, 12288,  2, 31,  0.126, 0,  0,  0,  0, 1),  # n=8192 上界\n"
     "    # ---- [v2066] kW fail-closed：三条必须 ok=0/pfx=0（阶 0 或预算闸挡下，逐字节仍等于标量链）\n"
     "    ('kW-k7-nofit',          4096,  8192,  2,  7,  0.126, 0,  0,  0,  0, 0),  # k<9 ⇒ 内核 kW 门\n"
     "    ('kW-k9-nofit',          4096,  8192,  2,  9,  0.126, 0,  0,  0,  0, 0),  # 预算不可能满足\n"
     "    ('kW-k25-nofit',         4096,  4096,  2, 25,  0.126, 0,  0,  0,  0, 0),  # staging 放不进 o0\n"),
]

# ---- ③ 断言：v2060 的 cache/fon 保留，新增 pfx（= 向量前缀和真执行的核数）----
ASSERT_PATCHES = [
    ("    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}",
     "    QSCELL = {}; QSSORT = {}; QSFB = {}; HALO = {}; CACHE = {}; FON = {}; PREFIX = {}"),
    ("        mhl = re.search(r'halo=(\\d+)', note[1])",
     "        mhl = re.search(r'halo=(\\d+) cache=(\\d+) fon=(\\d+) pfx=(\\d+)', note[1])"),
    ("        if mhl is not None:\n            HALO[name] = int(mhl.group(1))",
     "        if mhl is not None:\n"
     "            HALO[name] = int(mhl.group(1)); CACHE[name] = int(mhl.group(2))\n"
     "            FON[name] = int(mhl.group(3)); PREFIX[name] = int(mhl.group(4))"),
    ("        for _n in ('c5-d3-f16-n57k', 'c5-d3-f32-n57k', 'nofit-n20k-m2k'):",
     "        for _n in ('c5-d3-f16-n61k', 'c5-d3-f32-n61k', 'nofit-n20k-m2k',\n"
     "                   'nofit-cid-d3', 'nofit-cid-d2'):"),
    ("        print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok + 光环真跑)'\n"
     "              % len(CASES))\n    else:",
     "        # ---- [v2060 沿用] cid 缓存两路证据 ----\n"
     "        if CACHE.get('halo-c4-real', 0) != 40 or CACHE.get('halo-c4-gp1360', 0) != 40:\n"
     "            bad += 1\n"
     "            print('  FAIL：[v2060] cid 缓存在 c4 用例上没满 40 核（real=%r gp1360=%r）'\n"
     "                  % (CACHE.get('halo-c4-real'), CACHE.get('halo-c4-gp1360')))\n"
     "        for _n in ('nofit-cid-d3', 'nofit-cid-d2'):\n"
     "            if FON.get(_n, -1) != 40 or CACHE.get(_n, -1) != 0:\n"
     "                bad += 1\n"
     "                print('  FAIL：[v2060] %s 应走 fail-open：cache=%r fon=%r'\n"
     "                      % (_n, CACHE.get(_n), FON.get(_n)))\n"
     "        # ---- [v2062] 向量前缀和真执行证据 ----\n"
     "        #   `RadiusCsrPrefixVec` 每核被调 **2 次**（点直方图一次、查询直方图一次）⇒ 20 核*2=40 只在\n"
     "        #   本机 40 线程拓扑下恒为 2*40 = 80（线程 = 核）。\n"
     "        _pbad = 0\n"
     "        for _pc in CASES:\n"
     "            _pv = PREFIX.get(_pc[0], -1)\n"
     "            if _pv != (80 if _pc[10] else 0):\n"
     "                _pbad += 1\n"
     "                print('  FAIL：[v2062] %s 的向量前缀和调用次数 = %r（应 %d）'\n"
     "                      % (_pc[0], _pv, 80 if _pc[10] else 0))\n"
     "        if _pbad:\n"
     "            bad += _pbad\n"
     "        else:\n"
     "            print('  向量前缀和证据：id10 调用次数（每核 2 次：点 + 查询）= %s'\n"
     "                  % ' '.join('%s=%d' % (_c[0], PREFIX.get(_c[0], -1)) for _c in CASES))\n"
     "        # ---- [v2066] kW 档（k%8 != 0）执行证据 ----\n"
     "        _kwh = [_c for _c in CASES if _c[0].startswith('kW-') and _c[10]]\n"
     "        _kwn = [_c for _c in CASES if _c[0].startswith('kW-') and not _c[10]]\n"
     "        _kwb = 0\n"
     "        for _c in _kwh:\n"
     "            if PREFIX.get(_c[0], -1) != 80:\n"
     "                _kwb += 1\n"
     "                print('  FAIL：[v2066] kW 用例 %s 的向量前缀和次数 = %r（应 80 ⇒ 真进了 CSR）'\n"
     "                      % (_c[0], PREFIX.get(_c[0], -1)))\n"
     "        for _c in _kwn:\n"
     "            if PREFIX.get(_c[0], -1) != 0:\n"
     "                _kwb += 1\n"
     "                print('  FAIL：[v2066] kW fail-closed 用例 %s 的段 3 被跑了（pfx=%r）'\n"
     "                      % (_c[0], PREFIX.get(_c[0], -1)))\n"
     "        if len(_kwh) < 8 or len(_kwn) < 4:\n"
     "            _kwb += 1\n"
     "            print('  FAIL：[v2066] kW 用例数不足（hit=%d nofit=%d）' % (len(_kwh), len(_kwn)))\n"
     "        if _kwb:\n"
     "            bad += _kwb\n"
     "        else:\n"
     "            print('  kW 证据：k%%8!=0 真进 CSR %d 例（rst=16/24/32 三档 × r=0.1/0.126/2.0 三密度），'\n"
     "                  'fail-closed %d 例（k<9 / 预算不足）' % (len(_kwh), len(_kwn)))\n"
     "        if bad == 0:\n"
     "            print('RESULT: PASS   (%d 个用例：40 线程真同步 A/B 逐字节相同 + 全 ok'\n"
     "                  ' + 光环关闭(T9) + cid 缓存双向 + 向量前缀和 40/40)' % len(CASES))\n"
     "    else:"),
]



# ---- [v2065 T9] 2D Halo 显式关闭：探针 id5 必须全 0（内核对 haloG=false 无条件）----
T9_HALO_PATCHES = [
    ("        if H1 <= 0 or H4 <= 0:\n"
     "            bad += 1\n"
     "            print('  FAIL：光环分支在 c4 用例上零命中（`useHalo2D` 没真跑 ⇒ 本包等于没写）')",
     "        if H1 != 0 or H2 != 0 or H3 != 0 or H4 != 0 or H5 != 0:\n"
     "            bad += 1\n"
     "            print('  FAIL：[T9] haloG=false 但探针 id5 非 0（%r）' % ((H1, H2, H3, H4, H5),))"),
    ("        if H5 <= 0:\n"
     "            bad += 1\n"
     "            print('  FAIL：gp=1360（gxa=40, 32x32 网格）档没进光环 ⇒ spB 别名雷区零覆盖')", ""),
    ("        if H3 <= 0:\n"
     "            bad += 1\n"
     "            print('  FAIL：超密格（al64 > pcap）一次都没进过光环标量扫')", ""),
]

# ---------------------------------------------------------------------------
# [0] RadiusCsrPrefixVec 单元测试
# ---------------------------------------------------------------------------
_STUB = r'''
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <vector>
#include <algorithm>
#define __aicore__
enum class TPosition { VECCALC };
enum class RoundMode { CAST_ROUND };
typedef unsigned short half;
enum PipeIx { PIPE_V, PIPE_ALL };
template <PipeIx P> inline void PipeBarrier() {}

static const int UB_BYTES = 192 * 1024;
static std::vector<unsigned char> g_ubuf(UB_BYTES, 0);
static unsigned char *g_ub = g_ubuf.data();

template <typename T>
struct LocalTensor {
    T *p; int32_t base; uint32_t len;
    LocalTensor() : p(nullptr), base(0), len(0) {}
    LocalTensor(TPosition, int32_t byteOff, int32_t n)
        : p((T *)(g_ub + byteOff)), base(byteOff), len((uint32_t)n) {}
    LocalTensor operator[](uint32_t i) const {
        LocalTensor r = *this; r.p += i; r.base += (int32_t)(i * sizeof(T)); r.len -= i; return r;
    }
    T GetValue(uint32_t i) const { return p[i]; }
    void SetValue(uint32_t i, T v) const { p[i] = v; }
    template <typename U> LocalTensor<U> ReinterpretCast() const {
        LocalTensor<U> r; r.p = (U *)p; r.base = base;
        r.len = (uint32_t)((uint64_t)len * sizeof(T) / sizeof(U)); return r;
    }
};

inline void Duplicate(LocalTensor<float> d, float v, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = v; }
}
inline void Adds(LocalTensor<float> d, const LocalTensor<float> &s, float v, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = s.p[i] + v; }
}
inline void Adds(LocalTensor<int32_t> d, const LocalTensor<int32_t> &s, int32_t v, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = s.p[i] + v; }
}
inline void Add(LocalTensor<float> d, const LocalTensor<float> &a, const LocalTensor<float> &b,
                uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = a.p[i] + b.p[i]; }
}
inline void Sub(LocalTensor<float> d, const LocalTensor<float> &a, const LocalTensor<float> &b,
                uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = a.p[i] - b.p[i]; }
}
// ---- `Gather` 走**字节域**（同 shim2dt.h L230 / 本仓真机码）----
inline void Gather(LocalTensor<float> d, const LocalTensor<float> &s,
                   const LocalTensor<uint32_t> &idx, uint32_t baseAddr, uint32_t n) {
    (void)baseAddr;
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = *(const float *)((const char *)s.p + idx.p[i]); }
}
// ---- `Cast(int32<-float)` 截断（同内核 `FPGATE_LAND` 桩；对精确整数与 `(int32_t)(x+0.5f)` 等价）----
inline void Cast(LocalTensor<int32_t> d, const LocalTensor<float> &s, RoundMode, int32_t n) {
    for (int32_t i = 0; i < n; ++i) { d.p[i] = (int32_t)s.p[i]; }
}
'''

_MAIN = r'''
static int g_bad = 0, g_cases = 0;

template <int DD>
static void run_one(int C, int pat, int fill, const char *tag) {
    // `offT.SetValue(C, ...)` 要落在 `cOff` 的 `ccap` 容量内 ⇒ C <= ccap-1（真核 DD2/DD3 是 1024/1000）
    if (C > RadiusCsrUB<DD>::ccap - 1) { return; }
    RadiusCsrUB<DD> u;
    std::fill(g_ubuf.begin(), g_ubuf.end(), (unsigned char)fill);
    std::vector<float> srcv(C), prev(C);
    for (int c = 0; c < C; ++c) {
        int32_t tot = 0, pre = 0;
        if (pat == 0) { tot = (int32_t)((c * 37 + 11) % 64); pre = (int32_t)((c * 53 + 7) % 41); }
        else if (pat == 1) { tot = 0; pre = 0; }
        else if (pat == 2) { tot = (c == (C / 3)) ? 65535 : 0; pre = (c == (C / 2)) ? 65535 : 0; }
        else { tot = 4096; pre = 3; }
        srcv[c] = (float)tot; prev[c] = (float)pre;
        u.cAcc.SetValue((uint32_t)c, (float)tot);
        u.hrow.SetValue((uint32_t)c, (float)pre);
    }
    std::vector<int32_t> roff((size_t)C + 1), rmy((size_t)C), rtot((size_t)C);
    int32_t run = 0;
    for (int c = 0; c < C; ++c) {
        const int32_t tot = (int32_t)(srcv[c] + 0.5f);
        const int32_t pre = (int32_t)(prev[c] + 0.5f);
        roff[c] = run; rmy[c] = run + pre; rtot[c] = tot; run += tot;
    }
    roff[C] = run;
    RadiusCsrPrefixVec<DD>(u, u.cAcc, u.hrow, u.cOff, u.cMy, u.cTot, C);
    ++g_cases;
    int bad = 0;
    for (int c = 0; c < C; ++c) {
        if (u.cOff.GetValue((uint32_t)c) != roff[c]) { bad |= 1; }
        if (u.cMy.GetValue((uint32_t)c) != rmy[c]) { bad |= 2; }
        if (u.cTot.GetValue((uint32_t)c) != rtot[c]) { bad |= 4; }
        // `cAcc` / `hrow` 必须活过后缀和（光环阶段 5 还要读）
        if (u.cAcc.GetValue((uint32_t)c) != srcv[c]) { bad |= 8; }
        if (u.hrow.GetValue((uint32_t)c) != prev[c]) { bad |= 16; }
    }
    if (u.cOff.GetValue((uint32_t)C) != roff[C]) { bad |= 32; }
    if (bad) {
        ++g_bad;
        std::printf("  FAIL  DD=%d C=%-4d pat=%d fill=0x%02x bitmask=%d\n", DD, C, pat, fill, bad);
    }
    (void)tag;
}

int main() {
    const int cs[] = {1024, 1000, 996, 13, 8, 7, 1};
    const int fills[] = {0x00, 0xCD, 0x7F};
    for (int ci = 0; ci < 7; ++ci) {
        for (int pat = 0; pat < 4; ++pat) {
            for (int fi = 0; fi < 3; ++fi) {
                run_one<2>(cs[ci], pat, fills[fi], "d2");
                run_one<3>(cs[ci], pat, fills[fi], "d3");
            }
        }
    }
    // 非 2 的幂 / 贴 ccap 边界：DD=2 的 ccap=1280，DD=3 的 ccap=1024
    run_one<2>(1272, 0, 0xCD, "d2-edge");
    run_one<2>(1279, 1, 0x7F, "d2-edge");
    run_one<3>(1001, 0, 0xCD, "d3-edge");
    run_one<3>(1016, 2, 0x7F, "d3-edge");   // C%8==0 但 C!=真 C，判 c8 == C 分支
    std::printf("PREFIX UNIT: %d 组（C/DD/分布/UB 预填）bad=%d\n", g_cases, g_bad);
    return (g_bad == 0) ? 0 : 1;
}
'''


def step_unit():
    print("================ [0/3] RadiusCsrPrefixVec 单元测试 ================", flush=True)
    t = io.open(str(KER), encoding="utf-8", newline="").read()
    i = t.index("template <int DD>\nstruct RadiusCsrUB {")
    j = t.index("// ============== [v2032] 格首排池")
    ub = t[i:j]
    k = t.index("template <int DD>\n__aicore__ inline void RadiusCsrPrefixVec")
    m = t.index("template <int DD, bool FP16, class SyncFn>")
    helper = t[k:m]
    assert "RadiusCsrPrefixVec" in helper and "Gather" in helper
    tu = OUT / "_tu_prefix.cpp"
    with open(tu, "w", encoding="utf-8", newline="\n") as f:
        f.write(_STUB + "\n" + ub + "\n" + helper + "\n" + _MAIN)
    exe = OUT / "_tu_prefix.exe"
    spec = importlib.util.spec_from_file_location(
        "ab2dt", str(ROOT / "build/research/2dtile/ab2dt.py"))
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    r = subprocess.run([ab.GXX, "-O2", "-std=c++17", "-w", "-o", str(exe), str(tu)],
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
        raise SystemExit("单元测试编译失败")
    r2 = subprocess.run([str(exe)], capture_output=True, text=True, errors="replace")
    print(r2.stdout.strip())
    if r2.returncode != 0:
        print(r2.stderr[-2000:])
        raise SystemExit("单元测试 FAILED（rc=%d）" % r2.returncode)
    print("  -> PASS", flush=True)
    return 0


def step_prefire():
    print("================ [1/3] prefire check (%s) ================" % PKG, flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/_prefire_check.py",
                        "--parent=ops/radius/v2058-t8-halo2d-ycast",
                        "ops/radius/%s" % PKG], cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("prefire check FAILED (rc=%d)" % r.returncode)
    return 0


def run_case_matrix():
    text = SRC.read_text(encoding="utf-8")
    patches = ([("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % PKG),
                ("OUTD = os.path.join(HERE, '_out')", "OUTD = %s" % OUTD)]
               + PROBE_PATCHES + CASE_PATCHES + ASSERT_PATCHES + T9_HALO_PATCHES)
    for old, new in patches:
        assert old in text, "锚点没找到：%r" % (old[:90],)
        text = text.replace(old, new, 1)
    dst = OUT / "_run_matrix.py"
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("\n================ [2/3] 40-thread A/B matrix (%s) ================" % PKG, flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)] + sys.argv[1:],
                       cwd=str(ROOT))
    return r.returncode


def main():
    step_unit()
    step_prefire()
    rc = run_case_matrix()
    if rc != 0:
        print("\nGATE FAILED on %s (rc=%d)" % (PKG, rc), flush=True)
        return rc
    print("\nGATE PASSED ON %s!" % PKG, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
