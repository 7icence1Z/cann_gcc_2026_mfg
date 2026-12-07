# -*- coding: utf-8 -*-
# =====================================================================
# [v1841-c6bin4] 全指令 32 B 对齐陷阱门（**新建脚本**）
#
# 为什么需要它：`build/v1840_align.py` 只给 `GatherMask` / `Gather` 的 **dst** 加了对齐断言，
#   结果 v1840 在判题机 c6 首发就 `Runtime Error`（`ACL error 507015` = UB 向量指令地址
#   不是 32 B 对齐 / 越界），而本地六道门全绿。本脚本把覆盖面补齐到**全部向量指令 ×
#   全部 `LocalTensor` 操作数**，并且：
#     ① 任何 `LocalTensor` 操作数的 UB 字节偏移都必须 `% 32 == 0`（`Gather` 的
#        `srcBaseAddr` 例外，只需 4 B —— 依据是本包父包 v1791 8/8 Pass 的
#        `Gather(c1, raw, idx, 4u, ...)`，见 op_kernel/radius.cpp L1992）；
#     ② 每次**写**都查 32 B 粒度上界（`round_up8(count)`）不越 192 KB，也不越张量子界；
#     ③ `TRAP_JUNK=1` 时把 `[count, round_up8(count))` 填 0.0f —— 真机的 32 B 写粒度
#        会把这一段写脏，本地桩不会 ⇒ 只有填脏才能证明"我们不读这一段"；
#     ④ `DataCopy` 的 **GM 源地址**也必须 `% 32 == 0`（判题机 `qs0 = m·bid/bn` 不保证
#        是 4 的倍数，`qb·DD·4` 就不是 32 B 的倍数）。GM 基址由驱动注册后按"相对基址的
#        字节偏移"判，而不是绝对地址 —— 宿主 malloc 的对齐不是真机口径。
#
# 三件事：
#   A. **先证明这个门能抓到 v1840 的三个必死点**（否则"v1841 零 TRAP"是零证据：
#      AGENTS §8.5「先问一句那条分支到底跑没跑」）：
#        A1 全开（`TRAP_MSK=0x7F`）⇒ 必须 TRAP 在 `Adds.dst`，偏移 **4 B**（倍长从 L=1 起）；
#        A2 掩掉 `Adds` 族（`TRAP_MSK=0x7E`）⇒ 必须 TRAP 在 `Duplicate.dst`，偏移 **16388 B**
#           （= 4·4097，n % 8 != 0 ⇒ 基址 4 B 对齐但不是 32 B）；
#   B. v1841 在 n = 256 / 1025 / 4097 / 4608 / 5000 / 6144 / 7500 / 8191 / 8192 上
#      `TRAP_MSK=0x7F + TRAP_JUNK=1` **零 TRAP**，且输出与父包 v1791（无陷阱列）**逐字节相同**；
#   C. 判题拓扑 `bn=40` 每核 `ok=1` 且 `Σnq == m`（AGENTS ⑳：五道门全跑 bn=1，对
#      「每核工作量 / 分区 / 核数」零覆盖 ⇒ 必须另跑一遍）。
#
# 用法：python -X utf8 -B build/v1841_full_trap.py
#   日志写 build/v1841_c6bin4/trap_v1841.log（UTF-8 + LF）；退出码 0 = 全绿。
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
SIM, GXX = AB.SIM, AB.GXX
SHIM, DRV = AB.SHIM, AB.DRV

OUTD = os.path.join(HERE, 'v1841_c6bin4')
LOG = []
LOGIN = os.path.join(HERE, 'v1841_c6bin4', '_case_in.txt')

V1791 = os.path.join(ROOT, 'ops', 'radius', 'v1791-small-direct-gm')
V1840 = os.path.join(ROOT, 'ops', 'radius', 'v1840-c6bin3')
V1841 = os.path.join(ROOT, 'ops', 'radius', 'v1841-c6bin4')


def log(s=''):
    print(s)
    LOG.append(s)


# =====================================================================
# 陷阱前置代码：插在 `using namespace AscendC;` 之后、core 之前
# =====================================================================
TRAP = r'''
// ===== [v1841_full_trap] 全指令 32 B 对齐陷阱 =====
#ifndef TRAP_MSK
#define TRAP_MSK 0x7F
#endif
#ifndef TRAP_JUNK
#define TRAP_JUNK 1
#endif
#define TRAP_B_ADD 0x01   // Adds / Muls / Maxs / Mins
#define TRAP_B_BIN 0x02   // Add / Mul / Sub
#define TRAP_B_DUP 0x04   // Duplicate
#define TRAP_B_CMP 0x08   // CompareScalar
#define TRAP_B_GAT 0x10   // Gather
#define TRAP_B_GMK 0x20   // GatherMask
#define TRAP_B_DC  0x40   // DataCopy

namespace TrapGM {          // GM 基址登记表（驱动在进 kernel 前登记 a.x / a.y）
static const void *g_base[64];
static int g_nb = 0;
inline void Reg(const void *p) {
    for (int i = 0; i < g_nb; ++i) { if (g_base[i] == p) { return; } }
    if (g_nb < 64) { g_base[g_nb++] = p; }
}
inline const void *Find(const void *p) {
    const void *b = 0;
    for (int i = 0; i < g_nb; ++i) {
        if (g_base[i] <= p && (b == 0 || g_base[i] > b)) { b = g_base[i]; }
    }
    return b;
}
}  // namespace TrapGM

namespace TrapN {
static const uintptr_t UB0 = (uintptr_t)g_vec_ub;
static const uintptr_t UBN = (uintptr_t)(g_vec_ub + 192u * 1024u);

inline void Fail(const char *tag, long long a, long long b, long long c) {
    printf("TRAP %s %lld %lld %lld\n", tag, a, b, c);
    fflush(stdout);
    fprintf(stderr, "TRAP %s %lld %lld %lld\n", tag, a, b, c);
    fflush(stderr);
    exit(3);
}

template <typename T>
inline long long Off(const LocalTensor<T> &t) { return (long long)((uintptr_t)t.p - UB0); }

// 基址：必须在 UB 内，且字节偏移 % 32 == 0
template <typename T>
inline void ChkBase(const LocalTensor<T> &t, const char *tag) {
    const uintptr_t p = (uintptr_t)t.p;
    if (p < UB0 || p >= UBN) { Fail(tag, (long long)(p - UB0), 0, 9); }
    if (((p - UB0) % 32u) != 0u) { Fail(tag, (long long)(p - UB0), 0, 0); }
}

// 写：基址 32 B 对齐 + 32 B 粒度上界（round_up8）既不越 192 KB 也不越张量子界
template <typename T>
inline void ChkWrite(const LocalTensor<T> &t, uint32_t count, const char *tag) {
    ChkBase(t, tag);
    const uintptr_t p = (uintptr_t)t.p;
    const uint64_t need = (uint64_t)(((count + 7u) & ~7u)) * (uint64_t)sizeof(T);
    if (p + need > UBN) { Fail(tag, (long long)(p - UB0), (long long)count, 1); }
    if (need > (uint64_t)t.len * (uint64_t)sizeof(T)) {
        Fail(tag, (long long)(p - UB0), (long long)count, 2);
    }
}

// 读：基址 32 B 对齐 + 精确长度不越张量子界（读没有粒度问题）
template <typename T>
inline void ChkRead(const LocalTensor<T> &t, uint32_t count, const char *tag) {
    ChkBase(t, tag);
    if ((uint64_t)count * (uint64_t)sizeof(T) > (uint64_t)t.len * (uint64_t)sizeof(T)) {
        Fail(tag, Off(t), (long long)count, 3);
    }
}

// 真机 32 B 写粒度：`[count, round_up8(count))` 是脏的
template <typename T>
inline void Junk(LocalTensor<T> t, uint32_t count) {
#if TRAP_JUNK
    const uint32_t ru = (count + 7u) & ~7u;
    for (uint32_t i = count; i < ru; ++i) { memset((void *)&t.p[i], 0, sizeof(T)); }
#else
    (void)t;
    (void)count;
#endif
}
}  // namespace TrapN

template <typename T>
inline void TrapAdds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    if (TRAP_MSK & TRAP_B_ADD) {
        TrapN::ChkWrite(dst, count, "Adds.dst");
        TrapN::ChkRead(src, count, "Adds.src");
    }
    (Adds)(dst, src, s, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapMuls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    if (TRAP_MSK & TRAP_B_ADD) {
        TrapN::ChkWrite(dst, count, "Muls.dst");
        TrapN::ChkRead(src, count, "Muls.src");
    }
    (Muls)(dst, src, s, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapMaxs(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    if (TRAP_MSK & TRAP_B_ADD) {
        TrapN::ChkWrite(dst, count, "Maxs.dst");
        TrapN::ChkRead(src, count, "Maxs.src");
    }
    (Maxs)(dst, src, s, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapMins(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    if (TRAP_MSK & TRAP_B_ADD) {
        TrapN::ChkWrite(dst, count, "Mins.dst");
        TrapN::ChkRead(src, count, "Mins.src");
    }
    (Mins)(dst, src, s, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapAdd(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                    uint32_t count) {
    if (TRAP_MSK & TRAP_B_BIN) {
        TrapN::ChkWrite(dst, count, "Add.dst");
        TrapN::ChkRead(a, count, "Add.a");
        TrapN::ChkRead(b, count, "Add.b");
    }
    (Add)(dst, a, b, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapMul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                    uint32_t count) {
    if (TRAP_MSK & TRAP_B_BIN) {
        TrapN::ChkWrite(dst, count, "Mul.dst");
        TrapN::ChkRead(a, count, "Mul.a");
        TrapN::ChkRead(b, count, "Mul.b");
    }
    (Mul)(dst, a, b, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapSub(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                    uint32_t count) {
    if (TRAP_MSK & TRAP_B_BIN) {
        TrapN::ChkWrite(dst, count, "Sub.dst");
        TrapN::ChkRead(a, count, "Sub.a");
        TrapN::ChkRead(b, count, "Sub.b");
    }
    (Sub)(dst, a, b, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapDuplicate(LocalTensor<T> dst, T v, uint32_t count) {
    if (TRAP_MSK & TRAP_B_DUP) { TrapN::ChkWrite(dst, count, "Duplicate.dst"); }
    (Duplicate)(dst, v, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapCompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<T> &src, T scalar,
                              CMPMODE m, uint32_t calCount) {
    if (TRAP_MSK & TRAP_B_CMP) {
        TrapN::ChkBase(dst, "CompareScalar.dst");
        const uint64_t nb = (uint64_t)(((calCount + 31u) / 32u) * 4u);   // 掩码字节数
        const uint64_t need = (nb + 31u) & ~(uint64_t)31u;               // 32 B 块粒度
        if ((uint64_t)((uintptr_t)dst.p - TrapN::UB0) + need > (uint64_t)(192u * 1024u)) {
            TrapN::Fail("CompareScalar.dst", TrapN::Off(dst), (long long)calCount, 1);
        }
        if (need > (uint64_t)dst.len) {
            TrapN::Fail("CompareScalar.dst", TrapN::Off(dst), (long long)calCount, 2);
        }
        TrapN::ChkRead(src, calCount, "CompareScalar.src");
    }
    (CompareScalar)(dst, src, scalar, m, calCount);
}
template <typename T>
inline void TrapGather(LocalTensor<T> dst, const LocalTensor<T> &src,
                       const LocalTensor<uint32_t> &so, uint32_t base, uint32_t count) {
    if (TRAP_MSK & TRAP_B_GAT) {
        TrapN::ChkWrite(dst, count, "Gather.dst");
        TrapN::ChkBase(src, "Gather.src");
        if ((base % 4u) != 0u) { TrapN::Fail("Gather.base4", (long long)base, 0, 0); }
        const uint64_t slen = (uint64_t)src.len * (uint64_t)sizeof(T);
        for (uint32_t i = 0; i < count; ++i) {
            const uint64_t bo = (uint64_t)base + (uint64_t)so.p[i];
            if ((bo % 4u) != 0u) { TrapN::Fail("Gather.so4", (long long)i, (long long)bo, 0); }
            if (bo + (uint64_t)sizeof(T) > slen) {
                TrapN::Fail("Gather.srcoob", (long long)i, (long long)bo, (long long)slen);
            }
        }
    }
    (Gather)(dst, src, so, base, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapGatherMask(LocalTensor<T> dst, const LocalTensor<T> &src,
                           const LocalTensor<uint32_t> &mask, bool srcMode, uint32_t calCount,
                           GatherMaskParams prm, uint64_t &sel) {
    if (TRAP_MSK & TRAP_B_GMK) {
        TrapN::ChkBase(dst, "GatherMask.dst");
        TrapN::ChkRead(src, calCount, "GatherMask.src");
        TrapN::ChkBase(mask, "GatherMask.mask");
    }
    (GatherMask)(dst, src, mask, srcMode, calCount, prm, sel);
    if (TRAP_MSK & TRAP_B_GMK) {
        if (sel > (uint64_t)calCount) { TrapN::Fail("GatherMask.sel", (long long)sel, (long long)calCount, 0); }
        TrapN::ChkWrite(dst, (uint32_t)sel, "GatherMask.dstw");
    }
    TrapN::Junk(dst, (uint32_t)sel);
}
template <typename T>
inline void TrapDataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {
    if (TRAP_MSK & TRAP_B_DC) {
        TrapN::ChkWrite(dst, count, "DC.dst");
        const void *b = TrapGM::Find((const void *)src.p);
        if (b == 0) { TrapN::Fail("DC.gmbase", (long long)(uintptr_t)src.p, 0, 0); }
        // ⚠️ `uintptr_t` 相减**已经是字节数**，不许再乘 `sizeof(T)`（乘了等于把判据放宽 4 倍：
        //   v1840 的 `gy[(qb*DD)]` 在 qb=390 时真值 3120 B（%32 == 16），乘 4 后变 12480（%32 == 0）
        //   ⇒ 陷阱静默失效。这道自证就是用来抓这种"判据写松了"的，别删。）
        const uint64_t off = (uint64_t)((uintptr_t)src.p - (uintptr_t)b);
        if ((off % 32u) != 0u) { TrapN::Fail("DC.gm", (long long)off, (long long)count, 0); }
    }
    (DataCopy)(dst, src, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapDataCopy(LocalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    if (TRAP_MSK & TRAP_B_DC) {
        TrapN::ChkWrite(dst, count, "DC.dst");
        TrapN::ChkRead(src, count, "DC.src");
    }
    (DataCopy)(dst, src, count);
    TrapN::Junk(dst, count);
}
template <typename T>
inline void TrapDataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    if (TRAP_MSK & TRAP_B_DC) { TrapN::ChkRead(src, count, "DC.srcw"); }
    (DataCopy)(dst, src, count);
}

#define Adds(...)          TrapAdds(__VA_ARGS__)
#define Muls(...)          TrapMuls(__VA_ARGS__)
#define Maxs(...)          TrapMaxs(__VA_ARGS__)
#define Mins(...)          TrapMins(__VA_ARGS__)
#define Add(...)           TrapAdd(__VA_ARGS__)
#define Mul(...)           TrapMul(__VA_ARGS__)
#define Sub(...)           TrapSub(__VA_ARGS__)
#define Duplicate(...)     TrapDuplicate(__VA_ARGS__)
#define CompareScalar(...) TrapCompareScalar(__VA_ARGS__)
#define Gather(...)        TrapGather(__VA_ARGS__)
#define GatherMask(...)    TrapGatherMask(__VA_ARGS__)
#define DataCopy(...)      TrapDataCopy(__VA_ARGS__)
'''


def make_drv2():
    """驱动补丁：每核 ok/gate 钩子 + Σnq 校验 + GM 基址登记（供 DataCopy 对齐判定）。"""
    with io.open(DRV, 'r', encoding='utf-8') as f:
        s = f.read()
    assert 'static int g_fail = 0;' in s
    assert '        RadiusRunRange<DD, FP16>(a);' in s
    assert '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }' in s
    assert 'template <int DD, bool FP16>\nstatic void run_one' in s
    s = s.replace('static int g_fail = 0;',
                  'static int g_fail = 0;\n'
                  'int g_ab_ok[64];\nint g_ab_gate[64];\nint g_ab_core = 0;\n'
                  'int g_win[8192];\n'
                  'static long long g_nqsum = 0;', 1)
    s = s.replace('template <int DD, bool FP16>\nstatic void run_one',
                  'static long long g_ab_nq = 0;\n\ntemplate <int DD, bool FP16>\nstatic void run_one', 1)
    s = s.replace('        RadiusRunRange<DD, FP16>(a);',
                  '        g_ab_core = (int)bid;\n'
                  '        g_ab_nq += (long long)(a.q1 - a.q0);\n'
                  '#ifdef TRAP_MSK\n'
                  '        TrapGM::Reg((const void *)a.x);\n'
                  '        TrapGM::Reg((const void *)a.y);\n'
                  '#endif\n'
                  '        RadiusRunRange<DD, FP16>(a);', 1)
    s = s.replace('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
                  '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }\n'
                  '    fprintf(stderr, "NQSUM %lld\\n", g_ab_nq);\n'
                  '    g_nqsum += g_ab_nq;\n'
                  '    for (int64_t b2 = 0; b2 < bn; ++b2) {\n'
                  '        fprintf(stderr, "CORE %lld %d %d\\n", (long long)b2, g_ab_ok[b2], g_ab_gate[b2]);\n'
                  '    }', 1)
    p = os.path.join(OUTD, 'drv2_trap.cpp')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    return p


def compose(pkgdir, drv2, tag, msk=0x7F, junk=1, trap=True, trace=False):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(drv2, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'))
    fl = ['#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif']
    if trap:
        fl.append('#define TRAP_MSK %d' % msk)
        fl.append('#define TRAP_JUNK %d' % junk)
    if trace:
        fl.append('#define V1841_BIN_TRACE 1')
    parts = [
        '// 自动生成，勿手改（build/v1841_full_trap.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '\n'.join(fl), shim,
        'using namespace AscendC;',
    ]
    if trap:
        parts.append(TRAP)
    parts += ['#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def run(exe, case, bn=40):
    """返回 (raw | None, stderr)。out 路径按 exe 名唯一化（AGENTS §8.3：不共用临时文件名）。"""
    tag = os.path.basename(exe)[1:-4]
    out = os.path.join(OUTD, '_out_%s.txt' % tag)
    AB.REF.dump_case(case, LOGIN)
    p = subprocess.run([exe, LOGIN, out, '1', str(bn), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '')
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, err


def trap_of(err):
    for ln in err.split('\n'):
        if ln.startswith('TRAP '):
            return ln.strip()
    return None


def cores_of(err):
    ok, gate = {}, {}
    for ln in err.split('\n'):
        if ln.startswith('CORE '):
            it = ln[5:].split()
            b = int(it[0])
            ok[b] = int(it[1])
            gate[b] = int(it[2])
    nq = None
    for ln in err.split('\n'):
        if ln.startswith('NQSUM '):
            nq = int(ln[6:])
    return ok, gate, nq


# =====================================================================
# 用例：n ≤ 8192 全覆盖（含 1024 边界、8 倍数 / 非 8 倍数、尾块只 1 点）
# =====================================================================
CASES = [
    # 名称                      n     m    k    r     seed  ign  tailhit
    ('n0256-m300-k16', 256, 300, 16, 6.0, 11, False, False),
    ('n0256-m300-k64-ign', 256, 300, 64, 6.0, 12, True, False),
    ('n1025-m400-k16', 1025, 400, 16, 6.0, 13, False, False),
    ('n4097-m400-k16', 4097, 400, 16, 6.0, 14, False, False),
    ('n4097-m400-k16-tail', 4097, 400, 16, 6.0, 15, False, True),
    ('n4608-m500-k32', 4608, 500, 32, 6.0, 16, False, False),
    ('n5000-m409-k64-ign', 5000, 409, 64, 6.0, 17, True, False),
    ('n6144-m400-k16-dense', 6144, 400, 16, 40.0, 18, False, False),
    ('n7500-m380-k24', 7500, 380, 24, 6.0, 19, False, False),
    ('n8191-m400-k16', 8191, 400, 16, 6.0, 20, False, False),
    ('n8192-m400-k16-dense', 8192, 400, 16, 40.0, 21, False, False),
    ('n8192-m409-k63-ign', 8192, 409, 63, 6.0, 22, True, False),
]


def main():
    os.makedirs(OUTD, exist_ok=True)
    drv2 = make_drv2()
    bad = 0

    log('=' * 108)
    log('[v1841-c6bin4] 全指令 32 B 对齐陷阱门 —— 先证门能抓到 v1840，再证 v1841 零 TRAP')
    log('=' * 108)
    log('  TRAP 位：ADD 0x01 / BIN 0x02 / DUP 0x04 / CMP 0x08 / GAT 0x10 / GMK 0x20 / DC 0x40')
    log('  依据：父包 v1791 8/8 Pass 里 `Gather(c1, raw, idx, 4u, …)`（L1992）⇒ srcBaseAddr 只需 4 B')
    log('        AGENTS §4.1：本地 hostsim 没有 32 B 写粒度/基址对齐规则 ⇒ 必须在这里补')
    log('')

    # ---------- A. 门自证：v1840 的三个必死点 ----------
    log('-' * 108)
    log('[A] 门自证 —— 在 v1840-c6bin3 上跑，必须 TRAP')
    log('-' * 108)
    cA = AB.case_of('trap-n4097', 4097, 400, 2, 16, 6.0, seed=14)[1]
    exe40 = compose(V1840, drv2, 'v1840_trap7F', msk=0x7F, junk=0, trap=True)
    _, err = run(exe40, cA, bn=40)
    rc = 0 if _ is not None else 3
    t = trap_of(err)
    log('  A1 v1840 全开 0x7F      rc=%d  %s' % (rc, t or '(无 TRAP!)'))
    if t is None or not t.startswith('TRAP Adds.dst ') or int(t.split()[2]) % 32 != 4:
        log('  ✗ 预期 `TRAP Adds.dst <off>` 且 off % 32 == 4（倍长从 L=1 起 ⇒ 基址只偏 4 B）')
        bad += 1
    else:
        log('  ✓ 命中 ①：恒等表倍长从 L=1 起 ⇒ `Adds(id4[1], …)` 的 dst 只偏 4 B（off %% 32 == 4）')

    exe40b = compose(V1840, drv2, 'v1840_trap7E', msk=0x7F & ~0x01, junk=0, trap=True)
    _, err = run(exe40b, cA, bn=40)
    rc = 0 if _ is not None else 3
    t = trap_of(err)
    log('  A2 v1840 掩掉 Adds 0x7E  rc=%d  %s' % (rc, t or '(无 TRAP!)'))
    if t is None or not t.startswith('TRAP Duplicate.dst ') or int(t.split()[2]) % 32 != 4:
        log('  ✗ 预期 `TRAP Duplicate.dst <off>` 且 off % 32 == 4（n=4097 ⇒ 张量内偏 16388 B）')
        bad += 1
    else:
        log('  ✓ 命中 ②：`Duplicate(Ax[n], …)` 基址 4·n 非 32 B 对齐（n=4097 ⇒ 张量内偏 16388 B，%32 == 4）')

    # A3：只留 DC 位 ⇒ 前两个必死点不再拦路，必须死在 GM 源偏移上
    #   判题机 `qs0 = m·bid/bn` 不保证是 4 的倍数 ⇒ v1840 的 `gy[(qb·DD)]` 在 `qb % 4 != 0` 时
    #   字节偏移 `qb·8` 不是 32 B 的倍数（qb=10 ⇒ 80 B，%32 == 16）。
    exe40c = compose(V1840, drv2, 'v1840_trapDC', msk=0x40, junk=0, trap=True)
    _, err = run(exe40c, cA, bn=40)
    rc = 0 if _ is not None else 3
    t = trap_of(err)
    log('  A3 v1840 只留 DC 0x40    rc=%d  %s' % (rc, t or '(无 TRAP!)'))
    if t is None or not t.startswith('TRAP DC.gm ') or int(t.split()[2]) % 32 == 0:
        log('  ✗ 预期 `TRAP DC.gm <off>` 且 off %% 32 != 0（`gy[(qb·DD)]`，qb 不是 4 的倍数）')
        bad += 1
    else:
        log('  ✓ 命中 ③：查询侧 GM 源偏移 `qb·DD·4` 非 32 B 对齐（qb 不是 4 的倍数 ⇒ %32 != 0）')
    log('')

    # ---------- B/C. v1841 全覆盖 ----------
    log('-' * 108)
    log('[B/C] v1841-c6bin4：n ≤ 8192 全覆盖，TRAP 0x7F + JUNK=1，bn=40，与父包 v1791 逐字节对拍')
    log('-' * 108)
    # 父包无陷阱列（语义 oracle）
    exeRef = compose(V1791, drv2, 'v1791_clean', trap=False, trace=False)
    # v1841：无陷阱列（对照）+ 全陷阱列（受检）
    exeOff = compose(V1841, drv2, 'v1841_clean', trap=False, trace=True)
    exeOn = compose(V1841, drv2, 'v1841_trap7F', msk=0x7F, junk=1, trap=True, trace=True)
    exeNj = compose(V1841, drv2, 'v1841_trap7Fnj', msk=0x7F, junk=0, trap=True, trace=True)

    log('  %-24s %6s %5s   %-8s %-9s %-9s  %-7s %s'
        % ('用例', 'n', 'k', 'v1841/父包', '陷阱+脏尾', '陷阱无脏尾', 'ok/40', 'Σnq/m'))
    log('  ' + '-' * 104)
    for (name, n, m, k, r, seed, ign, th) in CASES:
        c = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, tailhit=th)[1]
        rawRef, errRef = run(exeRef, c, bn=40)
        rawOff, errOff = run(exeOff, c, bn=40)
        rawOn, errOn = run(exeOn, c, bn=40)
        rawNj, errNj = run(exeNj, c, bn=40)
        d_off = AB.cmp_bytes(rawRef, rawOff)
        d_on = AB.cmp_bytes(rawRef, rawOn)
        d_nj = AB.cmp_bytes(rawRef, rawNj)
        tOn, tNj = trap_of(errOn), trap_of(errNj)
        ok, gate, nq = cores_of(errOn)
        nok = sum(1 for b in ok if ok[b] == 1)
        nq_ok = (nq == m)
        line = '  %-24s %6d %5d   %-8s %-9s %-9s  %2d/40   %s' % (
            name, n, k, d_off, ('TRAP' if tOn else d_on), ('TRAP' if tNj else d_nj),
            nok, ('%s %d/%d' % ('ok' if nq_ok else 'BAD', nq if nq is not None else -1, m)))
        log(line)
        if rawOn is None:
            log('      ✗ 全陷阱列崩溃（rc!=0 且无 TRAP 标记）：%s' % errOn.strip()[-300:])
            bad += 1
        if rawOff is None:
            log('      ✗ 无陷阱列崩溃：%s' % errOff.strip()[-300:])
            bad += 1
        if rawNj is None:
            log('      ✗ 无脏尾列崩溃：%s' % errNj.strip()[-300:])
            bad += 1
        if rawRef is None:
            log('      ✗ 父包列崩溃：%s' % errRef.strip()[-300:])
            bad += 1
        if d_off != 'OK':
            log('      ✗ 无陷阱列与父包不一致: %s' % d_off)
            bad += 1
        if tOn is not None:
            log('      ✗ 全陷阱列 TRAP: %s' % tOn)
            bad += 1
        elif d_on != 'OK':
            log('      ✗ 全陷阱+脏尾 与父包不一致: %s' % d_on)
            bad += 1
        if tNj is not None:
            log('      ✗ 无脏尾列 TRAP: %s' % tNj)
            bad += 1
        elif d_nj != 'OK':
            log('      ✗ 无脏尾列 与父包不一致: %s' % d_nj)
            bad += 1
        if nok != 40:
            g = sorted(set(gate[b] for b in gate))
            log('      ✗ 只有 %d/40 核进了本臂（gate 代号 %s）' % (nok, g))
            bad += 1
        if not nq_ok:
            log('      ✗ Σnq=%s != m=%d' % (nq, m))
            bad += 1
    log('')
    if bad == 0:
        log('RESULT: %s   （门自证 3/3 + 12 个 n 全覆盖：零 TRAP、逐字节同父包、40/40 核 ok、Σnq==m）'
        % ('PASS' if bad == 0 else 'FAIL(%d)' % bad))
    else:
        log('RESULT: FAIL   （%d 处不一致）' % bad)
    with io.open(os.path.join(OUTD, 'trap_v1841.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
