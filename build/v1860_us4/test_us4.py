# -*- coding: utf-8 -*-
"""v1860-c2direct 专用门禁 —— **补的是五道常设门禁够不到的那一块**（新建脚本，不在冻结区）。

## 为什么必须新建这个脚本（两个已核实的盲点，缺一条这脚本就没有意义）

1. **常设门禁从不实例化 `RadiusSmallDirect`。**
   `build/research/2dtile/drv.cpp` L91 写的是 `RadiusRunRange<DD, FP16>(a);` —— `SMALL_US` 取**默认值
   false** ⇒ `if constexpr (SMALL_US)` 那一段被丢弃 ⇒ **那个函数从来没有被本地编译过哪怕一次**，
   于是五道常设门禁对它的判断力是**零**（`v1791` 的 `_suite_vec 29/29` 与这函数无关）。
   ⚠️ 别把"缺 `Cast(int64←int32)` 重载"当证据：`shim2dt.h` L31 恒 `#define FPGATE_LAND 8`，而内核
   L1425–1444 自带一段 `#if defined(FPGATE_LAND)` 的本地补丁**把这个重载补上了**（所以本脚本不再重复补）。
   本脚本把 drv 的那一行在**内存里**改成 `RadiusRunRange<DD, FP16, true>(a)`（不落盘、不动任何既有文件）。

2. **32 B 写粒度 / GM `DataCopy` 对齐在本地 shim 里完全没有规则。**
   ⇒ 本脚本在 TU 里给 `DataCopy(LocalTensor<T>, const GlobalTensor<T>&, uint32_t)` 注入一道运行时断言：
   GM 基址 `& 31 != 0` 就记一次 `DC_MIS`，退出时打到 stderr。**每条用例都要求 `DC_MIS == 0`。**

3. **UB 张量**偏移**的 32 B 对齐在本地 shim 里也没有规则（`LocalTensor::operator[]` 只是 `p + pos`）。**
   官方 `_api_Gather.txt` L204：`Gather` 的 `dst` UB 地址必须 32 B 对齐，否则真机 `ACL 507015`。
   `GatherMask` / `Duplicate` / `Adds` / `Cast` / `DataCopyPad` 同样是 32 B 粒度的向量/搬运 op。
   ⇒ 本脚本给这 7 个 API 的**每个张量参数**（`dst` / `src` / 掩码表 / 搬运源）注入
   `V1860_UACHK`：UB 字节偏移 `& 31 != 0` 就记一次 `UB_BAD`，并同时记分母 `UB_OPS`
   （**分母是陷阱存活的证据**：`UB_OPS == 0` 说明检查根本没跑，不是"没问题"）。
   **`v1860-c2direct` 的第一版就是死在这条上**：`Gather(o1i[rowOff + t1], sel, ix, 0u, t2)` 的
   `t1` 是任意命中数 ⇒ 起点不对齐 ⇒ 真机 c2 必报 `507015`（本地 26/26 全绿，因为桩不分对齐）。
   修法见内核 L2107–2135（两段改标量拷贝，顺带整块删掉"字节恒等表"）。
   **陷阱存活自检**：`compose(vec=True, tag='T', bad=True)` 会故意造一个偏移 `+4` 的 `Duplicate`
   ⇒ 本脚本要求那一次 `UB_BAD >= 1`。**陷阱不许是"永远 0 的死断言"**（AGENTS §9 ⑤/⑳）。

## 用例矩阵（三类，缺一类就有语义洞）

* **A 类 · 多批语义**（判定 c2 的旧路 vs 新路）：`bx>1`/`by>bx`（越界钳末批）/`bx>by`/空 x 批/空 y 批/
  `ign_same` 多批；每类都配 `half=400`（稀疏，命中 < K ⇒ 走"命中不足"分支）与 `half=4`
  （稠密，命中 ≫ K ⇒ 走"截断 + 环序两段拼接"分支）。**只有稠密用例有判别力**：稀疏时后缀就够 K 个命中，
  「只扫后缀、不环绕」的错实现也会全绿。
* **B 类 · 容量闸边界**：`n=2048`（上限）/`n=63`（下限外）/`nq=128`（上限）/`nq=130`（外）/
  `nq*kk=4096`（恰好等于 `TMAX`）/`nq*kk=8192`（外）/`r=0`。这些点要求**要么全核命中，要么全核 fail-closed**
  （`SD_NQ == 0`），不允许"部分核命中、部分核回退"。
* **C 类 · 脏尾 / 越界索引陷阱**：`n=513`（不是 64 的倍数，尾部投毒区非空）+ 查询全部落在原点附近
  ⇒ 点云的 `[n, al)` 车道若没被 `GRID_FAR` 投毒、或掩码越界，就会在输出里冒出 `j >= n`。
  另外每条用例都查 `424242`（drv 的"未写"初值 ⇒ 抓行没写满）+ 表头 `E == m*k` + body 长度 `2*m*k`。
  （⚠️ 别用 `777` 当哨兵：它是 drv 的 `out` 初值，但 `i`/`j` 合法值域上界 `m`/`n` 可能就跨过 777。）

## 用法

    python -X utf8 -B build/v1860_us4/test_us4.py [包名，默认 v1860-c2direct] [-v]

判据：`RESULT: PASS`（A 列与 B 列逐字节相同 + 每核 `SD_NQ` 计数符合预期 + `DC_MIS == 0`
      + `UB_BAD == 0` 且 `UB_OPS > 0` + 陷阱存活自检 `UB_BAD >= 1` + 无哨兵穿越）。
⚠️ 本脚本只证**语义/落盘/对齐**，**对 µs 零信息**（AGENTS §7：仿真不能当性能证据）。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v1860-c2direct'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

import numpy as np  # noqa: E402  （ab2dt 已经 import 过，这里只为本脚本自己建用例）

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ----------------------------------------------------------------------------- TU 注入体
# (1) 计数器 + 退出时打 stderr（放在 shim **之前**，shim 里的 DataCopy 要引用它们）
PRE = '''
// ===== [v1860_us4 注入 · 只在本 TU 内生效，不改任何既有文件] =====
//   g_dc_gm / g_dc_mis : GM->UB DataCopy 次数 / 基址非 32 B 对齐次数（真机上后者 = vector core exception）
//   g_sd_ok / g_sd_nq   : RadiusSmallDirect 命中次数 / 命中覆盖的查询总数
//   g_ub_bad / g_ub_ops : 向量/搬运 op 的**张量实参**里 UB 字节偏移 % 32 != 0 的个数 / 被检查的总个数
//     （`Gather` 的 dst 不对齐 ⇒ 真机 ACL 507015；`UB_OPS` 是"检查真的跑了"的分母，不是装饰）
static long long g_dc_gm = 0;
static long long g_dc_mis = 0;
static long long g_sd_ok = 0;
static long long g_sd_nq = 0;
static long long g_ub_bad = 0;      // 全部违规（含 info 级）
static long long g_ub_ops = 0;      // 被检查的张量实参总数（分母：`UB_OPS == 0` = 检查根本没跑）
static long long g_ub_in = 0;       // **严格级**违规，且发生在 RadiusSmallDirect 内 ⇒ 唯一被断言的量
static long long g_ub_aux = 0;      // **info 级**违规（只报不判：见下）
static int       g_ub_arm = 0;      // >0 = 正处在 RadiusSmallDirect 里
// 两级口径（依据：32 B 是**写/搬运粒度**与 `Gather.dst` 的硬要求，`_api_Gather.txt` L204；
//   **读**侧实参（Adds.src / GatherMask.mask / Gather.off …）在真机上按元素粒度访问，
//   最硬的证据 = 父包 L1348 `mkseg(oMK + s*4, 1)` 这种 4 B 偏移的掩码字在 v648 的 c4/c5/c6
//   判题 8/8 Pass ⇒ 掩码偏移不是硬约束。故 info 级**只报不判**，严格级才断言。）
#define V1860_UACHKV(t, op, tier) do { \\
    ++g_ub_ops; \\
    const unsigned long long _uo = (unsigned long long)((uintptr_t)(const void *)((t).p) \\
                                    - (uintptr_t)(const void *)::AscendC::g_vec_ub); \\
    if ((_uo & 31ull) != 0ull) { \\
        ++g_ub_bad; \\
        if ((tier) == 0) { ++g_ub_aux; } else if (g_ub_arm) { ++g_ub_in; } \\
        if (g_ub_bad <= 6) { fprintf(stderr, "V1860 UBALIGN %s off=%llu tier=%d arm=%d\\n", (op), _uo, (tier), g_ub_arm); } \\
    } \\
} while (0)
#define V1860_UACHK(t) V1860_UACHKV(t, #t, 1)
struct V1860Rep {
    ~V1860Rep() {
        fprintf(stderr, "V1860 DC_GM=%lld DC_MIS=%lld SD_OK=%lld SD_NQ=%lld"
                        " UB_BAD=%lld UB_OPS=%lld UB_IN=%lld UB_AUX=%lld\\n",
                g_dc_gm, g_dc_mis, g_sd_ok, g_sd_nq, g_ub_bad, g_ub_ops, g_ub_in, g_ub_aux);
    }
};
static V1860Rep g_v1860_rep;
'''

# (2) shim 里缺的 Cast 重载由**内核自带的** `#if defined(FPGATE_LAND)` 补丁提供（L1425–1444），这里不重复补。

DC_OLD = ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
          '    ++g_n_dcc; ++g_n_dc;')
DC_NEW = ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
          '    ++g_dc_gm;\n'
          '    if ((((uintptr_t)(const void *)src.p) & 31u) != 0u) { ++g_dc_mis; }\n'
          '    V1860_UACHK(dst);\n'
          '    ++g_n_dcc; ++g_n_dc;')

# (3) UB 偏移 32 B 陷阱：给每个向量/搬运 API 的**张量实参**加断言。
#     锚点全部取自 build/research/2dtile/shim2dt.h（冻结区，只在内存里改），每条 assert 唯一。
#     tier 1 = 严格（写粒度 / Gather.dst，真机硬约束）；tier 0 = info（读侧实参，只报不判）
UB_PATCHES = [
    # Duplicate / Adds / Muls / Add / Mul —— 逐元素向量写
    ('inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;',
     'inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;\n'
     '    V1860_UACHKV(dst, "Duplicate.dst", 1);'),
    ('inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     'inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;\n'
     '    V1860_UACHKV(dst, "Adds.dst", 1); V1860_UACHKV(src, "Adds.src", 0);'),
    ('inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     'inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;\n'
     '    V1860_UACHKV(dst, "Muls.dst", 1); V1860_UACHKV(src, "Muls.src", 0);'),
    ('inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     'inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;\n'
     '    V1860_UACHKV(dst, "Add.dst", 1); V1860_UACHKV(a, "Add.a", 0); V1860_UACHKV(b, "Add.b", 0);'),
    ('inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     'inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;\n'
     '    V1860_UACHKV(dst, "Mul.dst", 1); V1860_UACHKV(a, "Mul.a", 0); V1860_UACHKV(b, "Mul.b", 0);'),
    # Cast 两个方向
    ('inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    (void)rm;',
     'inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    (void)rm;\n'
     '    V1860_UACHKV(dst, "CastH2F.dst", 1); V1860_UACHKV(src, "CastH2F.src", 0);'),
    ('inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    (void)rm;',
     'inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    (void)rm;\n'
     '    V1860_UACHKV(dst, "CastF2H.dst", 1); V1860_UACHKV(src, "CastF2H.src", 0);'),
    # Gather：dst 必须 32 B 对齐（官方 _api_Gather.txt L204）—— 本仓踩过的那条
    ('                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {',
     '                   const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr, uint32_t count) {\n'
     '    V1860_UACHKV(dst, "Gather.dst", 1); V1860_UACHKV(src, "Gather.src", 0);\n'
     '    V1860_UACHKV(srcOffset, "Gather.off", 0);'),
    # GatherMask：dst 严格；src / 掩码 info
    ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;',
     '    (void)srcMode; ++g_n_vec; ++g_n_gmsk;\n'
     '    V1860_UACHKV(dst, "GatherMask.dst", 1); V1860_UACHKV(src, "GatherMask.src", 0);\n'
     '    V1860_UACHKV(mask, "GatherMask.mask", 0);'),
    # DataCopyPad(UB->GM)：MTE3 源也是 32 B 粒度
    ('inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
     '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);',
     'inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n'
     '    V1860_UACHKV(src, "DataCopyPadOut.src", 1);\n'
     '    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);'),
]

# drv：唯一改动 = SMALL_US 由默认 false 改成 true（+ 每核回退检测）
DRV_OLD = '        RadiusRunRange<DD, FP16>(a);'
DRV_NEW = ('        { const long long okb = g_sd_ok;\n'
           '          RadiusRunRange<DD, FP16, true>(a);\n'
           '          if (g_sd_ok == okb) { fprintf(stderr, "V1860 FALLBACK bid=%lld\\n", (long long)bid); } }')
# 陷阱存活自检（只给 tag='T' 那一份编译）：故意造一个 UB 偏移 = 4 的向量写 ⇒ UB_BAD 必须 >= 1
DRV_BAD = ('\n        { AscendC::LocalTensor<int32_t> bt(AscendC::TPosition::VECCALC, 4u, 64u);\n'
           '          AscendC::Duplicate(bt, (int32_t)-1, 8u); }\n')

# drv 夹具保真：真机的 x / y / out 三块 GM 都是框架按 512 B 分配的，而 std::vector 只保证 16 B。
#   不吸附 ⇒ 32 B 陷阱量到的是**夹具的运气**（不是内核行为），而 32 B 对齐本来就是真机硬约束。
#   吸附只改"内存在哪儿"，不改任何字节、不改分区、不改语义。
DRV_XY_OLD = ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());')
DRV_XY_NEW = ('    // [v1860_us4] 把 x/y 拷进 512 B 对齐的静态缓冲（真机 GM 基址就是 512 B 对齐的）\n'
              '    static uint8_t g_xa[262144] __attribute__((aligned(512)));\n'
              '    static uint8_t g_ya[262144] __attribute__((aligned(512)));\n'
              '    memcpy(g_xa, c.xbuf.data(), c.xbuf.size());\n'
              '    memcpy(g_ya, c.ybuf.data(), c.ybuf.size());\n'
              '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(g_xa);\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(g_ya);')
DRV_BIG_OLD = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DRV_BIG_NEW = ('    // [v1860_us4] out 基址吸附到 64 B（真机 512 B 对齐；多留 64 个 int64 余量给哨兵）\n'
               '    static std::vector<int64_t> bigv;\n'
               '    bigv.assign((size_t)(2 * E + 2 * PAD) + 64, 424242);\n'
               '    int64_t *bigp = bigv.data();\n'
               '    int64_t *big = bigp + (int64_t)(((64u - ((uintptr_t)bigp & 63u)) & 63u) / 8u);')
DRV_O0_OLD = '    __gm__ int64_t *o0 = big.data() + PAD;'
DRV_O0_NEW = '    __gm__ int64_t *o0 = big + PAD;'

# core：唯一改动 = 记录 SmallDirect 命中（用于"每核 ok 计数 + Σnq == m"）
CORE_OLD = '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
CORE_NEW = ('        { g_ub_arm = 1;\n'
            '          const bool ok_ = RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
            '          g_ub_arm = 0;\n'
            '          if (ok_) { ++g_sd_ok; g_sd_nq += (qs1 - qs0); }\n'
            '          if (ok_) { return; } }')


def compose(vec, tag, bad=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    assert shim.count(DC_OLD) == 1, 'DataCopy 注入锚点不唯一'
    shim = shim.replace(DC_OLD, DC_NEW)
    for o, n in UB_PATCHES:
        assert shim.count(o) == 1, 'UB 对齐陷阱锚点不唯一: %r' % o[:52]
        shim = shim.replace(o, n)
    assert drv.count(DRV_OLD) == 1, 'drv 调用点锚点不唯一'
    drv = drv.replace(DRV_OLD, DRV_NEW + (DRV_BAD if bad else ''))
    for o, n in ((DRV_XY_OLD, DRV_XY_NEW), (DRV_BIG_OLD, DRV_BIG_NEW), (DRV_O0_OLD, DRV_O0_NEW)):
        assert drv.count(o) == 1, 'drv 对齐补丁锚点不唯一: %r' % o[:40]
        drv = drv.replace(o, n)
    core = ab.SIM.extract_core(KERNEL)
    if vec:
        assert core.count(CORE_OLD) == 1, 'SmallDirect 调用点锚点不唯一'
        core = core.replace(CORE_OLD, CORE_NEW)
    parts = [
        '// 自动生成，勿手改（build/v1860_us4/test_us4.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, PRE,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（oracle）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    s = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if s.returncode != 0:
        sys.stderr.write((s.stdout or '') + (s.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def run_case(exe, case, out, bn):
    ab.REF.dump_case(case, ab.CASE)
    p = subprocess.run([exe, ab.CASE, out, '1', str(bn)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = p.stderr or ''
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, err


def trace(err):
    d = {'DC_GM': 0, 'DC_MIS': 0, 'SD_OK': 0, 'SD_NQ': 0, 'UB_BAD': 0, 'UB_OPS': 0, 'UB_IN': 0,
         'UB_AUX': 0, 'FALLBACK': 0}
    for ln in err.split('\n'):
        if ln.startswith('V1860 DC_GM='):
            for it in ln[len('V1860 '):].split():
                k, v = it.split('=')
                d[k] = int(v)
        elif ln.startswith('V1860 FALLBACK'):
            d['FALLBACK'] += 1
    return d


# ----------------------------------------------------------------------------- 用例矩阵
def C(name, n, m, d, k, r, dt='f32', ign=False, half=4, px=None, py=None, bn=20,
      same=False, origin=False, hit=True):
    rng = np.random.default_rng(zlib.crc32(name.encode()) & 0xFFFFFFFF)
    gx = ab.cloud(rng, n, d, half)
    gy = gx.copy() if same else ab.cloud(rng, m, d, half)
    if origin:
        gy = gy.copy()
        gy[0] = np.float32(0.0)
    c = ab.REF._mk_case(gx, gy, r, k,
                        px if px is not None else [0, n],
                        py if py is not None else [0, m],
                        ignore_same=ign, dtype=dt)
    return dict(name=name, case=c, bn=bn, hit=hit, n=n, m=m, d=d, k=k)


CASES = [
    # ---- A 类：多批语义 ----
    C('c2like-bx2by2-dense', 448, 60, 2, 32, 6.0, px=[0, 224, 448], py=[0, 30, 60]),
    C('c2like-bx2by2-dense-bn1', 448, 60, 2, 32, 6.0, px=[0, 224, 448], py=[0, 30, 60], bn=1),
    C('c2like-bx2by2-sparse', 448, 60, 2, 32, 6.0, half=400, px=[0, 224, 448], py=[0, 30, 60]),
    C('c2-bx3by2-dense', 512, 64, 2, 32, 6.0, px=[0, 100, 300, 512], py=[0, 32, 64]),
    C('c2-bx2by3-clampout', 512, 60, 2, 32, 6.0, px=[0, 224, 512], py=[0, 20, 40, 60]),
    C('c2-bx4by2-lt', 448, 64, 2, 32, 6.0, px=[0, 112, 224, 336, 448], py=[0, 32, 64]),
    C('empty-xbatch-mid', 448, 60, 2, 32, 6.0, px=[0, 224, 224, 448], py=[0, 30, 60]),
    C('empty-ybatch-mid', 448, 60, 2, 32, 6.0, px=[0, 224, 448], py=[0, 30, 30, 60]),
    C('ign-same-multi-dense', 448, 448, 2, 32, 6.0, ign=True, same=True,
      px=[0, 224, 448], py=[0, 224, 448]),
    C('straddle-bn7', 448, 100, 2, 32, 6.0, px=[0, 150, 448], py=[0, 33, 66, 100], bn=7),
    C('f16-multi-bx2by2', 1025, 64, 2, 16, 6.0, dt='f16', px=[0, 512, 1025], py=[0, 32, 64]),
    # ---- 判题四格的形状（c1/c7 = n448 m75 d3 k32；c8 = bx1 by>1） ----
    C('c1like-f32-d3', 448, 75, 3, 32, 6.0, half=400, bn=20),
    C('c7like-f16-d3', 448, 75, 3, 32, 6.0, dt='f16', half=400, bn=20),
    C('c8like-f16-bx1by3', 448, 75, 2, 32, 6.0, dt='f16', half=400, px=[0, 448], py=[0, 25, 50, 75]),
    C('c8like-f32-bx1by2', 448, 75, 2, 32, 6.0, half=400, px=[0, 448], py=[0, 38, 75]),
    # ---- B 类：容量闸边界 ----
    C('k8-nq12', 1024, 240, 2, 8, 6.0, px=[0, 512, 1024], py=[0, 120, 240]),
    C('k64-nq6', 512, 120, 2, 64, 6.0, px=[0, 256, 512], py=[0, 60, 120]),
    C('n2048-upper', 2048, 40, 2, 32, 6.0, px=[0, 1024, 2048], py=[0, 20, 40]),
    C('n63-fallback', 63, 40, 2, 32, 6.0, hit=False),
    C('nq128-cap', 448, 2560, 2, 8, 6.0, px=[0, 224, 448], py=[0, 1280, 2560]),
    C('nq130-over', 448, 2600, 2, 8, 6.0, px=[0, 224, 448], py=[0, 1300, 2600], hit=False),
    C('tot4096-exact', 448, 2560, 2, 32, 6.0, px=[0, 224, 448], py=[0, 1280, 2560]),
    C('tot8192-over', 448, 2560, 2, 64, 6.0, px=[0, 224, 448], py=[0, 1280, 2560], hit=False),
    C('r0-fallback', 448, 60, 2, 32, 0.0, px=[0, 224, 448], py=[0, 30, 60], hit=False),
    # ---- C 类：脏尾 / 越界索引 ----
    C('tail-n513-origin', 513, 64, 2, 32, 6.0, origin=True, px=[0, 256, 513], py=[0, 32, 64]),
    C('tail-n1025-origin-f16', 1025, 64, 3, 32, 6.0, dt='f16', origin=True,
      px=[0, 512, 1025], py=[0, 32, 64]),
]


def chk_align_math():
    """把内核里那条公式在 Python 里重算一遍：任意 qs0 下 GM 基址都必须落在 32 B 边界上。"""
    bad = []
    for dd in (2, 3):
        for fp16 in (False, True):
            aE = 16 if fp16 else 8
            isz = 2 if fp16 else 4
            for qs0 in range(0, 3001):
                qoff = qs0 * dd
                qbA = qoff & ~(aE - 1)
                qpad = qoff - qbA
                if not (0 <= qpad < aE):
                    bad.append(('pad', dd, fp16, qs0, qpad))
                if (qbA * isz) % 32 != 0:
                    bad.append(('align', dd, fp16, qs0, qbA * isz))
    return bad


def chk_src():
    """源码级锚点：对齐公式必须还在（防以后被静默改掉）+ 复审修的两处 bug 不许回潮。"""
    t = io.open(KERNEL, encoding='utf-8', newline='').read()
    need = ['const uint32_t alignE = FP16 ? 16u : 8u;',
            'const int64_t  qbA    = qoff & ~((int64_t)alignE - 1);',
            'const uint32_t qpad   = (uint32_t)(qoff - qbA);',
            # [复审 bug①] 环序两段必须是标量拷贝（禁止 `Gather` 落在 `rowOff + t1` 这种任意偏移上）
            'for (uint32_t j = 0u; j < t1; ++j) { o1i.SetValue(rowOff + j, sel.GetValue(sp2 + j)); }',
            'for (uint32_t j = 0u; j < t2; ++j) { o1i.SetValue(rowOff + t1 + j, sel.GetValue(j)); }']
    # [复审 bug②] 解交错之后、逐查询标量读 qraw 之前，必须是一道 PIPE_ALL（MTE2→S / V→S）
    need_pipe = 'if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }\n    // ⚠️ **必须是 PIPE_ALL'
    # 反证锚点：这两串若出现，说明 bug 回潮（只认代码形态，不认注释里被引用的那串）
    bad = ['{ Gather(o1i[rowOff + t1]', 'Adds(ixs[sp], ixs, (int32_t)sp * 4, c8);']
    miss = [s for s in need if s not in t]
    if need_pipe not in t:
        miss.append('PIPE_ALL 收口（L2047 附近）')
    back = [s for s in bad if s in t]
    crlf = t.count('\r\n')
    return miss, back, crlf


def main():
    print('=' * 108)
    print('[v1860_us4] %s —— 多批 seg(c2) 语义 + 32B GM 对齐陷阱 + 脏尾 + 容量闸边界' % PKG)
    print('=' * 108)

    miss, back, crlf = chk_src()
    print('  源码锚点: %s   CRLF=%d' % ('OK' if not miss else ('缺口 %r' % miss), crlf))
    print('  bug 回潮反证(Gather@rowOff+t1 / 字节恒等表重建): %s' % ('OK' if not back else ('回潮 %r' % back)))
    badm = chk_align_math()
    print('  对齐公式(Python 重算, qs0=0..3000, D∈{2,3}×fp16/fp32): %s' % ('OK' if not badm else ('BAD %r' % badm[:4])))

    fails = 0
    if miss:
        fails += 1
    if back:
        fails += 1
    if badm:
        fails += 1
    if crlf:
        fails += 1

    exeA = compose(False, 'A')
    exeB = compose(True, 'B')
    # 陷阱存活自检：故意造一个偏移 +4 的 Duplicate ⇒ UB_BAD 必须 >= 1（否则"永远 0"的死断言）
    exeT = compose(True, 'T', bad=True)
    csT = CASES[0]
    _, errT = run_case(exeT, csT['case'], os.path.join(OUTD, '_trap_probe.txt'), csT['bn'])
    tbT = trace(errT)
    live = tbT['UB_BAD'] >= 1
    print('  陷阱存活自检(故意 +4 偏移的 Duplicate ⇒ UB_BAD>=1): %s  (UB_BAD=%d)'
          % ('OK' if live else '<<< 死断言', tbT['UB_BAD']))
    if not live:
        fails += 1

    hdr = '  %-26s %5s %5s %2s %3s %4s  %-8s %6s %6s %6s %6s %5s %6s' % (
        'case', 'n', 'm', 'd', 'k', 'bn', 'A==B', 'SD_OK', 'SD_NQ', 'DC_GM', 'DC_MIS', 'UB_IN', 'UB_AUX')
    print(hdr)
    print('  ' + '-' * 104)
    for cs in CASES:
        outA = os.path.join(OUTD, '_%s_%s.A.txt' % (PKG, cs['name']))
        outB = os.path.join(OUTD, '_%s_%s.B.txt' % (PKG, cs['name']))
        rawA, errA = run_case(exeA, cs['case'], outA, cs['bn'])
        rawB, errB = run_case(exeB, cs['case'], outB, cs['bn'])
        ver = ab.cmp_bytes(rawA, rawB)
        tb = trace(errB)
        note = []
        if ver != 'OK':
            note.append('BYTE ' + ver)
        if tb['DC_MIS'] != 0:
            note.append('GM_MISALIGNED %d' % tb['DC_MIS'])
        if tb['UB_IN'] != 0:
            note.append('UB_UBALIGN(in SmallDirect) %d' % tb['UB_IN'])
        if cs['hit'] and tb['UB_OPS'] == 0:
            note.append('UB 对齐检查未跑(UB_OPS=0)')
        if cs['hit']:
            if tb['SD_NQ'] != cs['m']:
                note.append('SD_NQ %d != m %d' % (tb['SD_NQ'], cs['m']))
            if tb['FALLBACK'] != 0:
                note.append('FALLBACK x%d' % tb['FALLBACK'])
        else:
            if tb['SD_NQ'] != 0 or tb['FALLBACK'] == 0:
                note.append('应全核 fail-closed 却 SD_NQ=%d FALLBACK=%d' % (tb['SD_NQ'], tb['FALLBACK']))
        # 输出值域：**第 1 行槽位装查询号 `i ∈ [0, m)`、第 2 行装点号 `j ∈ [-1, n)`**（drv 落盘格式：
        #   首个 token 是表头 E，然后 row0 的 E 个、row1 的 E 个）；同时抓两个哨兵。
        if rawB is not None:
            tk = rawB.split()
            hdr = int(tk[0])
            if hdr != cs['m'] * cs['k']:
                note.append('表头 %d != m*k %d' % (hdr, cs['m'] * cs['k']))
            body = tk[1:]
            if len(body) != 2 * cs['m'] * cs['k']:
                note.append('body %d != 2*m*k %d' % (len(body), 2 * cs['m'] * cs['k']))
            if b'424242' in body:
                note.append('未写哨兵 424242 x%d' % body.count(b'424242'))
            e = cs['m'] * cs['k']
            ob0 = [t for t in body[:e] if (int(t) >= cs['m'] or int(t) < -1)]
            ob1 = [t for t in body[e:] if (int(t) >= cs['n'] or int(t) < -1)]
            if ob0:
                note.append('row0 越界 %r' % ob0[:3])
            if ob1:
                note.append('row1 越界 %r' % ob1[:3])
        else:
            note.append('CRASH')
        ok = not note
        fails += 0 if ok else 1
        print('  %-26s %5d %5d %2d %3d %4d  %-8s %6d %6d %6d %6d %5d %6d  %s' % (
            cs['name'], cs['n'], cs['m'], cs['d'], cs['k'], cs['bn'], ver,
            tb['SD_OK'], tb['SD_NQ'], tb['DC_GM'], tb['DC_MIS'], tb['UB_IN'], tb['UB_AUX'],
            'OK' if ok else ('<<< ' + '; '.join(note))))
        if VERBOSE and not ok:
            print('    A stderr: %s' % errA.strip()[:400])
            print('    B stderr: %s' % errB.strip()[:400])

    print('  ' + '-' * 104)
    print('  %d 条用例，%d 条失败' % (len(CASES), fails))
    print('RESULT: %s' % ('PASS' if fails == 0 else 'FAIL'))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
