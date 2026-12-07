# -*- coding: utf-8 -*-
"""`zz-t4all`：**全量** `SetValue` 分箱（v2474 血统），用于 c6 形状的箱② 判死。

动机（lead 2026-12-04 19:1x）：箱② 在 c3 上是 22 144 = 346×64/查询；若 c6 也按 64/查询，
则 c6 每核 381×64 = 24 384 次 × 7.4 cyc ≈ 180 442 cyc ≈ **113 µs** > c6 实测 186.677 的一半
⇒ 必须先判死“c6 上箱② 到底跑多少次”，不许用模型代替。

⚠️ 本脚本同时回答一个**更要紧的问题**：`v2335`/`v2474` 的 L1241 位于
`#if defined(FPGATE_LAND)` 的**本地门禁 shim 块**里（`AscendC::Cast(int64←int32)` 的本地替身），
本地门禁构建 `run_suite.py` L220 **总是** `#define FPGATE_LAND 8` ⇒ 那 64 次/查询
**可能只是 shim 的仿真代价，判题机上根本不存在**（真机走 CANN 头里的真 `Cast`，一条向量指令）。
⇒ 输出把站点分成 `SHIM`（FPGATE_LAND 块内）与 `KERN`（真机也编）两类，并分别求和。

手法：对**每一个** `.SetValue(` 站点，把 `++g_lc[k];` 插到**所在语句的开头**
（同行 `{`/`;`/`}` 之后；否则行首缩进处）⇒ 单行 for 里的调用按真实迭代次数计，语义不变。
用完删除。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-t4all')

CNT = '''// ======== [zz-t4all] 全量 SetValue 分箱（一次性仪器，用完删）========
#include <cstdio>
static long g_lc[@N@] = {@INIT@};
static const int g_lcln[@N@] = {@LNS@};
static const int g_lcsh[@N@] = {@SHS@};   // 1 = 落在 FPGATE_LAND 本地 shim 块内（判题机不编）
struct T4AllDump {
    ~T4AllDump() {
        long all = 0, sh = 0, kn = 0;
        for (int i = 0; i < @N@; ++i) {
            all += g_lc[i];
            if (g_lcsh[i]) { sh += g_lc[i]; } else { kn += g_lc[i]; }
        }
        std::fprintf(stderr, "[SETL] total=%ld shim=%ld kern=%ld\\n", all, sh, kn);
        for (int i = 0; i < @N@; ++i) {
            if (g_lc[i] != 0) {
                std::fprintf(stderr, "[SETL] %s L%d = %ld\\n", g_lcsh[i] ? "SHIM" : "KERN", g_lcln[i], g_lc[i]);
            }
        }
    }
};
static T4AllDump g_t4alldump;
'''


def main():
    src = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    s = io.open(src, encoding='utf-8', newline='').read()
    L = s.split('\n')

    # 1) 找 FPGATE_LAND 块的行区间（行号 1-based）
    shim_lo, shim_hi = None, None
    for i, l in enumerate(L):
        if l.strip() == '#if defined(FPGATE_LAND)' and shim_lo is None:
            shim_lo = i + 1
        elif shim_lo is not None and shim_hi is None and l.strip() == '#endif' and i + 1 > shim_lo + 3:
            shim_hi = i + 1
    assert shim_lo and shim_hi, 'FPGATE_LAND 块未找到'

    sites = [i + 1 for i, l in enumerate(L) if '.SetValue(' in l]
    assert len(sites) >= 90, len(sites)

    # 2) 逐个站点就地插入计数（**从后往前**，避免行号漂移）
    for k, ln in sorted(enumerate(sites), key=lambda t: -t[1]):
        i = ln - 1
        line = L[i]
        j = line.find('.SetValue(')
        assert j > 0, 'line %d 未找到 SetValue' % ln
        p = max(line.rfind('{', 0, j), line.rfind(';', 0, j), line.rfind('}', 0, j))
        cnt = '++g_lc[%d];' % k
        if p >= 0:
            L[i] = line[:p + 1] + ' ' + cnt + line[p + 1:]
        else:
            q = len(line) - len(line.lstrip())
            L[i] = line[:q] + cnt + ' ' + line[q:]

    body = (CNT.replace('@N@', str(len(sites)))
               .replace('@INIT@', ', '.join(['0'] * len(sites)))
               .replace('@LNS@', ', '.join(str(x) for x in sites))
               .replace('@SHS@', ', '.join('1' if shim_lo <= x <= shim_hi else '0' for x in sites)))
    s = '\n'.join(L)
    s = s.replace('// ======== [CORE-BEGIN] ========',
                  '// ======== [CORE-BEGIN] ========\n' + body, 1)
    assert 'T4AllDump' in s.split('// ======== [CORE-END]')[0]

    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp'):
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            io.open(d, 'w', encoding='utf-8', newline='\n').write(s)
        else:
            io.open(d, 'wb').write(io.open(os.path.join(SRC, rel), 'rb').read())
    out = io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'rb').read()
    assert out.count(b'\r\n') == 0
    nsh = sum(1 for x in sites if shim_lo <= x <= shim_hi)
    print('zz-t4all kernel %d B md5 %s CRLF=%d sites=%d (SHIM %d / KERN %d)  shim块=L%d-L%d'
          % (len(out), hashlib.md5(out).hexdigest(), out.count(b'\r\n'), len(sites), nsh, len(sites) - nsh,
             shim_lo, shim_hi))
    print('SHIM 站点行号:', [x for x in sites if shim_lo <= x <= shim_hi])


if __name__ == '__main__':
    main()
