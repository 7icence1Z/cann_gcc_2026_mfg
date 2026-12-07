# -*- coding: utf-8 -*-
"""生成 `build/v2035_us4_body/suite_seg_sort.py`：`build/_suite_seg.py`（冻结，不改）的**排序族可编译**克隆。

   为什么需要克隆：`build/_suite_seg.py` 用 `ab.SHIM`（`build/research/2dtile/shim2dt.h`），该 shim
   **不含 `Sort32` / `MrgSort`** ⇒ v2032b 血统的 B 态（`SMALL_US=false`，含 CSR 排序池）编不过。
   这是**父包就有的既有断裂**，与本发无关（已在父包复现）。

   做法与 `_v2035_mksuite.py` 逐字同构：把 `compose()` 里的 `ab.SHIM` 读换成排序族桩，
   桩体取 `shim1997.h` 的排序族段（带 `MrgSortSrcList` 四参构造）+ 我们自撰的六参 `MrgSort` 转发。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'build', '_suite_seg.py')
DST = os.path.join(ROOT, 'build', 'v2035_us4_body', 'suite_seg_sort.py')

SORT_STUB = r"""
# ===== 排序族桩（**本地仿真专用**；判题机用真 CANN 头文件，本桩不上传）=====
_S32 = os.path.join(HERE, 'v1997_sort32', 'shim1997.h')
with io.open(_S32, encoding='utf-8') as _f:
    _s32 = _f.read()
_a = _s32.index('// [v1932] 排序族桩')
_b = _s32.index('Cast 三族补充')
_S32_TAIL = '''
    //  [v2035] 六参 `MrgSort` 转发（真头文件形态；本桩上游只有三参 `MrgSort4Info` 版）
    template <typename T, bool isSetMask = true>
    inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                        const uint16_t elementCountList[4], uint32_t sortedNum[4],
                        uint16_t validBit, uint8_t repeatTimes) {
        MrgSort4Info info;
        for (int k = 0; k < 4; ++k) info.elementLengths[k] = elementCountList[k];
        info.validBit = validBit;
        info.repeatTimes = (uint16_t)repeatTimes;
        info.ifExhaustedSuspension = false;
        MrgSort<T>(dst, srcList, info);
        for (int k = 0; k < 4; ++k) sortedNum[k] = (uint32_t)elementCountList[k];
    }
    }
    '''
SORT_SHIM = (
    'namespace AscendC {\n'
    '// [v2035] 本地 shim 缺的 float<-int32 `Cast`（真头文件里有）\n'
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count) {\n'
    '    for (int32_t i = 0; i < count; ++i) dst.SetValue((uint32_t)i, (float)src.GetValue((uint32_t)i));\n'
    '}\n'
    #  [v2035] `ShimUbOff` 定义在 splice 段**之前**（`shim2dt.h` 完全没有）⇒ 这里补一个惰性版；
    #  `ShimViol`/`g_viol` 在 splice 段**之内**，不重复定义。
    'template <typename T> inline long long ShimUbOff(const LocalTensor<T> &) { return 0LL; }\n'
    + _s32[_a:_b].replace('static ', 'static thread_local ') + _S32_TAIL
)
"""


def main():
    s = io.open(SRC, encoding='utf-8').read()
    old = "    with io.open(ab.SHIM, encoding='utf-8') as f:\n        shim = f.read()\n"
    assert s.count(old) == 1, s.count(old)
    #   保留父 shim 的一切实测计数器（`drv.cpp` 会打印 18 个 `g_*` 符号），只在尾部**追加**排序族。
    s = s.replace(old, "    with io.open(ab.SHIM, encoding='utf-8') as f:\n"
                       "        shim = f.read() + SORT_SHIM\n")
    old2 = "OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_seg')"
    assert s.count(old2) == 1
    s = s.replace(old2, "OUTD = os.path.join(HERE, 'v2035_us4_body', '_segout')")
    old3 = 'HERE = os.path.dirname(os.path.abspath(__file__))'
    assert s.count(old3) == 1
    s = s.replace(old3, 'HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))')
    anchor = 'def compose('
    assert s.count(anchor) == 1
    s = s.replace(anchor, SORT_STUB.strip('\n') + '\n\n\n' + anchor)
    io.open(DST, 'w', encoding='utf-8', newline='\n').write(s)
    print('wrote', DST, os.path.getsize(DST), 'B')


main()
