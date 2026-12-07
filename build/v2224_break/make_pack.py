# -*- coding: utf-8 -*-
"""v2224-c6-break 生成器：从 v2220-harvest-pack 复制，只改 **c6 快路早退预扫窗口 512 -> 256**。

唯一变量（具体到行）：`RadiusUbDirect` 里 `Tb=8 / Tb=4` 两个批量预扫体的 14 个常量：
  `d2b/ttb` 槽步 `512u -> 256u`、宽链 `4096u/2048u -> 2048u/1024u`、
  `GatherMask` 掩码字步 `t*16 -> t*8` 与 `maskCount 512u -> 256u`。
语义等价性（可证）：命中集不变 —— 快路标记仍然只在「[0,W) 内已有 >= k 个命中」时置位，
而那 k 个命中在扫描序上就是最终答案的前 k 个；W 变小只会让**更多**查询落进慢路阶梯，
慢路阶梯（T2/T3/兜底）本来就**从 0 重扫**（`nm0` 只记阶梯自己扫过的 512 块，与快路窗口无关）
⇒ 输出逐位不变，改变的只有「快路单次宽链要过多少 lane」。

只写本包目录；不动任何既有包。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2220-harvest-pack')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2224-c6-break')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# (旧, 新) 逐行；每条必须在全文件里恰好命中 1 次。
#   ⚠️ 顺序：先改 Tb=4（2048u 档），再改 Tb=8（4096u 档），否则 Tb=8 改完会与 Tb=4 的原文撞车。
PATCHES = [
    # ---- Tb = 4 批量预扫（L3149-3179）----
    ('            for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }',
     '            for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }'),
    ('            Mul(d2b, d2b, d2b, 2048u);',
     '            Mul(d2b, d2b, d2b, 1024u);'),
    ('            for (int32_t t = 0; t < 4; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }',
     '            for (int32_t t = 0; t < 4; ++t) { Adds(ttb[t * 256u], c1, -y1v[t], 256u); }'),
    ('            Mul(ttb, ttb, ttb, 2048u);',
     '            Mul(ttb, ttb, ttb, 1024u);'),
    ('            Add(d2b, d2b, ttb, 2048u);',
     '            Add(d2b, d2b, ttb, 1024u);'),
    ('            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);',
     '            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 1024u);'),
    ('                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selv4[t]);',
     '                           mkbu[(uint32_t)(t * 8)], true, 256u, {1, 1, 0, 0}, selv4[t]);'),
    # ---- Tb = 8 批量预扫（L3117-3148）----
    ('            for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }',
     '            for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }'),
    ('            Mul(d2b, d2b, d2b, 4096u);',
     '            Mul(d2b, d2b, d2b, 2048u);'),
    ('            for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }',
     '            for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 256u], c1, -y1v[t], 256u); }'),
    ('            Mul(ttb, ttb, ttb, 4096u);',
     '            Mul(ttb, ttb, ttb, 2048u);'),
    ('            Add(d2b, d2b, ttb, 4096u);',
     '            Add(d2b, d2b, ttb, 2048u);'),
    ('            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);',
     '            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);'),
    ('                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selvV[t]);',
     '                           mkbu[(uint32_t)(t * 8)], true, 256u, {1, 1, 0, 0}, selvV[t]);'),
]


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    if os.path.isdir(DST):
        print('删除上次残留: %s' % DST)
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    raw = io.open(kp, 'rb').read()
    assert b'\r\n' not in raw, 'CRLF 非 0'
    t = raw.decode('utf-8')
    print('源 kernel: %d B md5 %s' % (len(raw), md5(raw)))
    for old, new in PATCHES:
        c = t.count(old)
        assert c == 1, '锚点命中 %d 次: %r' % (c, old[:80])
        t = t.replace(old, new)
    out = t.encode('utf-8')
    assert b'\r\n' not in out
    io.open(kp, 'wb').write(out)
    print('新 kernel: %d B md5 %s  (Δ %+d B)' % (len(out), md5(out), len(out) - len(raw)))
    tot = 0
    for d, _dn, fn in os.walk(DST):
        for f in sorted(fn):
            p = os.path.join(d, f)
            b = io.open(p, 'rb').read()
            tot += len(b)
            print('  %-28s %8d B  CRLF=%d' % (os.path.relpath(p, DST), len(b),
                                              b.count(b'\r\n')))
    print('4 文件合计: %d B  (< 390000, 余 %d)' % (tot, 390000 - tot))


if __name__ == '__main__':
    main()
