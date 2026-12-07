# -*- coding: utf-8 -*-
"""造 `ops/radius/zz-t4set`：**只加计数器**，把 `RadiusTile4Scan` 里每个 `SetValue` 站点按行号分箱。

一次性仪器包（用完删）。不改任何语义：只在每个 `SetValue` 前 `++g_t4s[k]`，退出时打印。
父包 = `ops/radius/v2335-us4-fma`（md5 见 NOTES）。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-t4set')

# (父包行号, 该行必须含的片段, 插入位置, 插入文本)
SITES = [
    (1392, 'ix64.SetValue(e >> 1,', 'before', '++g_t4s[0];'),      # ix 表偶数位打包（每核一次）
    (1394, 'ix.SetValue(e, e * st);', 'before', '++g_t4s[1];'),    # ix 表尾
    (1413, 'qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));', 'before', '++g_t4s[2];'),  # 查询 y0 (fp16)
    (1414, 'qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));', 'before', '++g_t4s[3];'),  # 查询 y1 (fp16)
    (1417, 'qy0.SetValue((uint32_t)q, yf[0]);', 'before', '++g_t4s[4];'),   # 查询 y0 (fp32)
    (1418, 'qy1.SetValue((uint32_t)q, yf[1]);', 'before', '++g_t4s[5];'),   # 查询 y1 (fp32)
    (1469, 'c0.SetValue(e, GRID_FAR);', 'before', '++g_t4s[6];'),   # 末块空槽填 c0
    (1470, 'c1.SetValue(e, GRID_FAR);', 'before', '++g_t4s[7];'),   # 末块空槽填 c1
    (1565, 'poolc.SetValue((uint32_t)pos,', 'before', '++g_t4s[8];'),  # 命中池装配（逐命中）
    (1572, 'jm.SetValue((uint32_t)((uint32_t)qq * (MST >> 2) + nbi),', 'before', '++g_t4s[9];'),  # 位掩码写
]

NAMES = ['ix64打包(每核一次)', 'ix表尾', 'qy0(f16)', 'qy1(f16)', 'qy0(f32)', 'qy1(f32)',
         'c0空槽填', 'c1空槽填', '命中池装配', '位掩码jm']

CNT = '''// ======== [zz-t4set] SetValue 站点计数器（一次性仪器，用完删）========
#include <cstdio>
static long g_t4s[10] = {0,0,0,0,0,0,0,0,0,0};
static const char *const NAMETAB[10] = {@NAMETAB@};
struct T4SetDump {
    ~T4SetDump() {
        long tot = 0;
        for (int i = 0; i < 10; ++i) { tot += g_t4s[i]; }
        std::fprintf(stderr, "[SET] total=%ld\\n", tot);
        for (int i = 0; i < 10; ++i) {
            std::fprintf(stderr, "[SET] %d %ld %s\\n", i, g_t4s[i], NAMETAB[i]);
        }
    }
};
static T4SetDump g_t4setdump;
'''.replace('@NAMETAB@', ', '.join('"%s"' % n for n in NAMES))


def main():
    src = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    raw = io.open(src, 'rb').read()
    print('父包 kernel %d B md5 %s CRLF=%d'
          % (len(raw), hashlib.md5(raw).hexdigest(), raw.count(b'\r\n')))
    s = raw.decode('utf-8')
    L = s.split('\n')

    # 1) 只插计数器（自下而上，保证行号不漂）
    for ln, frag, where, text in sorted(SITES, key=lambda t: -t[0]):
        i = ln - 1
        assert frag in L[i], 'line %d: %r 不含 %r' % (ln, L[i][:90], frag)
        assert where == 'before'
        L.insert(i, text)
    s = '\n'.join(L)

    # 2) 计数器 + 退出 dump，必须落在 CORE 区内（build_exe 只抽这段）
    s = s.replace('// ======== [CORE-BEGIN] ========',
                  '// ======== [CORE-BEGIN] ========\n' + CNT, 1)
    assert 'T4SetDump' in s.split('// ======== [CORE-END]')[0]

    # 3) 复制整包、写回、体检验
    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp'):
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            io.open(d, 'w', encoding='utf-8', newline='\n').write(s)
        else:
            io.open(d, 'wb').write(io.open(os.path.join(SRC, rel), 'rb').read())
    out = io.open(os.path.join(DST, 'op_kernel/radius.cpp'), 'rb').read()
    assert out.count(b'\r\n') == 0, 'CRLF'
    print('zz-t4set kernel %d B md5 %s CRLF=%d  sites=%d'
          % (len(out), hashlib.md5(out).hexdigest(), out.count(b'\r\n'), len(SITES)))


if __name__ == '__main__':
    main()
