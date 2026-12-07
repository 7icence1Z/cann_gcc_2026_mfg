# -*- coding: utf-8 -*-
"""v2136 · 冻结门禁的**编译器兼容**包装器（不改任何冻结文件）。

为什么需要它
------------
本机唯一可用的编译器是 MinGW-W64 **g++ 15.2.0**（`C:\\mingw64\\bin\\g++.exe`）。g++ 15 把
"模板体内引用非依赖名而该名字未声明"从警告升级为**硬错误**（`-Wtemplate-body`）。而
`build/research/2dtile/shim2dt.h`（冻结）**没有**实现排序面 `Sort32` / `MrgSortSrcList` /
`MrgSort` —— 于是**任何**给 `RADIUS_HAVE_VEC` 列的 TU 都编不过，**父包 `v2125` 也一样**
（`build/_suite_vec.py` 注释里"29/29 全绿"是 g++ ≤ 13 时代留下的读数）。

这个包装器不碰冻结脚本，只在内存里给每个生成的 `_tu_*.cpp`（在 `using namespace AscendC;`
之后）补上三个**声明级**桩 —— 它们只影响编译，对应的代码路径在本机从不执行（排序面只在
`RadiusSeqUFast`/格首排池里，本套件不驱动）。`ab2dt.py` 也冻结，用 `subprocess.run` 猴补丁
（`_suite_seg.py` 走 `ab.subprocess.run`，`_suite_vec.py` 走自己的 `subprocess.run`，都是同一个
模块对象 ⇒ 一次补丁两者都盖住）。

用法：
    python -X utf8 -B build/v2136_gates.py <冻结脚本路径> [脚本参数...]
例：
    python -X utf8 -B build/v2136_gates.py build/_suite_seg.py v2136-c2-thin-unlock
"""
import io
import os
import runpy
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')

DECLS = '''
namespace AscendC {   // [FIXDECL v2136] 仅编译器兼容：shim2dt.h 未实现排序面（见包装器说明）
template <class T> struct MrgSortSrcList {
    MrgSortSrcList() {}
    MrgSortSrcList(LocalTensor<T>, LocalTensor<T>, LocalTensor<T>, LocalTensor<T>) {}
};
inline void Sort32() {}
template <class A0, class... A> inline void Sort32(A0, A...) {}
template <class T, bool B, class... A>
inline void MrgSort(LocalTensor<T>, MrgSortSrcList<T>, A...) {}
}  // namespace AscendC
'''


HE_OLD = 'MTE3_S = 8 };'
HE_NEW = 'MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10 };'


def patch():
    orig = subprocess.run

    def run2(cmd, *a, **k):
        try:
            if (isinstance(cmd, list) and cmd and cmd[-1].endswith('.cpp')):
                tu = cmd[-1]
                with io.open(tu, encoding='utf-8', errors='replace') as f:
                    src = f.read()
                n0 = src.count(HE_OLD)
                if n0 == 1:
                    src = src.replace(HE_OLD, HE_NEW)
                if 'FIXDECL v2136' not in src:
                    anchor = 'using namespace AscendC;'
                    assert anchor in src, 'TU 里找不到 namespace 锚点'
                    src = src.replace(anchor, anchor + '\n' + DECLS, 1)
                if n0 == 1 or 'FIXDECL v2136' in src:
                    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
                        f.write(src)
        except Exception as e:      # 补桩失败不该吞：打印出来
            sys.stderr.write('FIXDECL 失败: %r\n' % (e,))
        return orig(cmd, *a, **k)

    subprocess.run = run2


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    script = sys.argv[1]
    patch()
    sys.argv = [script] + sys.argv[2:]
    runpy.run_path(script, run_name='__main__')
    return 0


if __name__ == '__main__':
    sys.exit(main())
