# -*- coding: utf-8 -*-
"""v2201-c6-pfx128 生成器：v2192 全文 + 只替换 `RadiusUbDirect` 的早退预扫段。

唯一变量（一处语义量）：早退预扫窗口 `B1: 512 -> 256` 且批宽 `TB: 8 -> 16`。
原本设计是「`kk <= 16` -> `B1 = 128 / TB = 32`、`kk > 16` -> `B1 = 256 / TB = 16`」，
但官方 `GatherMask` 文档要求自定义掩码的**掩码 LocalTensor 起始地址 32 B 对齐**：
`B1 = 128` 时每查询 128 bit = 16 B，`mkbu[t * 4]` 的字节偏移 `t * 16` 在奇数 `t` 上只有
16 B 对齐 => 真机必炸 ACL 507035。故按 32 B 对齐直接回落成**纯 `B1 = 256 / TB = 16`**
（`mkbu[t * 8]` 恒 32 B 对齐，16 x 256 = 4096 lane 正好铺满 `d2b`/`ttb`/`mkb8`）。

用法：python -X utf8 -B build/v2201_make.py
"""
import difflib
import hashlib
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

PAR = 'ops/radius/v2192-ms-tail3del'
PKG = 'ops/radius/v2201-c6-pfx128'
FILES = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

PAR_MD5 = {
    'op_kernel/radius.cpp': ('5322c8ba22d5aabc3f5ebc92d5e326d6', 314556),
    'op_host/radius.cpp': ('3a9117f4cbec71b55c9dc38203abcd38', 22801),
    'op_kernel/radius_tiling.h': ('1036a15004028cf2b3069319c56a7618', 1562),
    'op_kernel/tiling_key_radius.h': ('afada4ae46bf3485043760dd0bd40bde', 3430),
}

# ---- 旧块 A：L3114..L3148（注释 + 8 宽 512 档主循环）----
OLD_A = '''        //   ===== [v2000 · 唯一变量] `Tb = 8` 批量 512 档早退**预扫** =====
        uint32_t fastMask = 0u;
        int64_t qb = 0;
        for (; qb + 8 <= gn; qb += 8) {
            float y0v[8], y1v[8];
            for (int32_t t = 0; t < 8; ++t) {
                y0v[t] = yi.GetValue((uint32_t)((qb + t) * DD));
                y1v[t] = yi.GetValue((uint32_t)((qb + t) * DD + 1));
            }
            for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, 4096u);
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < 8; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);
            PipeBarrier<PIPE_V>();
            //   ===== [v2031 · P1a] `GatherMask` **直接落盘 `rowJ`**，用 `selv` 取代 `tmp8` 哨兵 =====
            uint64_t selvV[8];
            for (int32_t t = 0; t < 8; ++t) { selvV[t] = 0; }
            for (int32_t t = 0; t < 8; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selvV[t]);
            }
            PipeBarrier<PIPE_ALL>();   // 8 条查询**共用**这 1 次 V→S（v1987 每条 1 次 / v1994 每 4 条 1 次）
            uint32_t bmask = 0u;
            for (int32_t t = 0; t < 8; ++t) {
                if (selvV[t] >= (uint64_t)kk32) { bmask |= (1u << (uint32_t)t); }
            }
            fastMask |= (bmask << (uint32_t)qb);
        }
'''

NEW_A = '''        //   ===== [v2201 · 唯一变量] `Tb = 16` 批量 256 档早退**预扫** =====
        //   设计原式是「`kk <= 16` -> `B1 = 128 / TB = 32`；`kk > 16` -> `B1 = 256 / TB = 16`」，
        //   但 `B1 = 128` 在本臂的掩码布局上**不可能 32 B 对齐**（见 NOTES §3 对齐审计）：
        //   每查询 128 bit = 16 B => `mkbu[t * 4]` 的字节偏移是 `t * 16`，奇数 `t` 只到 16 B，
        //   而官方 `GatherMask` 要求自定义掩码的掩码 LocalTensor **起始地址 32 B 对齐** =>
        //   奇数槽真机必炸 ACL 507035。故按「不赌 16 B 对齐」直接取纯 `B1 = 256`：
        //   每查询 256 bit = 32 B、`mkbu[t * 8]` 恒 32 B 对齐，16 x 256 = 4096 lane
        //   正好铺满 `d2b` / `ttb` / `mkb8` => **零新增 UB、零新增 `Duplicate`**。
        uint32_t fastMask = 0u;
        int64_t qb = 0;
        for (; qb + 16 <= gn; qb += 16) {
            float y0v[16], y1v[16];
            for (int32_t t = 0; t < 16; ++t) {
                y0v[t] = yi.GetValue((uint32_t)((qb + t) * DD));
                y1v[t] = yi.GetValue((uint32_t)((qb + t) * DD + 1));
            }
            for (int32_t t = 0; t < 16; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, 4096u);
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < 16; ++t) { Adds(ttb[t * 256u], c1, -y1v[t], 256u); }
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, 4096u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);
            PipeBarrier<PIPE_V>();
            //   ===== [v2031 · P1a] `GatherMask` **直接落盘 `rowJ`**，用 `selv` 取代 `tmp8` 哨兵 =====
            uint64_t selvV[16];
            for (int32_t t = 0; t < 16; ++t) { selvV[t] = 0; }
            for (int32_t t = 0; t < 16; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 8)], true, 256u, {1, 1, 0, 0}, selvV[t]);
            }
            PipeBarrier<PIPE_ALL>();   // 16 条查询**共用**这 1 次 V→S（v1987 每条 1 次 / v1994 每 4 条 1 次）
            uint32_t bmask = 0u;
            for (int32_t t = 0; t < 16; ++t) {
                if (selvV[t] >= (uint64_t)kk32) { bmask |= (1u << (uint32_t)t); }
            }
            fastMask |= (bmask << (uint32_t)qb);
        }
'''

# ---- 旧块 B：L3149..L3179（4 宽 512 档尾循环）----
OLD_B = '''        for (; qb + 4 <= gn; qb += 4) {
            float y0v[4], y1v[4];
            for (int32_t t = 0; t < 4; ++t) {
                y0v[t] = yi.GetValue((uint32_t)((qb + t) * DD));
                y1v[t] = yi.GetValue((uint32_t)((qb + t) * DD + 1));
            }
            for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 512u], c0, -y0v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, 2048u);
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < 4; ++t) { Adds(ttb[t * 512u], c1, -y1v[t], 512u); }
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, 2048u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, 2048u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);
            PipeBarrier<PIPE_V>();
            uint64_t selv4[4];
            for (int32_t t = 0; t < 4; ++t) { selv4[t] = 0; }
            for (int32_t t = 0; t < 4; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selv4[t]);
            }
            PipeBarrier<PIPE_ALL>();
            uint32_t bmask4 = 0u;
            for (int32_t t = 0; t < 4; ++t) {
                if (selv4[t] >= (uint64_t)kk32) { bmask4 |= (1u << (uint32_t)t); }
            }
            fastMask |= (bmask4 << (uint32_t)qb);
        }
'''


def _mk_tail(width, lens):
    """8 宽 / 4 宽尾循环的生成：`lens` = (Mul 长度, CompareScalar 长度)。"""
    v = 'selv%d' % width
    b = 'bmask%d' % width
    w = width
    L = []
    L.append('        for (; qb + %d <= gn; qb += %d) {' % (w, w))
    L.append('            float y0v[%d], y1v[%d];' % (w, w))
    L.append('            for (int32_t t = 0; t < %d; ++t) {' % w)
    L.append('                y0v[t] = yi.GetValue((uint32_t)((qb + t) * DD));')
    L.append('                y1v[t] = yi.GetValue((uint32_t)((qb + t) * DD + 1));')
    L.append('            }')
    L.append('            for (int32_t t = 0; t < %d; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }' % w)
    L.append('            PipeBarrier<PIPE_V>();')
    L.append('            Mul(d2b, d2b, d2b, %du);' % lens[0])
    L.append('            PipeBarrier<PIPE_V>();')
    L.append('            for (int32_t t = 0; t < %d; ++t) { Adds(ttb[t * 256u], c1, -y1v[t], 256u); }' % w)
    L.append('            PipeBarrier<PIPE_V>();')
    L.append('            Mul(ttb, ttb, ttb, %du);' % lens[0])
    L.append('            PipeBarrier<PIPE_V>();')
    L.append('            Add(d2b, d2b, ttb, %du);' % lens[0])
    L.append('            PipeBarrier<PIPE_V>();')
    L.append('            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, %du);' % lens[1])
    L.append('            PipeBarrier<PIPE_V>();')
    L.append('            uint64_t %s[%d];' % (v, w))
    L.append('            for (int32_t t = 0; t < %d; ++t) { %s[t] = 0; }' % (w, v))
    L.append('            for (int32_t t = 0; t < %d; ++t) {' % w)
    L.append('                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,')
    L.append('                           mkbu[(uint32_t)(t * 8)], true, 256u, {1, 1, 0, 0}, %s[t]);' % v)
    L.append('            }')
    L.append('            PipeBarrier<PIPE_ALL>();')
    L.append('            uint32_t %s = 0u;' % b)
    L.append('            for (int32_t t = 0; t < %d; ++t) {' % w)
    L.append('                if (%s[t] >= (uint64_t)kk32) { %s |= (1u << (uint32_t)t); }' % (v, b))
    L.append('            }')
    L.append('            fastMask |= (%s << (uint32_t)qb);' % b)
    L.append('        }')
    return '\n'.join(L) + '\n'


NEW_B = _mk_tail(8, (2048, 2048)) + _mk_tail(4, (1024, 1024))


def md5b(path):
    st = os.stat(path)
    return hashlib.md5(open(path, 'rb').read()).hexdigest(), st.st_size


def rd(path):
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(path, text):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def fail(msg):
    sys.stderr.write('[v2201] FAIL: %s\n' % msg)
    raise SystemExit(2)


def main():
    # ---- 0) 父包四文件 md5 断言（防止血统漂移）----
    for rel in FILES:
        m, sz = md5b(os.path.join(ROOT, PAR, rel))
        em, esz = PAR_MD5[rel]
        if m != em or sz != esz:
            fail('父包 %s md5/size 变了: %s/%d != %s/%d' % (rel, m, sz, em, esz))
    print('[v2201] 父包 4 文件 md5/size 全对（%d B）' % sum(v[1] for v in PAR_MD5.values()))

    # ---- 1) 建目录并复制 ----
    dst = os.path.join(ROOT, PKG)
    if not os.path.abspath(dst).startswith(os.path.abspath(os.path.join(ROOT, 'ops', 'radius', 'v2201'))):
        fail('拒绝操作非 v2201 目录: ' + dst)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(os.path.join(dst, 'op_kernel'))
    os.makedirs(os.path.join(dst, 'op_host'))
    for rel in FILES:
        shutil.copy2(os.path.join(ROOT, PAR, rel), os.path.join(dst, rel))
    # 另三个文件逐字节调查（copy2 已保证，仍断言一次）
    for rel in FILES[1:]:
        a = open(os.path.join(ROOT, PAR, rel), 'rb').read()
        b = open(os.path.join(dst, rel), 'rb').read()
        if a != b:
            fail('复制失真: ' + rel)
    print('[v2201] 已复制 4 文件到 %s' % PKG)

    # ---- 2) 只替换预扫段两块 ----
    kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
    src = rd(kp)
    if src.count('\r') != 0:
        fail('父包 kernel 含 CR')
    for tag, old, new in (('A', OLD_A, NEW_A), ('B', OLD_B, NEW_B)):
        c = src.count(old)
        if c != 1:
            fail('锚点 %s 出现 %d 次（须恰 1 次）' % (tag, c))
        src = src.replace(old, new, 1)
    wr(kp, src)
    print('[v2201] 预扫段已替换（B1: 512 -> 256，TB: 8 -> 16，新增 8 宽尾批）')

    # ---- 3) 断言：三个文件逐字节不变 / 无 CR / 总体积 ----
    for rel in FILES[1:]:
        a = open(os.path.join(ROOT, PAR, rel), 'rb').read()
        b = open(os.path.join(dst, rel), 'rb').read()
        if a != b:
            fail('非预期改动: ' + rel)
    total = 0
    for rel in FILES:
        p = os.path.join(dst, rel)
        raw = open(p, 'rb').read()
        if raw.count(b'\r') != 0:
            fail('%s CRLF/CR 非零: %d' % (rel, raw.count(b'\r')))
        total += len(raw)
    if total >= 390000:
        fail('4 文件合计 %d B 越过 390 000 B 红线' % total)

    # ---- 4) hunk 审计：改动必须全部落在预扫段（父包 L3114..L3179）----
    a = rd(os.path.join(ROOT, PAR, 'op_kernel', 'radius.cpp')).split('\n')
    b = rd(kp).split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    hunks = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        hunks.append((tag, i1 + 1, i2, j1 + 1, j2))
    lo, hi = 3114, 3179
    for tag, i1, i2, j1, j2 in hunks:
        if not (lo <= i1 and i2 <= hi):
            fail('改动越界: %s 父包 L%d..L%d（允许 %d..%d）' % (tag, i1, i2, lo, hi))
    print('[v2201] hunk 审计 OK：%d 个 hunk，全部在父包 L%d..L%d' % (len(hunks), lo, hi))

    # ---- 5) 静态不变量（红线）----
    txt = rd(kp)
    for bad in ('And<uint8_t>', 'And<int32_t>', 'Or<uint16_t>', 'Muls<int32_t>',
                'Duplicate<int64_t>', 'Select(', 'RoundMode::CAST_FLOOR'):
        if bad in txt:
            fail('禁用原语出现: ' + bad)
    n_nl = txt.count('__attribute__((noinline))')
    if n_noinline_mismatch(n_nl):
        fail('noinline 计数 %d != 5' % n_nl)
    if 'GetWorkspaceSizes' in txt:
        pass  # workspace 在 host 侧，由 verify 检查
    # 新增的尺寸自检：mkbu 步长必须是 8 个字（32 B）
    if txt.count('mkbu[(uint32_t)(t * 8)]') != 3:
        fail('`mkbu[t * 8]` 应恰 3 处（主 + 尾 8 + 尾 4）')
    if txt.count('t * 256u') != 6:
        fail('`t * 256u` 应恰 6 处（d2b/ttb 各 3 个循环）')

    print('[v2201] RESULT OK kernel=%d B 4-file=%d B' % (len(open(kp, 'rb').read()), total))
    for rel in FILES:
        m, sz = md5b(os.path.join(dst, rel))
        print('  %-34s %s %7d B' % (rel, m, sz))


def n_noinline_mismatch(n):
    return n != 5


if __name__ == '__main__':
    main()
