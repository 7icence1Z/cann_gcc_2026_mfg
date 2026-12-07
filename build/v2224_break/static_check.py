# -*- coding: utf-8 -*-
"""v2224-c6-break 静态红线 + 逐行差异账（只读，不写任何包）。

判定项：
  ① 4 文件体积 < 390000 B、CRLF 恒 0、workspace[0] = 0；
  ② host / tiling / tiling_key 三个文件与血统包 **逐字节相同**（md5 相等）；
  ③ kernel 与血统包的**逐行差异恰好 14 行**，且每行都是预登记的常量对；
  ④ `noinline` 5 处、`SyncAll` 18 处（与血统包同一组行，一字不动）、无 PRINTF/printf/getenv；
  ⑤ 新形态的 32 B 对齐（按 lane / 字节显式算）。
"""
import hashlib
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2220-harvest-pack')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2224-c6-break')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

# 预登记：14 行差异（旧 -> 新）
#   顺序 = 行号升序（L3123 起的 Tb=8 体，再到 L3155 起的 Tb=4 体）
EXPECT = [
    ('for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }',
     'for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }'),
    ('Mul(d2b, d2b, d2b, 4096u);', 'Mul(d2b, d2b, d2b, 2048u);'),
    ('for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }',
     'for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 256u], c1, -y1v[t], 256u); }'),
    ('Mul(ttb, ttb, ttb, 4096u);', 'Mul(ttb, ttb, ttb, 2048u);'),
    ('Add(d2b, d2b, ttb, 4096u);', 'Add(d2b, d2b, ttb, 2048u);'),
    ('CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);',
     'CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);'),
    ('mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selvV[t]);',
     'mkbu[(uint32_t)(t * 8)], true, 256u, {1, 1, 0, 0}, selvV[t]);'),
    ('for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }',
     'for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }'),
    ('Mul(d2b, d2b, d2b, 2048u);', 'Mul(d2b, d2b, d2b, 1024u);'),
    ('for (int32_t t = 0; t < 4; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }',
     'for (int32_t t = 0; t < 4; ++t) { Adds(ttb[t * 256u], c1, -y1v[t], 256u); }'),
    ('Mul(ttb, ttb, ttb, 2048u);', 'Mul(ttb, ttb, ttb, 1024u);'),
    ('Add(d2b, d2b, ttb, 2048u);', 'Add(d2b, d2b, ttb, 1024u);'),
    ('CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);',
     'CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 1024u);'),
    ('mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selv4[t]);',
     'mkbu[(uint32_t)(t * 8)], true, 256u, {1, 1, 0, 0}, selv4[t]);'),
]
BAD = 0


def chk(cond, msg):
    global BAD
    print('  %s  %s' % ('OK  ' if cond else 'FAIL', msg))
    if not cond:
        BAD += 1


def md5(path):
    return hashlib.md5(io.open(path, 'rb').read()).hexdigest()


def main():
    print('=' * 100)
    print('[v2224-c6-break] 静态红线 + 逐行差异账')
    print('=' * 100)
    tot = 0
    for f in FILES:
        b = io.open(os.path.join(DST, f), 'rb').read()
        tot += len(b)
        chk(len(b) < 390000 and b.count(b'\r\n') == 0,
            '%-30s %7d B  CRLF=%d  md5 %s' % (f, len(b), b.count(b'\r\n'),
                                              hashlib.md5(b).hexdigest()))
    chk(tot < 390000, '4 文件合计 %d B  < 390000（余 %d）' % (tot, 390000 - tot))

    print('-- ② 三个文件逐字节相同（唯一变量只该落在 kernel）')
    for f in FILES:
        if f == 'op_kernel/radius.cpp':
            continue
        chk(md5(os.path.join(SRC, f)) == md5(os.path.join(DST, f)), '%s 与血统包 md5 相同' % f)

    print('-- ③ kernel 逐行差异账')
    a = io.open(os.path.join(SRC, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read().split('\n')
    b = io.open(os.path.join(DST, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read().split('\n')
    chk(len(a) == len(b), '行数相同 %d == %d' % (len(a), len(b)))
    dif = [(i, a[i], b[i]) for i in range(min(len(a), len(b))) if a[i] != b[i]]
    chk(len(dif) == len(EXPECT), '差异行数 %d == 预登记 %d' % (len(dif), len(EXPECT)))
    for (i, oa, ob), (ea, eb) in zip(dif, EXPECT):
        ok = (oa.strip() == ea and ob.strip() == eb)
        chk(ok, 'L%-5d %s' % (i + 1, ('%-52s -> %s' % (oa.strip()[:52], ob.strip()[:44]))))

    print('-- ④ 全局形态计数（必须与血统包一致）')
    tb = '\n'.join(b)
    ta = '\n'.join(a)
    for pat, name in [(r'syncAll\s*\(|SyncAll', 'syncAll()/SyncAll'), (r'__attribute__\(\(noinline\)\)', 'noinline'),
                      (r'PRINTF|printf|getenv', 'PRINTF/printf/getenv')]:
        na, nb = len(re.findall(pat, ta)), len(re.findall(pat, tb))
        if name.startswith('PRINTF'):
            chk(nb == 0, '%s 出现 %d 次（必须 0）' % (name, nb))
        else:
            chk(na == nb, '%s %d == %d' % (name, nb, na))
    # SyncAll 行必须逐字相同（含缩进）⇒ 仍在同一最外层作用域
    sa = [l for l in a if 'SyncAll' in l]
    sb = [l for l in b if 'SyncAll' in l]
    chk(sa == sb, 'SyncAll 的 18 行逐字相同 ⇒ 作用域未变')
    hs = io.open(os.path.join(DST, 'op_host/radius.cpp'), encoding='utf-8', newline='').read()
    chk('currentWorkspace[0] = 0;' in hs, 'host: currentWorkspace[0] = 0;')
    # AICore 禁 unsigned<->浮点：差异行里不得出现 (float)( 新形态
    chk(all('(float)(' not in ob for _i, _oa, ob in dif), '差异行未引入 (float)( 强转')

    print('-- ⑤ 32 B 对齐（新形态显式算）')
    chk((256 * 4) % 32 == 0, 'd2b/ttb 槽步 256 lane = 1024 B，32 B 整倍数')
    chk((8 * 256 * 4) % 32 == 0, '8 槽 2048 lane = 8192 B，32 B 整倍数')
    chk((8 * 32) % 32 == 0, '掩码字步 t*8 word = 32 B，GatherMask 掩码基址 32 B 对齐')
    chk((256 + 7) // 8 == 32, '掩码计数 256 bit = 32 B（整字节，无半字节写）')
    chk(256 % 64 == 0, 'lane 数 256 / 1024 / 2048 均 64 lane 对齐')
    print('=' * 100)
    print('RESULT: %s' % ('PASS' if BAD == 0 else 'FAIL（%d 项）' % BAD))
    return 0 if BAD == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
