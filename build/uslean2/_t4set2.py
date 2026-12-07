# -*- coding: utf-8 -*-
"""`zz-t4set2`：在 `zz-t4set`（Tile4 内 10 个站点）之外，再把**共享路径**上的 `SetValue` 站点按行分箱。

为什么需要第二轮：`STAT set=67 435`，Tile4 自己 10 个站点只解释 45 331 ⇒ **22 104 次落在 Tile4 之外的函数里**
（行写 / 并列填充 / 计数）。不把这 22 104 分箱，「可向量化占比」的分母就是错的。

手法：对选中的行，把 `X.SetValue(` 就地改成 `(++g_rs[k], X.SetValue(`（逗号表达式，语义不变），
这样**单行 for 里的多次调用也按真实次数计**。仍然只加计数、不改语义。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-t4set2')

T4 = [
    (1392, '.SetValue(', 'before', '++g_t4s[0];'),
    (1394, '.SetValue(', 'before', '++g_t4s[1];'),
    (1413, '.SetValue(', 'before', '++g_t4s[2];'),
    (1414, '.SetValue(', 'before', '++g_t4s[3];'),
    (1417, '.SetValue(', 'before', '++g_t4s[4];'),
    (1418, '.SetValue(', 'before', '++g_t4s[5];'),
    (1469, '.SetValue(', 'before', '++g_t4s[6];'),
    (1470, '.SetValue(', 'before', '++g_t4s[7];'),
    (1565, '.SetValue(', 'before', '++g_t4s[8];'),
    (1572, '.SetValue(', 'before', '++g_t4s[9];'),
]

# 共享路径候选（按"Tile4 会走、GridScan 不走"的顺序挑）：行写 / 并列填充 / 计数 / 拷贝助手
RES = [1241, 1245, 1257, 1762, 1789, 1795, 1865, 1866, 1872, 1883,
       2078, 2083, 3420, 3421, 5319, 5332, 5335]

CNT = '''// ======== [zz-t4set2] SetValue 分箱（一次性仪器，用完删）========
#include <cstdio>
static long g_t4s[10] = {0,0,0,0,0,0,0,0,0,0};
static long g_rs[@N@] = {@INIT@};
static const int  g_rsln[@N@] = {@LNS@};
struct T4SetDump2 {
    ~T4SetDump2() {
        long t4 = 0, rs = 0;
        for (int i = 0; i < 10; ++i) { t4 += g_t4s[i]; }
        std::fprintf(stderr, "[SETT] tile4=%ld\\n", t4);
        for (int i = 0; i < 10; ++i) {
            std::fprintf(stderr, "[SETT] t4 %d = %ld\\n", i, g_t4s[i]);
        }
        for (int i = 0; i < @N@; ++i) { rs += g_rs[i]; }
        std::fprintf(stderr, "[SETR] shared=%ld\\n", rs);
        for (int i = 0; i < @N@; ++i) {
            if (g_rs[i] != 0) { std::fprintf(stderr, "[SETR] L%d = %ld\\n", g_rsln[i], g_rs[i]); }
        }
    }
};
static T4SetDump2 g_t4set2dump;
'''


def main():
    src = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    s = io.open(src, encoding='utf-8', newline='').read()
    L = s.split('\n')

    for ln, frag, where, text in sorted(T4, key=lambda t: -t[0]):
        i = ln - 1
        assert frag in L[i], 'line %d: %r' % (ln, L[i][:90])
        L.insert(i, text)

    # 共享站点：就地包逗号表达式（行号此时因插入而漂，改用内容定位）
    nres = len(RES)
    for k, ln in enumerate(RES):
        i = ln - 1 + sum(1 for t in T4 if t[0] <= ln)   # 加上已插入在它上方/同行的计数器行数
        line = L[i]
        j = line.find('.SetValue(')
        assert j > 0, 'line %d 未找到 SetValue' % ln
        # 把 `++g_rs[k];` 插到**所在语句的开头**（同行 `{` / `;` / `}` 之后；否则行首缩进处），
        # 这样单行 for 里的调用按真实迭代次数计。
        p = max(line.rfind('{', 0, j), line.rfind(';', 0, j), line.rfind('}', 0, j))
        cnt = '++g_rs[%d];' % k
        if p >= 0:
            L[i] = line[:p + 1] + ' ' + cnt + line[p + 1:]
        else:
            q = len(line) - len(line.lstrip())
            L[i] = line[:q] + cnt + ' ' + line[q:]

    s = '\n'.join(L)
    body = CNT.replace('@N@', str(nres)).replace('@INIT@', ', '.join(['0'] * nres)).replace('@LNS@', ', '.join(str(x) for x in RES))
    s = s.replace('// ======== [CORE-BEGIN] ========',
                  '// ======== [CORE-BEGIN] ========\n' + body, 1)
    assert 'T4SetDump2' in s.split('// ======== [CORE-END]')[0]

    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp'):
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            io.open(d, 'w', encoding='utf-8', newline='\n').write(s)
        else:
            io.open(d, 'wb').write(io.open(os.path.join(SRC, rel), 'rb').read())
    out = io.open(os.path.join(DST, 'op_kernel/radius.cpp'), 'rb').read()
    assert out.count(b'\r\n') == 0
    print('zz-t4set2 kernel %d B md5 %s CRLF=%d t4=%d res=%d'
          % (len(out), hashlib.md5(out).hexdigest(), out.count(b'\r\n'), len(T4), nres))


if __name__ == '__main__':
    main()
