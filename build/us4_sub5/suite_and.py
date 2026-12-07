# -*- coding: utf-8 -*-
"""[v2282] `And<uint16_t>` 补丁版门禁 —— 复用 `build/v2202_suite/run_suite.py` 的
"整文件 g++ 编译 + 朴素全量扫 golden 逐字节对拍 + 40 核伪并发"，只做三件**不落盘**的注入：

  ① 给**编译桩**补 `And`（`build/research/2dtile/shim2dt.h` 与 `build/v2202_suite/shim_sort.h`
     都是冻结文件，一个字节都不改；本脚本只在**内存里的 TU 文本**后面追加一个 `inline And`）。
     真机签名（官方 SIMD-API「逻辑计算 / And」，Atlas A2 只支持 uint16_t/int16_t）：
        template <typename T>
        __aicore__ inline void And(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
                                   const LocalTensor<T>& src1, const int32_t& count);
     桩语义 = 逐元素按位与（`uint16_t` ⇒ 一次 16 个掩码 bit，与硬件同粒度）。
  ② 追加**新路径活性计数**：`nek`（新路径执行次数）、`ncore`（进过新路径的核数）、
     `andw`（`And` 实际被调用的次数，由桩自己数）⇒ 用来兑现 AGENTS §9 ⑳ 的
     "新分支必须报**插入执行计数**"，不能只报"全绿"。
  ③ 跑两件事：34 例全套（RESULT: PASS）+ 判题真形状 c5（`n=60000, m=5120, D=3, fp16, k=64`，
     `ignSame=true/false`，`bn=40`）逐字节 golden + `ncore==40`。

用法：
    python -B build/us4_sub5/suite_and.py                # 34 例 + c5 真形状探针
    python -B build/us4_sub5/suite_and.py --only-probe    # 只跑 c5 真形状探针（跳过 34 例）
"""
import io
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = next((a for a in sys.argv[1:] if not a.startswith('--')), 'v2282-c5-andmask')
OUTD = os.path.join(HERE, '_out_and')

# ---------------------------------------------------------------- 载入既有门禁（只读）
_spec = importlib.util.spec_from_file_location(
    'v2202_suite_run', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)
ab = rs.ab

os.makedirs(OUTD, exist_ok=True)
rs.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ---------------------------------------------------------------- ① 给桩补 And
AND_SHIM = r'''
// ================= [v2282] 官方 `And` 的桩（冻结 shim 里没有这一族） =================
//   ⚠️ `shim_sort.h` 在第 206 行就关掉了 `namespace AscendC`，而 `using namespace AscendC;`
//      是在本段**之后**才出现 ⇒ 追加的补丁**必须自带 namespace**，否则 `LocalTensor` 不可见
//      （症状：GCC 把签名退化成 `void And(int)`、"candidate expects 1 argument, 4 provided"）。
namespace AscendC {
//   官方原型（AscendC SIMD-API / 逻辑计算 / And）：
//     template <typename T>
//     __aicore__ inline void And(const LocalTensor<T>& dst, const LocalTensor<T>& src0,
//                                const LocalTensor<T>& src1, const int32_t& count);
//   Atlas A2 的数据类型：**只支持 uint16_t / int16_t**（传 uint32_t/uint8_t 真机会拒）。
//   本桩按"逐元素按位与"实现，`T` 用 `uint16_t` 时一次吞 16 个掩码 bit，与硬件同粒度。
static long long g_v2282_and = 0;      // `And` 实际执行次数（40 线程 ⇒ 用原子加）
template <typename T>
inline void And(const LocalTensor<T> &dst, const LocalTensor<T> &src0,
                const LocalTensor<T> &src1, const int32_t &count) {
    ++g_n_vec;
    __atomic_fetch_add(&g_v2282_and, 1, __ATOMIC_RELAXED);
    T *d = dst.p;
    const T *s0 = src0.p;
    const T *s1 = src1.p;
    for (int32_t i = 0; i < count; ++i) {
        d[i] = (T)((unsigned int)s0[i] & (unsigned int)s1[i]);
    }
}
}  // namespace AscendC

// ================= [v2283 备胎] 官方 `Abs` 的桩（冻结 shim 里也没有） =================
//   官方原型：`template <typename T> void Abs(const LocalTensor<T>& dst,
//                                              const LocalTensor<T>& src, const int32_t& count);`
//   本桩按逐元素取绝对值实现（float / int32 都用得到；本包只用 float）。
namespace AscendC {
static long long g_v2283_abs = 0;
template <typename T>
inline void Abs(const LocalTensor<T> &dst, const LocalTensor<T> &src, const int32_t &count) {
    ++g_n_vec;
    __atomic_fetch_add(&g_v2283_abs, 1, __ATOMIC_RELAXED);
    T *d = dst.p;
    const T *s = src.p;
    for (int32_t i = 0; i < count; ++i) {
        d[i] = (T)(s[i] < (T)0 ? -s[i] : s[i]);
    }
}
}  // namespace AscendC
'''
rs.SHIMTXT = rs.SHIMTXT + AND_SHIM

# ---------------------------------------------------------------- ①b 修 `DataCopyPad` 的 UB→GM 桩
#   冻结桩（`shim2dt.h` L426-429）只搬 `blockLen` 一个块，**`blockCount` / `srcStride` / `dstStride` 全丢**
#   ⇒ 40 次循环合并成 1 次 2D（`{40, sB, 0, gapB, 0}`）这件事在本地**零校验力**（真机对、本地必错）。
#   这里只在**内存里的 TU 文本**上把那个桩换成"逐块 + 两侧 gap（字节口径，与同文件 GM→UB 桩一致）"，
#   冻结文件一个字节都不动。`blockCount==1` 时逐字等价于旧桩 ⇒ 对别的调用零影响。
_OLD_STUB = """    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);
    for (uint32_t i = 0; i < n; ++i) { dst.p[i] = src.p[i]; }"""
_NEW_STUB = """    const uint32_t perBlock = p.blockLen / (uint32_t)sizeof(T);
    const uint32_t srcGap = p.srcStride / (uint32_t)sizeof(T);
    const uint32_t dstGap = p.dstStride / (uint32_t)sizeof(T);
    for (uint32_t b = 0; b < (uint32_t)p.blockCount; ++b) {
        for (uint32_t i = 0; i < perBlock; ++i) {
            dst.p[(size_t)b * (perBlock + dstGap) + i] = src.p[(size_t)b * (perBlock + srcGap) + i];
        }
    }"""
_c = rs.SHIMBASE.count(_OLD_STUB)
assert _c == 1, 'UB->GM DataCopyPad 桩锚点命中 %d 次（应 1）' % _c
rs.SHIMBASE = rs.SHIMBASE.replace(_OLD_STUB, _NEW_STUB)
print('[suite] UB->GM `DataCopyPad` 桩已换成 blockCount/stride 感知版（仅内存）')

# ---------------------------------------------------------------- ② 活性计数
rs.DECL = rs.DECL + (
    'static long long g_v2282_nek = 0;                        // 新路径（掩码域）执行次数\n'
    'static unsigned char g_v2282_core[64] = {0};             // 每核是否进过新路径\n'
    'static long long g_v2282_old = 0;                        // 旧 5-op 链执行次数（D=2 臂）\n'
)

rs.INJ = list(rs.INJ) + [
    # 新路径落地点（唯一）
    ('                            neMsk = true;',
     '                            neMsk = true;\n'
     '                            g_v2282_core[(unsigned)a.bid & 63u] = 1;\n'
     '                            __atomic_fetch_add(&g_v2282_nek, 1, __ATOMIC_RELAXED);'),
    # 旧链落地点（D=2 分支）—— 证明"没走新路径的格仍然烧旧链"，不是把它删空了
    ('                            Mul(tB, tB, tB, (uint32_t)w);',
     '                            __atomic_fetch_add(&g_v2282_old, 1, __ATOMIC_RELAXED);\n'
     '                            Mul(tB, tB, tB, (uint32_t)w);'),
]

rs.DUMP = rs.DUMP + r'''
namespace { struct V2282UbDump { ~V2282UbDump() {
    // UB 布局自检（**内核里的真常量**，不是手抄的镜像）：msk/msk2 基址必须 32 B 对齐，
    //   D=2 的 ubEnd 必须是 188928（那是 v2045 起钉死的静态断言值，本包不许动）。
    fprintf(stderr, "SORT ub3_mskB=%d ub3_oMK=%d ub3_al1=%d ub3_al2=%d ub3_ubEnd=%d ub3_m16=%d ub2_ubEnd=%d ub2_mskB=%d\n",
            (int)RadiusCsrUB<3>::mskB, (int)RadiusCsrUB<3>::oMK,
            (int)(RadiusCsrUB<3>::oMK & 31), (int)((RadiusCsrUB<3>::oMK + 512) & 31),
            (int)RadiusCsrUB<3>::ubEnd,
            (int)((((2560) + 15) >> 4) + 15) & ~15,
            (int)RadiusCsrUB<2>::ubEnd, (int)RadiusCsrUB<2>::mskB);
} } g_v2282_ubdump; }
'''

rs.DUMP = rs.DUMP + r'''
namespace { struct V2282Dump { ~V2282Dump() {
    long long nc = 0;
    for (int i = 0; i < 64; ++i) { if (g_v2282_core[i]) { ++nc; } }
    fprintf(stderr, "SORT nek=%lld ncore=%lld andw=%lld old=%lld\n",
            g_v2282_nek, nc, AscendC::g_v2282_and, g_v2282_old);
} } g_v2282_dump; }
'''

# ---------------------------------------------------------------- ③ 跑门禁
only_probe = '--only-probe' in sys.argv
rc = 0
if not only_probe:
    print('=' * 112)
    print('[v2282-suite] 桩已注入 And<uint16_t>（仅内存，冻结文件零改动）')
    print('=' * 112)
    rc = rs.main(['run_suite.py', PKG])
    print('[v2282-suite] 34 例结果 rc=%d（0 = RESULT: PASS）' % rc)

# ---- 判题真形状 c5 探针（n=60000 / m=5120 / D=3 / fp16 / k=64，bn=40）----
print('=' * 112)
print('[v2282-probe] 判题真形状 c5：n=60000 m=5120 D=3 fp16 k=64 bn=40')
exe, cdt = rs.build_exe(PKG, '_probe')
print('编译: OK  %.2f s' % cdt)

rows = []
for ign in (1, 0):
    for r in (2.0, 0.126):
        nm = 'v2282-c5-n60k-m5120-ign%d-r%s' % (ign, r)
        nm_short = 'c5-n60k-ign%d' % ign
        case = ab.case_of(nm_short, 60000, 5120, 3, 64, r, ign=bool(ign), dtype='f16',
                          seed=12345 + ign, bx=1, by=1, half=400)
        c = case[1]
        out = os.path.join(OUTD, 'probe_%s.txt' % nm)
        raw, err = ab.run(exe, c, out, 40)
        if raw is None:
            print('%-28s r=%-6s CRASH %s' % (nm, r, (err or '')[-300:]))
            rows.append((nm, r, False, {}))
            continue
        ok, msg, det = rs.cmp_gold(raw, c)
        st = rs.parse_all(err)
        print('%-28s r=%-6s %-5s csr=%-2d nek=%-5d ncore=%-2d andw=%-5d old=%-3d %s%s' % (
            nm, r, 'PASS' if ok else 'FAIL', st.get('csrok', 0), st.get('nek', 0),
            st.get('ncore', 0), st.get('andw', 0), st.get('old', 0), msg,
            ('  ' + det) if det else ''))
        rows.append((nm, r, ign, ok, st))

# D=2 的回退面：`DD==2` 走**旧** 5-op 链（本包只在 D=3 启用掩码域）⇒ `old>0 ∧ nek==0`
nm = 'v2282-d2-ign-old-chain'
case = ab.case_of(nm, 16385, 512, 2, 64, 6.0, ign=True, dtype='f32', seed=777,
                  bx=1, by=1, half=400)
c = case[1]
raw, err = ab.run(exe, c, os.path.join(OUTD, 'probe_%s.txt' % nm), 40)
if raw is None:
    print('%-28s CRASH %s' % (nm, (err or '')[-300:]))
    rows.append((nm, '-', 1, False, {}))
else:
    ok, msg, det = rs.cmp_gold(raw, c)
    st = rs.parse_all(err)
    print('%-28s %-6s %-5s csr=%-2d nek=%-5d ncore=%-2d andw=%-5d old=%-3d %s%s' % (
        nm, '(D=2)', 'PASS' if ok else 'FAIL', st.get('csrok', 0), st.get('nek', 0),
        st.get('ncore', 0), st.get('andw', 0), st.get('old', 0), msg,
        ('  ' + det) if det else ''))
    rows.append((nm, 'D2', 1, ok, st))

print('-' * 112)
bad = 0
for nm, r, ign, ok, st in rows:
    if not ok:
        bad += 1
        print('FAIL(golden) %s' % nm)
        continue
    if st.get('csrok', 0) not in (0, 40):
        bad += 1
        print('FAIL(csr)    %s  csrok=%d（应 40 或 0）' % (nm, st.get('csrok', 0)))
    if r == 'D2':
        # D=2 ⇒ 必须仍烧旧 5-op 链，且绝不碰新路径
        if st.get('old', 0) <= 0:
            bad += 1
            print('FAIL(old)    %s  D=2 的旧链一次没跑 ⇒ 说明 D=2 布局被改坏了' % nm)
        if st.get('nek', 0) != 0:
            bad += 1
            print('FAIL(D2new)  %s  D=2 竟然进了掩码域路径（msk2 会越界）' % nm)
        continue
    if st.get('csrok', 0) != 40:
        bad += 1
        print('FAIL(csr)    %s  40 核没全进 `RadiusGlobalCSR`（csrok=%d）⇒ 新路径零覆盖'
              % (nm, st.get('csrok', 0)))
    if ign != 1:
        # `ignSame=false` ⇒ 整段 `if (spOK && a.ignSame)` 都不进 ⇒ 新路径**应当**零执行
        if st.get('nek', 0) != 0:
            bad += 1
            print('FAIL(gate)   %s  ignSame=false 却进了新路径（%d 次）' % (nm, st.get('nek', 0)))
        continue
    if st.get('nek', 0) <= 0:
        bad += 1
        print('FAIL(path)   %s  新掩码域路径一次没跑' % nm)
    if st.get('ncore', 0) != 40:
        bad += 1
        print('FAIL(cover)  %s  进新路径的核数 %d != 40' % (nm, st.get('ncore', 0)))
    if st.get('andw', 0) <= 0:
        bad += 1
        print('FAIL(and)    %s  桩里的 `And` 一次没被调用' % nm)
print('探针: %d 例，%d 例不合格' % (len(rows), bad))
_last = rows[-1][4] if rows else {}
print('UB 布局自检（内核真常量）: D=3 mskB=%s oMK=%s align(msk)=%s align(msk2)=%s ubEnd=%s m16(w=2560)=%s'
      '  |  D=2 ubEnd=%s mskB=%s' % (
          _last.get('ub3_mskB'), _last.get('ub3_oMK'), _last.get('ub3_al1'),
          _last.get('ub3_al2'), _last.get('ub3_ubEnd'), _last.get('ub3_m16'),
          _last.get('ub2_ubEnd'), _last.get('ub2_mskB')))
if _last.get('ub2_ubEnd') != 188928 or _last.get('ub2_mskB') != 512:
    print('FAIL(ub)     D=2 的 UB 布局被动过（ubEnd/mskB 不是 188928/512）')
    bad += 1
if _last.get('ub3_al1') or _last.get('ub3_al2'):
    print('FAIL(ub)     msk/msk2 基址不是 32 B 对齐')
    bad += 1
if _last.get('ub3_ubEnd', 0) > 192 * 1024:
    print('FAIL(ub)     D=3 ubEnd=%d 超 188 KB' % _last.get('ub3_ubEnd'))
    bad += 1
print('RESULT: %s' % ('PASS' if (bad == 0 and rc == 0) else 'FAIL'))
sys.exit(0 if (bad == 0 and rc == 0) else 1)
