# -*- coding: utf-8 -*-
"""生成 `build/v2035_us4_body/suite_us4_sort.py`：
   = `build/us4_break5/_suite_us4.py` 逐字复制，只把 `compose()` 里的 shim 换成
   「`shim2dt.h` + v1932 排序族桩」（拼法逐字抄 `build/v2032_csr_sortpool/test_csr40.py` L239-263）。

   为什么必须这么做（**不是**为了绕过门禁）：
   v2032b 血统的内核里带 CSR 排池（`Sort32` + 两级 `MrgSort`），而 `build/research/2dtile/shim2dt.h`
   **没有**排序模型 ⇒ B/T 两列在纯 `_suite_us4.py` 下**编译不过**（父包 v2032b 同样不过，
   见 2026-11-29 23:5x 实跑记录）。这属于既有仪器缺口，父包作者是用 `test_csr40.py` 补桩验的。
   本脚本沿用同一补桩，对**父包与子包都跑**，结果才可比。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'build', 'us4_break5', '_suite_us4.py')
DSTDIR = os.path.join(ROOT, 'build', 'v2035_us4_body')
DST = os.path.join(DSTDIR, 'suite_us4_sort.py')

with io.open(SRC, encoding='utf-8', newline='') as f:
    src = f.read()

BLOCK = '''
# ===== [v2035] 排序族补桩（拼法逐字抄 build/v2032_csr_sortpool/test_csr40.py L239-263）=====
_S32 = os.path.join(ROOT, 'build', 'v1997_sort32', 'shim1997.h')
with io.open(_S32, encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 排序族桩')
_j = _s32.index('Cast 三族补充')          # 尾部 Cast 重载 shim2dt 已有，不能重复引入
_CAST2 = '\\n'.join([
    '// [v2035] 补一条 `Cast(float<-int32)`（shim2dt 只有 half<->float；逐字抄 v1932 尾段）',
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {',
    '    ++g_n_vec; (void)rm;',
    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
    '}',
]) + '\\n'
_sb = _CAST2 + _s32[_i:_j]
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
#   v1932 的桩只有 **`MrgSort4Info` 三参版**，而 v2032 血统的内核调的是**官方六参版**
#   `MrgSort<T,false>(dst, srcList, elementCountList[4], sortedNum[4], validBit, repeatTimes)`
#   ⇒ 这里按官方六参口径补一条转发重载（语义 = 三参版，`sortedNum` 输出各源"已取用"数）。
#   ⚠️ 它**不是** v1932 的原文，是本包为"让父包血统能编译"而补的；本包 69 条用例里 CSR 臂
#   由 `if constexpr (!SMALL_US && USE_CSR)` 关着（三列都 USE_CSR=false）⇒ 运行期调用数恒 0。
_MRG6 = """
template <typename T, bool isSetMask = true>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementCountList[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint8_t repeatTimes) {
    MrgSort4Info p;
    for (int32_t k = 0; k < 4; ++k) { p.elementLengths[k] = elementCountList[k]; }
    p.validBit = validBit;
    p.repeatTimes = repeatTimes;
    p.ifExhaustedSuspension = false;
    MrgSort<T>(dst, srcList, p);
    for (int32_t k = 0; k < 4; ++k) { sortedNum[k] = elementCountList[k]; }
}
"""
_sb = _sb + _MRG6
SORT_STUB = (
    '\\n// ---- [v2035] 排序族桩（逐字摘自 build/v1932_sort32/shim_sort32.h）'
    ' + 它依赖的 UB 偏移 helper ----\\n'
    'namespace AscendC {\\n'
    'template <typename T>\\n'
    'inline long long ShimUbOff(const LocalTensor<T> &t) {\\n'
    '    return (long long)(reinterpret_cast<const char *>(t.p)'
    ' - reinterpret_cast<const char *>(g_vec_ub));\\n'
    '}\\n' + _sb + '\\n}\\n')
with io.open(ab.SHIM, encoding='utf-8') as _f:
    SORT_SHIM = _f.read() + SORT_STUB


'''

R1_OLD = 'def compose(col):'
R1_NEW = BLOCK + 'def compose(col):'
R2_OLD = """    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
"""
R2_NEW = '    shim = SORT_SHIM     # [v2035] = ab.SHIM + 排序族桩（见文件头说明）\n'
R3_OLD = "OUTD = os.path.join(BUILD, 'us4_break5', '_suite_us4')"
R3_NEW = "OUTD = os.path.join(BUILD, 'v2035_us4_body', '_out')"

for old, new in ((R1_OLD, R1_NEW), (R2_OLD, R2_NEW), (R3_OLD, R3_NEW)):
    assert src.count(old) == 1, (src.count(old), old[:40])
    src = src.replace(old, new)

os.makedirs(DSTDIR, exist_ok=True)
with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)
print('wrote', DST, len(src.encode('utf-8')), 'B')
