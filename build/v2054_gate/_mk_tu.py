# -*- coding: utf-8 -*-
"""把某个 kernel 源文件拼成 `T` 列（`SMALL_US = true` = 判题 µs 实例）可执行。

⚠️ 为什么必须自己拼：冻结的 `build/_suite_vec.py` 只覆盖 ms 实例，且**不含排序族桩**
（`MrgSort` / `Sort32` 未声明）⇒ 在 v2053 这一类含 CSR 排序模块的包上**编不过**（父包也一样，
已在 `build/v2054_gate/_suite_vec_control_v2053.log` 留有对照读数）。拼法与
`build/v2035_us4_body/suite_us4_sort.py` L100-192 逐字一致。
"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(ROOT, 'build')
OUTD = os.path.join(HERE, '_mech')
os.makedirs(OUTD, exist_ok=True)

_spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(BUILD, 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)

with io.open(os.path.join(BUILD, 'v1997_sort32', 'shim1997.h'), encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 排序族桩')
_j = _s32.index('Cast 三族补充')
_CAST2 = '\n'.join([
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {',
    '    ++g_n_vec; (void)rm;',
    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
    '}',
]) + '\n'
_sb = _CAST2 + _s32[_i:_j]
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
_sb += """
template <typename T, bool isSetMask = true>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementCountList[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint8_t repeatTimes) {
    MrgSort4Info p;
    for (int32_t k = 0; k < 4; ++k) { p.elementLengths[k] = elementCountList[k]; }
    p.validBit = validBit; p.repeatTimes = repeatTimes; p.ifExhaustedSuspension = false;
    MrgSort<T>(dst, srcList, p);
    for (int32_t k = 0; k < 4; ++k) { sortedNum[k] = elementCountList[k]; }
}
"""
SORT_STUB = ('\n// ---- [v2035] 排序族桩 ----\nnamespace AscendC {\n'
             'template <typename T>\n'
             'inline long long ShimUbOff(const LocalTensor<T> &t) {\n'
             '    return (long long)(reinterpret_cast<const char *>(t.p)'
             ' - reinterpret_cast<const char *>(g_vec_ub));\n'
             '}\n' + _sb + '\n}\n')
with io.open(ab.SHIM, encoding='utf-8') as _f:
    SORT_SHIM = _f.read() + SORT_STUB


def compose(tag, kernel):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    old = '        RadiusRunRange<DD, FP16>(a);'
    assert drv.count(old) == 1, '驱动里 1 参调用不是恰好 1 处'
    drv = drv.replace(old, '        RadiusRunRange<DD, FP16, true>(a);')
    core = ab.SIM.extract_core(kernel)
    parts = ['// auto %s col=T' % tag, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             SORT_SHIM, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s_T.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_T.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s T' % tag)
    print('  编译 OK: %s_T.exe' % tag)
    return exe
