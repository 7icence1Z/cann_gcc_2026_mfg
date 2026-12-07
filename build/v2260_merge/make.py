# -*- coding: utf-8 -*-
"""v2260-c5c6-combo = v2258-c5-combo（D=3 wcap=2560 + c5 postS，v2221 系） + v2254-c6-bal4 的 c6 臂。

两处正交：
  A) ARM 块：从 v2254 的 `// ============ [v2228 · 唯一变量] c6 专属…` 到 `// ============ [v2023]`
     整段 16.9 KB 原样搬到 v2258 的同名分节标记之前（noinline 函数体自带局部 UB 布局，与 v2258 的臂互不干扰）。
  B) HOOK：`Process()` 里在 `if constexpr (!SMALL_US && USE_CSR) {` 之前加一段
     `if constexpr (!SMALL_US) { !fp16 && off==0 && d==2 => RadiusC6XWin }`，让 c6 不再依赖 host 的 `USE_CSR` 实例。

用法：python -B build\\v2260_merge\\make.py
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2258-c5-combo')
DON = os.path.join(ROOT, 'ops', 'radius', 'v2254-c6-bal4')
OUT = os.path.join(ROOT, 'ops', 'radius', 'v2260-c5c6-combo')

MA = '// ============ [v2228'
MB = '// ============ [v2023]'
USE = '    if constexpr (!SMALL_US && USE_CSR) {'

HOOK = (
    '    // [v2260] c6 臂的调用点**搬出 `USE_CSR` 实例**：host 的 `csr_shaped` 与臂自己的入场门是两套\n'
    '    //   独立谓词，任何一条不同形都会让 40 核 ms 档静默退回旧路（T83：183.070 us 与基线逐 us 相同）。\n'
    '    if constexpr (!SMALL_US) {\n'
    '        constexpr bool kIsFp16b = (sizeof(DT_X) == 2u);\n'
    '        if (!kIsFp16b && off == 0 && td_.d == 2u) {\n'
    '            if (RadiusC6XWin<2, false>(args_, DevSyncAll{})) { return; }\n'
    '        }\n'
    '    }\n'
)


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def main():
    src_k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    don_k = os.path.join(DON, 'op_kernel', 'radius.cpp')
    b, a = rd(src_k), rd(don_k)

    ia, ib = a.find(MA), a.find(MB, a.find(MA))
    assert ia > 0 and ib > ia, 'ARM 切片锚点失效'
    arm = a[ia:ib]
    # [体积] 四文件红线 390000：只删本包新加的 `[v2254]` 纯注释行（逻辑一行不动）。
    _lines = arm.split('\n')
    _keep = [l for l in _lines if not (l.lstrip().startswith('//') and '[v2254]' in l)]
    arm = '\n'.join(_keep)
    print('注释精简 %d B（%d 行）' % (len(a[ia:ib]) - len(arm), len(_lines) - len(_keep)))
    assert 'bool RadiusC6XWin' in arm and arm.count('WholeReduceMax') >= 2
    assert arm.count(MA) == 1 and MB not in arm

    ib2 = b.find(MB)
    assert ib2 > 0, 'v2258 的 RadiusGlobalCSR 分节标记缺失'
    assert b.count('RadiusC6XWin') == 0 and b.count(MA) == 0, 'v2258 已含 c6 臂？'
    assert b.count(USE) == 1, 'USE_CSR 块锚点 %d' % b.count(USE)
    iu = b.find(USE)
    ioff = b.find('const int64_t off =')
    assert 0 < ioff < iu, 'off 定义不在 hook 之前（%d/%d）' % (ioff, iu)
    assert b.count('td_.d') >= 2 and b.count('struct DevSyncAll') == 1

    b = b[:ib2] + arm + b[ib2:]
    iu = b.find(USE)
    b = b[:iu] + HOOK + b[iu:]
    assert b.count('RadiusC6XWin<2, false>') == 1, '调用点数量 %d' % b.count('RadiusC6XWin<2, false>')
    assert 'if constexpr (!SMALL_US)' in b

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    with io.open(os.path.join(OUT, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(b)

    tot = 0
    for rel in (r'op_host\radius.cpp', r'op_kernel\tiling_key_radius.h',
                r'op_kernel\radius_tiling.h', r'op_kernel\radius.cpp'):
        p = os.path.join(OUT, rel)
        raw = open(p, 'rb').read()
        tot += len(raw)
        crlf = raw.count(b'\r\n')
        assert crlf == 0, '%s CRLF=%d' % (rel, crlf)
        print('%-34s %7d B' % (rel, len(raw)))
    print('四文件合计 = %d B（红线 390000，余 %d）' % (tot, 390000 - tot))
    import hashlib
    kp = os.path.join(OUT, 'op_kernel', 'radius.cpp')
    print('kernel md5', hashlib.md5(open(kp, 'rb').read()).hexdigest(), 'lines', rd(kp).count('\n'))
    print('arm bytes', len(arm))
    return 0 if tot < 390000 else 1


if __name__ == '__main__':
    sys.exit(main())
