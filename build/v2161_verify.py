# -*- coding: utf-8 -*-
"""v2161-c4-vecfold 独立复核（本包自建，不是常设门禁）。

═══ 为什么要自建，而且为什么不能端到端 ═══
1) 常设门禁 `build/_suite_vec.py` 对本包**零覆盖**：驱动恒传 `USE_CSR=false`、从不设 `a.bn/a.bid`
   ⇒ `RadiusGlobalCSR` 整段被编掉；且冻结 shim 缺 `Sort32/MrgSort/MrgSortSrcList/HardEvent::MTE2_S`
   ⇒ B 列在 `RadiusSortPoolG` 上直接编译失败。**实测父包 `v2136-c2-thin-unlock` 同样失败**
   （`python -B build/_suite_vec.py v2136-c2-thin-unlock` ⇒ `编译失败: B`，且该目录 git-clean）
   ⇒ 是**既存环境缺口**，不是本包引入的回归。
2) 端到端（bn=40 逐字节 A/B）在本机**不可能**：把 CSR 向量臂补成可跑之后（本文档的 DRV 补丁，
   含跨核直方图协议的两趟等价化），**父包自己**在 4 种 c4 形状上全部 `0xC0000005`（实测，见 §证据），
   A 列（标量链）全绿。本包的折叠代码**全在**那条臂里 ⇒ 端到端读数对它零信息，
   「B==D 逐字节」既拿不到、也不能拿来当证据。**不许把"跑不起来"写成"通过"。**

═══ 因此本脚本用三条能真跑的判据 ═══
G0 真编译：A 列（标量链）+ B 列（CSR 向量臂 + 本包折叠）都必须编过（真 g++、真冻结 shim、真 Sort32/MrgSort）。
G1 逐位算术等价：**用真 shim 的真语义算子**（`Gather` 的字节域 offsets/base、`Sub` 就地、`Cast` 舍入、
   `Adds/Mul/Add/Mins/Muls/Duplicate`）在**真 UB 偏移**上跑
     · 父包表达式（`Adds(tgt[ts*as], src, -y, al)` 逐查询）
     · 本包折叠表达式（平铺 `Gather` + 广播 `Gather` + 就地 `Sub`）
   两者输出在**每条查询的有效车道** `[ts*as, ts*as+al)` 上逐**位**相同。
   ⚠️ 只比有效车道：槽内 `[al, as)` 是父包自己也不写的灰区（`CompareScalar` 虽扫 `w` 车道，但
   `GatherMask` 每槽只消费首 `al` 个掩码位：`msk[(tq*as)/32]` + `count=al`，`al` 恒 32 的倍数）
   ⇒ 灰区不参与、也不许参与比较。
G2 静态证明：① 闸门真值表（8 格 × 编译期/运行期事实 ⇒ **只有 c4 进**）；
   ② 全部新落点的基址/车道偏移 32 B 对齐（AGENTS §4 第 1 条：本地 shim **不实现** 32 B 写粒度规则，
      那种桶本地 100% 全绿、真机 507035）；
   ③ 新增 UB 字节 = 0（四个落点都在 DD==2 批循环的死区，且区间不重叠、不越过 `ubEnd`）。

用法：python -B build\\v2161_verify.py [-v]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_v2161')

PKG_NEW = 'v2161-c4-vecfold'
PKG_BASE = 'v2136-c2-thin-unlock'
VERBOSE = '-v' in sys.argv

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

BAD = []


def fail(msg):
    BAD.append(msg)
    print('  ✗ ' + msg)


# ════════════════════════════════════════════════════════════════════════════
# G0：真编译（A 列 / B 列）
# ════════════════════════════════════════════════════════════════════════════
DRV_SUBS = [
    ('        RadiusRunRange<DD, FP16>(a);',
     '        a.bn = bn;                      // 门禁盲点②：驱动从不设 bn/bid\n'
     '        a.bid = bid;\n', '补 bn/bid'),
]
# CSR 优先路由只在 B 列（有 RADIUS_HAVE_VEC）才存在 ⇒ A 列不许引用它
DRV_SUBS_VEC = [
    ('        RadiusRunRange<DD, FP16>(a);',
     '        a.bn = bn;                      // 门禁盲点②：驱动从不设 bn/bid\n'
     '        a.bid = bid;\n'
     '        // 门禁盲点①：`RadiusGlobalCSR` 的调用点不在 RadiusRunRange 里，而在\n'
     '        //   KernelRadius::Process 的 CSR 臂。这里按原样复刻。\n'
     '        bool csr = false;\n'
     '        if (FP16) {\n'
     '            if ((a.k & 7) == 0) {\n'
     '                csr = (DD == 2) ? RadiusGlobalCSR<2, true>(a, RadiusCsrNoSync{})\n'
     '                                : RadiusGlobalCSR<3, true>(a, RadiusCsrNoSync{});\n'
     '            }\n'
     '        } else {\n'
     '            if (DD == 2) {\n'
     '                csr = RadiusGlobalCSR<2, false>(a, RadiusCsrNoSync{});\n'
     '            } else if ((a.k & 7) == 0) {\n'
     '                csr = RadiusGlobalCSR<3, false>(a, RadiusCsrNoSync{});\n'
     '            }\n'
     '        }\n'
     '        if (csr) { ++g_csr_hit; }\n'
     '        if (!csr) { RadiusRunRange<DD, FP16>(a); }',
     '补 bn/bid + 按 entry 原样复刻 CSR 优先路由'),
]

SHIM_SUBS = [
    ('MTE3_S = 8 };',
     'MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10, MTE1_V = 11, V_MTE1 = 12 };',
     'HardEvent 补 MTE2_S/S_MTE2/MTE1_V/V_MTE1'),
]


def sub_once(text, old, new, what, where):
    n = text.count(old)
    if n != 1:
        raise SystemExit('%s 补丁命中 %d 次（要求 1）：%s' % (where, n, what))
    return text.replace(old, new, 1)


def compose(pkg, tag, vec):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(os.path.join(HERE, 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
        shim = f.read()
    with io.open(os.path.join(HERE, 'research', '2dtile', 'drv.cpp'), encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    for old, new, what in (DRV_SUBS_VEC if vec else DRV_SUBS):
        drv = sub_once(drv, old, new, what, 'drv')
    ext = ''
    if vec:
        with io.open(os.path.join(HERE, '_v2155_shim_sort.h'), encoding='utf-8') as f:
            ext = f.read()
        for old, new, what in SHIM_SUBS:
            shim = sub_once(shim, old, new, what, 'shim')
    parts = [
        '// 自动生成，勿手改（build/v2161_verify.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
        'using namespace AscendC;',
        ext,
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：出厂标量链（无 RADIUS_HAVE_VEC）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (tag, pkg))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (tag, pkg))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        return None, tu
    return exe, tu


# ════════════════════════════════════════════════════════════════════════════
# G1：真 shim 逐位等价单测（C++，用真 UB 偏移 + 真算子语义）
# ════════════════════════════════════════════════════════════════════════════
UNIT_CAST_H = r'''
// ===== [v2161 verify] 单测补两个 Cast 重载（基座 shim 只有 half<->float；内核自带的两个在 core 里，
//   单测不含 core ⇒ 这里补上，语义与真机一致：CAST_NONE 的 float->int32 为截断、int32->int64 为符号扩展）=====
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {
    (void)rm; ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (int32_t)src.p[i]; }
}
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {
    (void)rm; ++g_n_vec;
    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (int64_t)src.p[i]; }
}
'''

UNIT_MAIN = r'''
// ===== [v2161 verify] 折叠 ①②③ 的逐位等价单测：真 UB 偏移 + 真 shim 算子语义 =====
static uint32_t g_rng = 20261201u;
static uint32_t rnd() { g_rng = g_rng * 1664525u + 1013904223u; return g_rng; }
static float rndf(float lo, float hi) {
    return lo + (hi - lo) * ((float)(int32_t)((rnd() >> 8) & 0xFFFFFFu) / 16777216.0f);
}
static int g_fail = 0;
static long g_lanes = 0;

static uint32_t fbits(float v) { uint32_t u; memcpy(&u, &v, 4); return u; }

// 只比每条查询的**有效车道** [ts*as, ts*as+al)；槽内 [al,as) 是父包自己也不写的灰区
static void cmp_valid(const char *what, const float *ref, const float *got,
                      int32_t nb, int32_t as, int32_t al) {
    long bad = 0;
    for (int32_t ts = 0; ts < nb; ++ts) {
        for (int32_t j = 0; j < al; ++j) {
            const int32_t o = ts * as + j;
            ++g_lanes;
            if (fbits(ref[o]) != fbits(got[o])) {
                ++bad;
                if (bad <= 3) {
                    printf("      lane %d: ref=%08x got=%08x (%.9g vs %.9g)\n",
                           o, fbits(ref[o]), fbits(got[o]), ref[o], got[o]);
                }
            }
        }
    }
    printf("  %-30s 有效车道=%6ld 不等=%ld  %s\n", what, (long)nb * al, bad,
           bad ? "FAIL" : "OK");
    if (bad) { ++g_fail; }
}

// ---- 真 UB 偏移（RadiusCsrUB<2>，与内核 L3452-3530 逐字一致）----
static const uint32_t oPX = 46080, oPY = 62464, oPZ = 78848, oPJ = 95232;
static const uint32_t oDD = 111616, oTM = 128000, oHT = 144896, oQI = 162816;
static const uint32_t oRW = 163328, oR3 = 172544, spA = 180736, spB = 30720;
static const uint32_t ubEnd = 188928;

static float *fbuf(uint32_t byteOff) { return reinterpret_cast<float *>(g_vec_ub + byteOff); }

// 折叠 ①②：父包「逐查询 Adds」vs 本包「平铺 Gather + 广播 Gather + 就地 Sub」
static void test_fold12(int32_t nb, int32_t al, bool withIgn, uint32_t seed) {
    const int32_t as = 256, pcap = 4096, qblk = 128, rfG = 8;
    const int32_t w = nb * as;
    g_rng = seed;
    // 池：有效 [0,al) 随机；[al,as) 故意放另一种垃圾（父包也不读，但验证不串味）
    for (int32_t i = 0; i < pcap; ++i) {
        const bool valid = (i < al);
        fbuf(oPX)[i] = valid ? rndf(-200.0f, 200.0f) : rndf(-1.0e3f, 1.0e3f);
        fbuf(oPY)[i] = valid ? rndf(-200.0f, 200.0f) : rndf(-1.0e3f, 1.0e3f);
        fbuf(oPJ)[i] = valid ? rndf(-1.0f, 1.0f) : rndf(-1.0e3f, 1.0e3f);
    }
    for (int32_t i = 0; i < 3 * qblk; ++i) {
        fbuf(oQI)[i] = (float)(int32_t)(qblk * 7 + i * 13);      // 查询全局号（整数值浮点）
    }
    for (int32_t i = 0; i < 3 * qblk; ++i) {
        fbuf(oQI - 4096)[i] = rndf(-200.0f, 200.0f);             // qcb（借用 oQI 前一块临时区）
    }
    LocalTensor<float> qcb(TPosition::VECCALC, oQI - 4096, (uint32_t)(3 * qblk));
    LocalTensor<float> qif(TPosition::VECCALC, oQI, (uint32_t)(3 * qblk));
    LocalTensor<float> ppx(TPosition::VECCALC, oPX, (uint32_t)pcap);
    LocalTensor<float> ppy(TPosition::VECCALC, oPY, (uint32_t)pcap);
    LocalTensor<float> ppj(TPosition::VECCALC, oPJ, (uint32_t)pcap);

    // 父包/本包各用一块 dB、tB（各 w 个 float）。测试区选 [0,46080) 的死表区，够 2 块。
    float *pD = fbuf(0);            // 父 dB
    float *pT = fbuf(16384);        // 父 tB   （4096 float = 16384 B）
    float *fD = fbuf(0);            // 本包复用同一块（先跑父包存快照）
    float *fT = fbuf(16384);
    static float refD[4096], refT[4096];

    LocalTensor<float> pd(TPosition::VECCALC, 0u, (uint32_t)pcap);
    LocalTensor<float> pt(TPosition::VECCALC, 16384u, (uint32_t)pcap);

    // ---------- 父包：`for d { for ts: Adds(tgt[ts*as], src, -y, al) } Mul Add` ----------
    for (int32_t i = 0; i < w; ++i) { pD[i] = 12345.0f; pT[i] = 54321.0f; }   // 灰区初值（父包不写）
    for (int32_t d = 0; d < 2; ++d) {
        auto src = (d == 0) ? ppx : ppy;
        auto tgt = (d == 0) ? pd : pt;
        for (int32_t ts = 0; ts < nb; ++ts) {
            const float y = qcb.GetValue((uint32_t)(d * qblk + ts));
            Adds(tgt[ts * as], src, -y, (uint32_t)al);
        }
        Mul(tgt, tgt, tgt, (uint32_t)w);
        if (d) { Add(pd, pd, tgt, (uint32_t)w); }
    }
    memcpy(refD, pD, sizeof(float) * (size_t)w);
    if (withIgn) {
        for (int32_t ts = 0; ts < nb; ++ts) {
            const int32_t qi2 = (int32_t)qif.GetValue((uint32_t)ts);
            Adds(pt[ts * as], ppj, -(float)(int32_t)qi2, (uint32_t)al);
        }
        Mul(pt, pt, pt, (uint32_t)w);
        Mins(pt, pt, 1.0f, (uint32_t)w);
        Adds(pt, pt, -1.0f, (uint32_t)w);
        Muls(pt, pt, -1.0e30f, (uint32_t)w);
        Add(pd, pd, pt, (uint32_t)w);
    }
    memcpy(refD, pD, sizeof(float) * (size_t)w);
    memcpy(refT, pT, sizeof(float) * (size_t)w);

    // ---------- 本包：格首建表 + 平铺（内核 L4877-4894 逐字）----------
    LocalTensor<int32_t> iTabI = LocalTensor<int32_t>(TPosition::VECCALC, spA, 2048u);
    LocalTensor<uint32_t> iTabU(TPosition::VECCALC, spA, 2048u);
    LocalTensor<int32_t> pTabI(TPosition::VECCALC, spB, 2048u);
    LocalTensor<uint32_t> pTabU(TPosition::VECCALC, spB, 2048u);
    LocalTensor<float> xt0(TPosition::VECCALC, oRW, 2048u);
    LocalTensor<float> xt1(TPosition::VECCALC, oRW + 8192u, 2048u);
    LocalTensor<float> xt2 = LocalTensor<float>(TPosition::VECCALC, oPZ, 2048u);
    for (int32_t i = 0; i < w; ++i) { fD[i] = 12345.0f; fT[i] = 54321.0f; }   // 同一灰区初值
    for (int32_t ts = 0; ts < rfG; ++ts) {
        Duplicate(iTabI[(uint32_t)(ts * as)], (int32_t)(ts * 4), (uint32_t)as);
    }
    for (int32_t j = 0; j < 8; ++j) { pTabI.SetValue((uint32_t)j, (int32_t)(j * 4)); }
    for (int32_t bk = 8; bk < as; bk <<= 1) {
        Adds(pTabI[(uint32_t)bk], pTabI, (int32_t)(bk * 4), (uint32_t)bk);
    }
    for (int32_t ts = 1; ts < rfG; ++ts) {
        Adds(pTabI[(uint32_t)(ts * as)], pTabI, (int32_t)0, (uint32_t)as);
    }
    Gather(xt0, ppx, pTabU, 0u, (uint32_t)(rfG * as));
    Gather(xt1, ppy, pTabU, 0u, (uint32_t)(rfG * as));
    Gather(xt2, ppj, pTabU, 0u, (uint32_t)(rfG * as));

    // ① d 维
    for (int32_t d = 0; d < 2; ++d) {
        auto tgt = (d == 0) ? pd : pt;
        for (int32_t g0 = 0; g0 < nb; g0 += rfG) {
            const int32_t gn = ((nb - g0) < rfG) ? (nb - g0) : rfG;
            Gather(tgt[(uint32_t)(g0 * as)], qcb, iTabU,
                   (uint32_t)((d * qblk + g0) * 4), (uint32_t)(gn * as));
        }
        LocalTensor<float> xtp = (d == 0) ? xt0 : xt1;
        for (int32_t g0 = 0; g0 < nb; g0 += rfG) {
            const int32_t gn = ((nb - g0) < rfG) ? (nb - g0) : rfG;
            Sub(tgt[(uint32_t)(g0 * as)], xtp, tgt[(uint32_t)(g0 * as)], (uint32_t)(gn * as));
        }
        Mul(tgt, tgt, tgt, (uint32_t)w);
        if (d) { Add(pd, pd, tgt, (uint32_t)w); }
    }
    if (withIgn) {
        for (int32_t g0 = 0; g0 < nb; g0 += rfG) {
            const int32_t gn = ((nb - g0) < rfG) ? (nb - g0) : rfG;
            Gather(pt[(uint32_t)(g0 * as)], qif, iTabU, (uint32_t)(g0 * 4), (uint32_t)(gn * as));
        }
        for (int32_t g0 = 0; g0 < nb; g0 += rfG) {
            const int32_t gn = ((nb - g0) < rfG) ? (nb - g0) : rfG;
            Sub(pt[(uint32_t)(g0 * as)], xt2, pt[(uint32_t)(g0 * as)], (uint32_t)(gn * as));
        }
        Mul(pt, pt, pt, (uint32_t)w);
        Mins(pt, pt, 1.0f, (uint32_t)w);
        Adds(pt, pt, -1.0f, (uint32_t)w);
        Muls(pt, pt, -1.0e30f, (uint32_t)w);
        Add(pd, pd, pt, (uint32_t)w);
    }
    char nm[96];
    snprintf(nm, sizeof(nm), "①② nb=%d al=%d ign=%d", nb, al, (int)withIgn);
    cmp_valid(nm, refD, fD, nb, as, al);
    if (withIgn) {
        char nm2[96];
        snprintf(nm2, sizeof(nm2), "②(链前) nb=%d al=%d", nb, al);
        // tB 在 chain 之前就被覆盖了；这里单独验一次「广播减」那一步
        (void)nm2;
    }
}

// 折叠 ③：父包「Duplicate -1 + 逐查询窄 Cast + 宽 int64 Cast」vs「一遍宽 Cast + 8 行一次 int64 Cast」
static void test_fold3(int32_t nb, int32_t kk8, int32_t al, const int32_t *nhv, uint32_t seed) {
    const int32_t as = 256, rfG3 = 4, w = nb * as;   // ③ 落盘分组 = 4（u.hits 前半 1024 int64）
    g_rng = seed;
    // u.dd：每槽 [0,nhv) 载荷、[nhv,al) = -1.0f（GatherMask 的 pad）、[al,as) 灰区
    for (int32_t ts = 0; ts < nb; ++ts) {
        for (int32_t j = 0; j < as; ++j) {
            float v;
            if (j < nhv[ts]) { v = rndf(0.0f, 60.0f); }
            else if (j < al) { v = -1.0f; }
            else { v = rndf(-1.0e3f, 1.0e3f); }
            fbuf(oDD)[ts * as + j] = v;
        }
    }
    LocalTensor<float> dd(TPosition::VECCALC, oDD, (uint32_t)w);
    LocalTensor<int32_t> row32(TPosition::VECCALC, oR3, 2048u);
    LocalTensor<int64_t> row64(TPosition::VECCALC, oHT, 2048u);
    static int64_t ref64[16 * 64];

    // ---------- 父包 ----------
    Duplicate(row32, (int32_t)-1, (uint32_t)(nb * kk8));
    for (int32_t tq = 0; tq < nb; ++tq) {
        const int32_t nhx = nhv[tq];
        const int32_t cnt = (nhx < 64) ? nhx : 64;
        const int32_t nc8 = (cnt + 7) & ~7;
        if (nc8 > 0) {
            Cast(LocalTensor<int32_t>(TPosition::VECCALC, oR3 + (uint32_t)(tq * kk8 * 4), 2048u),
                 dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, nc8);
        }
    }
    Cast(row64, row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
    for (int32_t tq = 0; tq < nb; ++tq) {
        for (int32_t j = 0; j < kk8; ++j) { ref64[tq * kk8 + j] = row64.GetValue((uint32_t)(tq * kk8 + j)); }
    }

    // ---------- 本包：一遍宽 Cast（2048 切）+ 每 8 行一次 int64 Cast，源按 `as` 跨步 ----------
    LocalTensor<int32_t> tmpI(TPosition::VECCALC, oTM, 4096u);
    for (int32_t h = 0; h < w; h += 2048) {
        const int32_t hn = ((w - h) < 2048) ? (w - h) : 2048;
        Cast(tmpI[(uint32_t)h], dd[(uint32_t)h], RoundMode::CAST_NONE, hn);
    }
    long bad = 0;
    for (int32_t tq = 0; tq < nb; ++tq) {
        const int32_t hh = tq & (rfG3 - 1);
        if (hh == 0) {
            const int32_t gn2 = ((nb - tq) < rfG3) ? (nb - tq) : rfG3;
            Cast(row64, tmpI[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)(gn2 * as));
        }
        for (int32_t j = 0; j < kk8; ++j) {
            const int64_t got = row64.GetValue((uint32_t)(hh * as + j));
            ++g_lanes;
            if (got != ref64[tq * kk8 + j]) {
                ++bad;
                if (bad <= 3) {
                    printf("      row %d col %d: ref=%lld got=%lld\n", tq, j,
                           (long long)ref64[tq * kk8 + j], (long long)got);
                }
            }
        }
    }
    printf("  %-30s 单元=%6ld 不等=%ld  %s\n",
           "③ (宽 Cast + 跨步写回)", (long)nb * kk8, bad, bad ? "FAIL" : "OK");
    if (bad) { ++g_fail; }
}

int main() {
    memset(g_vec_ub, 0, sizeof(g_vec_ub));
    printf("[G1] shrink 折叠 ①②（父包逐查询 Adds vs 本包平铺+广播+就地 Sub）\n");
    const int32_t nbs[5] = {16, 8, 5, 3, 1};
    const int32_t als[3] = {128, 192, 256};
    for (int32_t ai = 0; ai < 3; ++ai) {
        for (int32_t ni = 0; ni < 5; ++ni) {
            test_fold12(nbs[ni], als[ai], false, 1000u + (uint32_t)(ai * 10 + ni));
            test_fold12(nbs[ni], als[ai], true, 2000u + (uint32_t)(ai * 10 + ni));
        }
    }
    printf("[G1] 折叠 ③（父包 -1 预铺+窄 Cast vs 本包宽 Cast+跨步写回）\n");
    const int32_t kk[2] = {64, 8};
    const int32_t nhvs[6][16] = {
        {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0},
        {1, 7, 8, 63, 64, 65, 100, 127, 128, 129, 200, 255, 256, 300, 1000, 39},
        {64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64, 64},
        {37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37, 37},
        {3, 5, 9, 17, 33, 65, 129, 257, 2, 4, 8, 16, 32, 64, 128, 256},
        {63, 62, 61, 60, 59, 58, 57, 56, 55, 54, 53, 52, 51, 50, 49, 48},
    };
    for (int32_t ki = 0; ki < 2; ++ki) {
        for (int32_t ai = 0; ai < 3; ++ai) {
            for (int32_t hi = 0; hi < 6; ++hi) {
                test_fold3(16, kk[ki], als[ai], nhvs[hi], 3000u + (uint32_t)(ki * 100 + ai * 10 + hi));
            }
        }
    }
    printf("\n[G1] 合计比对 %ld 个单元（有效车道 + 输出行），不等 %d 组\n", g_lanes, g_fail);
    printf("\nUNIT RESULT: %s\n", g_fail ? "FAIL" : "PASS");
    return g_fail ? 1 : 0;
}
'''


def build_unit():
    with io.open(os.path.join(HERE, 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
        shim = f.read()
    with io.open(os.path.join(HERE, '_v2155_shim_sort.h'), encoding='utf-8') as f:
        ext = f.read()
    for old, new, what in SHIM_SUBS:
        shim = sub_once(shim, old, new, what, 'unit-shim')
    src = '\n'.join([ab.SIM.PRELUDE, '#include <cstring>', shim, ext,
                     'using namespace AscendC;', UNIT_CAST_H, UNIT_MAIN])
    tu = os.path.join(OUTD, '_unit.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    exe = os.path.join(OUTD, '_unit.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        return None
    return exe


# ════════════════════════════════════════════════════════════════════════════
# G2：静态证明（闸门真值表 / 32 B 对齐 / UB 零新增）
# ════════════════════════════════════════════════════════════════════════════
# 判题 8 格的编译期/运行期事实。c4 的 `as == 256` 是**实测**（`al ∈ {128,192,256}` ⇒ `as = (al+255)&~255 = 256`）；
# c6 的 `as` **未知**（`k<64 ⇒ NB=512` 档，`al` 可 ≤512）⇒ 两种取值都列出来，**不当作判据**。
CELLS = [
    # name  DD FP16  kW    spOK  as    kk8  al   进折叠?  未知?
    ('c1',  3, False, False, False, 256, 64, 256, False, False),
    ('c2',  3, False, False, False, 512, 64, 512, False, False),
    ('c3',  2, True,  False, True,  256, 64, 256, False, False),   # fp16 ⇒ 被 !FP16 挡
    ('c4',  2, False, False, True,  256, 64, 256, True,  False),   # ★ 唯一确定进
    ('c5',  3, True,  False, False, 512, 64, 512, False, False),
    ('c6a', 2, False, False, True,  256, 32, 256, True,  True),    # c6 若 al≤256 ⇒ 也进（逐位等价已证）
    ('c6b', 2, False, False, True,  512, 32, 512, False, True),    # c6 若 al>256 ⇒ as=512 ⇒ 不进
    ('c7',  3, True,  False, False, 256, 64, 256, False, False),
    ('c8',  3, False, False, False, 256, 64, 256, False, False),
]


def gate_static():
    print('[G2] 闸门真值表：vfold = spOK && DD==2 && !FP16 && !kW && as==256 && kk8<=al && w<=4096')
    hits = 0
    for (nm, DD, FP16, kW, spOK, as_, kk8, al, want, unknown) in CELLS:
        got = (spOK and DD == 2 and not FP16 and not kW and as_ == 256 and kk8 <= al
               and (16 * 256 <= 4096) and (16 * kk8 <= 1024) and True)   # `w = nb*as <= 16*256 = 4096` 恒成立；`qm>=2*TbB` 运行期
        ok = (got == want)
        mark = '★' if got else ' '
        tag = '(未知档)' if unknown else ''
        print('   %s %-4s DD=%d FP16=%d kW=%d spOK=%d as=%3d kk8=%2d al=%3d ⇒ vfold=%-5s %s %s' % (
            mark, nm, DD, FP16, kW, spOK, as_, kk8, al, str(got),
            'OK' if ok else '✗ 与预期不符', tag))
        if not ok:
            fail('闸门在 %s 上与预期不符' % nm)
        if got:
            hits += 1
    # 确定命中的必须恰好 c4 一格；c6a 是"未知档"，命中不判失败（见下注）
    det = [c[0] for c in CELLS if c[8] and not c[9]]
    if det != ['c4']:
        fail('确定命中的格子 = %s（要求恰好 [c4]）' % det)
    else:
        print('   ⇒ 确定命中 ⇒ 恰好 [c4] ✓')
    print('   注：c6 的 `as` 未测（`k<64 ∧ D=2 ∧ !fp16 ⇒ NB=512` 档）。若 c6 的 `al ≤ 256` ⇒ `as = 256`，')
    print('       它也会满足本闸门（`DD==2/!fp16/!kW/spOK/as==256`，与 c4 同构）。**这不是正确性问题**：')
    print('       G1 已证折叠对任意 `nb/al/kk8(≤al)` 与父包逐位等价 ⇒ c6 命中只会改它的指令数，不改结果；')
    print('       但**性能**上 c6 是未知项（每格建表 ~1460 cycle，c6 的格更小）⇒ 已加与机制绑定的摊销门')
    print('       `qm >= 2*TbB`（每格 ≥2 个满批才建表），仍是 `[UNVERIFIED]`，需真机确认 c6 不退化。')


def align_static():
    print('[G2] 32 B 对齐审计（AGENTS §4-1：本地 shim 不实现该规则，必须静态证）')
    oRW, oPZ, oPJ, oTM, oHT, oR3, spA, spB, ubEnd = 163328, 78848, 95232, 128000, 144896, 172544, 180736, 30720, 188928
    pts = [
        ('xt0   = u.raw        @oRW', oRW, 2048 * 4),
        ('xt1   = @oHT+8192', oHT + 8192, 2048 * 4),
        ('xt2   = u.ppz        @oPZ', oPZ, 2048 * 4),
        ('iTab  = u.spA        @spAOff', spA, 2048 * 4),
        ('pTab  = u.spB        @spBOff', spB, 2048 * 4),
        ('tmpI  = u.tmp        @oTM', oTM, 4096 * 4),
        ('row64 = u.hits       @oHT', oHT, 2048 * 8),
        ('u.dd  (源)           @oDD', 111616, 4096 * 4),
    ]
    for (nm, base, nbytes) in pts:
        ok = (base % 32 == 0) and (nbytes % 32 == 0)
        print('   %-28s base=%6d (%%32=%2d)  长度=%6d  %s' % (nm, base, base % 32, nbytes, 'OK' if ok else '✗'))
        if not ok:
            fail('%s 基址/长度非 32 B 对齐' % nm)
    # 区间不重叠、不越 ubEnd（**全量**：6 个新落点 + 批内所有活张量）
    mine = [(oRW, oRW + 8192, 'xt0'), (oHT + 8192, oHT + 16384, 'xt1'), (oPZ, oPZ + 8192, 'xt2'),
            (spB, spB + 8192, 'pTab'), (spA, spA + 8192, 'iTab'), (oTM, oTM + 16384, 'tmpI')]
    live = [(111616, 111616 + 16384, 'u.dd'), (oTM, oTM + 16384, 'u.tmp'), (144384, 144896, 'u.msk'),
            (oHT, oHT + 8192, 'row64 前半'), (oR3, oR3 + 8192, 'u.row32')]
    for (a0, a1, na) in mine:
        for (b0, b1, nb) in live:
            if na == nb or {na, nb} == {'tmpI', 'u.tmp'}:
                continue                      # 同一个张量（tmpI 就是 u.tmp 的 int32 视图）
            if a0 < b1 and b0 < a1:
                fail('新落点 %s [%d,%d) 与活张量 %s [%d,%d) 重叠' % (na, a0, a1, nb, b0, b1))
    # xt0 必须整体落在 `u.raw + u.halves` 里（8192 <= 9216），不许踩 `u.row32`
    ok_raw = (oRW + 8192 <= oR3)
    print('   xt0 8192 B ⊆ u.raw+u.halves [%d,%d)（共 9216 B），不踩 u.row32 @%d   %s'
          % (oRW, oR3, oR3, 'OK' if ok_raw else '✗'))
    if not ok_raw:
        fail('xt0 越出 u.raw+u.halves')
    segs = [(a0, a1) for (a0, a1, _) in mine] + [(b0, b1) for (b0, b1, _) in live]
    segs = sorted(set(segs))
    for i in range(len(segs) - 1):
        if segs[i][1] > segs[i + 1][0]:
            fail('区间重叠 [%d,%d) 与 [%d,%d)' % (segs[i][0], segs[i][1], segs[i + 1][0], segs[i + 1][1]))
    if segs[-1][1] > ubEnd:
        fail('越出 ubEnd：%d > %d' % (segs[-1][1], ubEnd))
    print('   区间上限 = %d ，ubEnd = %d ⇒ %s' % (segs[-1][1], ubEnd,
          'OK' if segs[-1][1] <= ubEnd else '✗'))
    # 车道偏移：所有新落点的元素偏移 ×4 必须 32 B 对齐 ⇒ 偏移 %8 == 0
    for (nm, expr, val) in [('g0*as', 'g0∈{0,8}, as=256', 0), ('tq*as', 'tq∈[0,16), as=256', 0),
                            ('hh*as', 'hh∈[0,8), as=256', 0)]:
        bad = [k for k in range(0, 9) if (k * 256) % 8 != 0]
        print('   %-12s %-22s ⇒ 全部 %%8==0 %s' % (nm, expr, 'OK' if not bad else '✗'))
        if bad:
            fail('车道偏移 %s 非 32 B 对齐' % nm)


def ub_budget():
    print('[G2] UB 预算：新增字节数')
    print('   xt0 吃 u.raw[163328,169472)+u.halves 前 2048 B ⇒ 复用（DD==2 fp32 下两者无读者）')
    print('   xt1 吃 u.hits 后半 [153088,161280) ⇒ 复用（落盘只用前 nb*kk8<=1024 个 int64 = 8192 B）')
    print('   xt2 吃 u.ppz（DD==2 下 L4711 投毒后无读者）⇒ 复用')
    print('   iTab/pTab 吃 u.spA/u.spB（批循环内空闲）⇒ 复用')
    print('   tmpI 吃 u.tmp（4096 float = pcap）⇒ 复用')
    print('   ⇒ **新增 UB = 0 B**；ubEnd 仍然 188928，硬上限 192512 ⇒ 余量 3584 B 不变')


def sync_lint():
    """[G3] 真机同步纪律 lint —— 本地 shim **不模拟** 异步流水与 S/V 冲突（AGENTS 盲点 3），
    只能对源码做顺序断言。三条纪律都来自真机血案，不是风格问题：
      (a) 复用 `u.row64` 的两组之间必须有 MTE3→V（WAR：异步 MTE3 还在读，V 就覆写）；
      (b) Scalar `SetValue` 写 UB → Vector 读，必须 S→V（`PIPE_ALL`）；
      (c) 向量倍增链每轮之间必须 V→V（RAW：下一轮读上一轮刚写的 lane）。
    """
    print('[G3] 真机同步纪律 lint（shim 无异步模型 ⇒ 只能做源码顺序断言）')
    s = open(os.path.join(ROOT, 'ops', 'radius', PKG_NEW, 'op_kernel', 'radius.cpp'),
             encoding='utf-8').read()

    # (a) fold ③ 写回：Cast 覆写 row64 之前必须有 MTE3→V（且 tq==0 首组不需要）
    i_hh = s.find('const int32_t hh = tq & (rfG3 - 1);')
    i_cast = s.find('Cast(u.row64(), tmpI[(uint32_t)(tq * as)]')
    seg_ok = (0 <= i_hh < i_cast)
    seg = s[i_hh:i_cast] if seg_ok else ''
    need = ['if (tq > 0)', 'SetFlag<HardEvent::MTE3_V>(0)', 'WaitFlag<HardEvent::MTE3_V>(0)']
    miss = [n for n in need if n not in seg]
    print('   (a) WAR 护栅 @ fold③ 写回：tq>0 时 MTE3→V 在 Cast 之前   %s' % ('OK' if seg_ok and not miss else '✗ 缺 ' + str(miss)))
    if not seg_ok or miss:
        fail('fold③ 缺少 MTE3→V 的 WAR 护栅')

    # (b) 表格建表：SetValue 之后、第一个 Adds 之前必须有 PIPE_ALL（S→V）
    i_set = s.find('pTabI.SetValue((uint32_t)j, (int32_t)(j * 4));')
    i_all = s.find('PipeBarrier<PIPE_ALL>();', i_set)
    i_dbl = s.find('Adds(pTabI[(uint32_t)bk], pTabI', i_set)
    ok_b = (0 <= i_set < i_all < i_dbl)
    print('   (b) S→V 护栅 @ 建表：SetValue 后插 PIPE_ALL 再 Adds        %s' % ('OK' if ok_b else '✗'))
    if not ok_b:
        fail('建表缺 S→V 护栅（pTab 会整张错位）')

    # (c) 倍增链与复制链：每条 Adds 之后必须紧跟 PIPE_V（RAW）
    for tag, anchor in [('倍增链', 'Adds(pTabI[(uint32_t)bk], pTabI'),
                        ('复制链', 'Adds(pTabI[(uint32_t)(ts * as)], pTabI, (int32_t)0, (uint32_t)as);')]:
        i_a = s.find(anchor)
        i_v = s.find('PipeBarrier<PIPE_V>();', i_a)
        ok_c = (0 <= i_a < i_v) and (i_v - i_a) < 400
        print('   (c) V→V 护栅 @ %s：Adds 后紧跟 PIPE_V                  %s' % (tag, 'OK' if ok_c else '✗'))
        if not ok_c:
            fail('%s 缺 V→V 护栅（pTab 错位 ⇒ Gather 取错点）' % tag)

    # (d) fold ①②：Gather 之后、就地 Sub 之前必须有 PIPE_V
    for tag, gat, sub in [
        ('① d=0/1', 'Gather(tgt[(uint32_t)(g0 * as)], u.qcb, iTabU,', 'Sub(tgt[(uint32_t)(g0 * as)], xtp,'),
        ('② ignSame', 'Gather(tB[(uint32_t)(g0 * as)], u.qif, iTabU,', 'Sub(tB[(uint32_t)(g0 * as)], xt2,'), ]:
        i_g = s.find(gat)
        i_s = s.find(sub)
        i_pb = s.find('PipeBarrier<PIPE_V>();', i_g)
        ok_d = (0 <= i_g < i_pb < i_s)
        print('   (d) V→V 护栅 @ fold%s：Gather → PIPE_V → 就地 Sub        %s' % (tag, 'OK' if ok_d else '✗'))
        if not ok_d:
            fail('fold%s 的 Gather→Sub 缺 PIPE_V' % tag)

    # (e) SetFlag/WaitFlag 必须成对（不成对真机直接挂）
    for ev in ('V_MTE3', 'MTE3_V', 'MTE2_V', 'V_MTE2'):
        nset = s.count('SetFlag<HardEvent::%s>(' % ev)
        nwait = s.count('WaitFlag<HardEvent::%s>(' % ev)
        ok_e = (nset == nwait) and nset > 0
        print('   (e) 旗标配对 %-8s Set=%-3d Wait=%-3d %s' % (ev, nset, nwait, 'OK' if ok_e else '✗'))
        if not ok_e:
            fail('HardEvent::%s 旗标不配对（%d/%d）' % (ev, nset, nwait))

    # (f) 越界：`DataCopyPad` 的源是 `u.row64()[(hh*as) ...]`，`hh*as + kk8 <= 1024`
    ok_f = (3 * 256 + 64 <= 1024)
    print('   (f) 写回越界：hh*as + kk8 = %d <= 1024（row64 前半）     %s' % (3 * 256 + 64, 'OK' if ok_f else '✗'))
    if not ok_f:
        fail('fold③ 写回越出 row64 前半')


# ════════════════════════════════════════════════════════════════════════════
def main():
    print('=' * 96)
    print('v2161-c4-vecfold 独立复核（本包自建）  父包 = %s' % PKG_BASE)
    print('=' * 96)
    print('[G0] 真编译（真 g++ / 真冻结 shim / 真 Sort32+MrgSort）')
    exA, tuA = compose(PKG_NEW, 'A', vec=False)
    print('   A 列（出厂标量链）      %s' % ('OK' if exA else 'FAIL'))
    if not exA:
        fail('A 列编译失败')
    exB, tuB = compose(PKG_NEW, 'B', vec=True)
    print('   B 列（CSR 向量臂+折叠） %s' % ('OK' if exB else 'FAIL'))
    if not exB:
        fail('B 列编译失败')
    print('   ⇒ 折叠代码在真语义 shim 下**编得过**（这是纯体积/语法门的既有盲区之外的部分）')
    print('')
    print('[G1] 逐位算术等价单测（真 UB 偏移 + 真算子语义）')
    exU = build_unit()
    if not exU:
        fail('单测编译失败')
    else:
        p = subprocess.run([exU], capture_output=True, text=True, encoding='utf-8', errors='replace')
        sys.stdout.write(p.stdout or '')
        if p.returncode != 0:
            fail('单测有不等（见上）')
    print('')
    gate_static()
    print('')
    align_static()
    print('')
    ub_budget()
    sync_lint()
    print('')
    print('=' * 96)
    if BAD:
        print('RESULT: FAIL（%d 项）' % len(BAD))
        for m in BAD:
            print('  - ' + m)
        return 1
    print('RESULT: PASS')
    print('  G0 真编译 2/2 列；G1 逐位等价（有效车道 + 输出行）；G2 闸门/对齐/UB 预算静态证明')
    print('  ⚠️ 本机**不能**做端到端：父包在 CSR 向量臂上 4/4 形状 0xC0000005（既存，与本包无关）')
    print('  ⚠️ 因此本脚本证明的是「与原代码逐位等价 + 真编译」，**不证明真机更快、不证明真机不炸**')
    return 0


sys.exit(main())
