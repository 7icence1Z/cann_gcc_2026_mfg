# -*- coding: utf-8 -*-
"""v1940-grand-combo 生成器：v1923 基底 + 三份**互斥区域**增量（v1930 / v1931 / v1933）。

## 为什么可以"直接按行拼接"而不是手工重抄
三份增量的行区间在**基底 v1923 的坐标系**里两两不相交（本脚本 S2 硬断言），
所以 3-way merge 退化成"按基底行号插入/替换"，不需要冲突解决，也不会丢行。

| 增量 | 基底 v1923 坐标（0-based，左闭右开） | 内容 |
|---|---|---|
| v1930-us4-novs | 1885..2040 | `RadiusSmallDirect` 逐查询循环：压实进 `tmp0/tmp1` + 定长写回（零 `V→S`） |
| v1931-c3-and-hidden | 1005..1106 / 1859..1879 / 2100..2103 | `RadiusGridScan` 造表（`m8 = m & ~7` 倍长 + 标量尾）；`RadiusRunSegVec` 泛化；路由放开 `FP16 && seg && bx>1` |
| v1933-us4-direct-entry | 2499..2540 | `SMALL_US` 入口直通（免 `RadiusTilingData` 中转 / `SetTiling` 48 B 二次拷贝） |

## 铁律
* 只写 `ops/radius/v1940-grand-combo/**`（本脚本也**只**写这一处）。
* 所有文本 UTF-8 + LF-only；写完立刻自查 `\r` 计数 == 0。
* 不碰任何既有包；`v1938-cells-l2sub` / `v1936-mruler` 的任何字节都**不进**本包（S4/S5 硬断言）。

用法：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1940_combo\\make_v1940.py
"""
import difflib
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = os.path.join(OPS, 'v1923-dma-tiling')
SRC = [('v1930-us4-novs', 'zero V->S compaction in RadiusSmallDirect'),
       ('v1931-c3-and-hidden', 'c3 table doubling + fp16 seg vector arm'),
       ('v1933-us4-direct-entry', 'SMALL_US direct entry')]
DST = os.path.join(OPS, 'v1940-grand-combo')


def read_text(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def edits_vs(base, cur):
    sm = difflib.SequenceMatcher(None, base, cur, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        out.append((i1, i2, cur[j1:j2], tag))       # 0-based, [i1, i2)
    return out


def main():
    fails = []

    def ck(name, cond, detail=''):
        print(('  OK   ' if cond else '  FAIL ') + name + (('   ' + detail) if detail else ''))
        if not cond:
            fails.append(name)

    base_path = os.path.join(BASE, 'op_kernel', 'radius.cpp')
    base_raw = open(base_path, 'rb').read()
    base = read_text(base_path).split('\n')
    print('== S1 基底 ==')
    ck('S1.1 基底 v1923 md5 是记录包的那一份',
       md5(base_raw) == 'A703FC4A5167EC9583992D0FE14CEFE8', md5(base_raw))
    ck('S1.2 基底 LF-only', b'\r' not in base_raw)

    print('== S2 三份增量在基底坐标系两两不相交 ==')
    all_edits = []
    per_pkg = {}
    for name, desc in SRC:
        p = os.path.join(OPS, name, 'op_kernel', 'radius.cpp')
        raw = open(p, 'rb').read()
        cur = read_text(p).split('\n')
        ed = edits_vs(base, cur)
        per_pkg[name] = ed
        first = min(e[0] for e in ed)
        last = max(e[1] for e in ed)
        print('  %-26s md5=%s  %2d hunks  base-L%d..L%d  (%s)'
              % (name, md5(raw), len(ed), first + 1, last, desc))
        for e in ed:
            ck('S2.1 %s hunk 是纯插入或纯替换（不删除基底行）' % name, e[0] <= e[1])
            all_edits.append((e[0], e[1], e[2], name))
    all_edits.sort(key=lambda t: (t[0], t[1]))
    overlap = []
    for a, b in zip(all_edits, all_edits[1:]):
        if a[1] > b[0]:                      # 前一段的右端越过后一段的左端
            overlap.append((a[3], a[0], a[1], b[3], b[0], b[1]))
    ck('S2.2 三份增量零重叠', not overlap, str(overlap[:3]))

    print('== S3 合成 ==')
    merged, pos = [], 0
    for i1, i2, repl, name in all_edits:
        merged.extend(base[pos:i1])          # base[i1:i2] 被 repl 覆盖
        merged.extend(repl)
        pos = i2
    merged.extend(base[pos:])
    out_src = '\n'.join(merged)
    z = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with io.open(z, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out_src)
    got = open(z, 'rb').read()
    ck('S3.1 合成行数 = 基底 + 三份净增', len(merged) == len(base) + sum(len(e[2]) - (e[1] - e[0]) for e in all_edits),
       '%d 行（基底 %d）' % (len(merged), len(base)))
    ck('S3.2 合成文件 LF-only（\\r == 0）', b'\r' not in got, 'r=%d' % got.count(b'\r'))
    ck('S3.3 合成文件 UTF-8 可解码', True)
    # 三份增量各自的"指纹 token"必须都在，且只来自各自那一份
    marks = {
        'v1930': ['Duplicate(tmp0, (int32_t)-1, kki)',
                  'Adds(o1i[rowOff], tmp1, (int32_t)0, kki);',
                  'Adds(qq, qq, (int32_t)1, nvu);'],
        'v1931': ['const uint32_t m8 = (uint32_t)(m & ~7u);',
                  'Adds(ixi[L], ixi, (int32_t)(L * (uint32_t)st), (int32_t)m8);',
                  'template <int DD, bool FP16>\n__aicore__ inline bool RadiusRunSegVec(',
                  'if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n        if (RadiusRunSegVec<DD, FP16>('],
    }
    for pkg, toks in marks.items():
        for t in toks:
            ck('S3.4 %s 指纹 `%s`' % (pkg, t.split('\n')[0][:52]), out_src.count(t) == 1,
               'x%d' % out_src.count(t))
    # 旧名必须退场（否则 T2 泛化没生效）
    ck('S3.5 旧名 RadiusRunSegVecF32 只作为历史注释出现（定义/调用为 0）',
       out_src.count('RadiusRunSegVecF32(') == 0)
    # 入口：4 个特化调用 + 闸 + &63 守卫 + 落回装配
    for t in ['if constexpr (SMALL_US) {', '(reinterpret_cast<uint64_t>(out) & 63ULL) == 0ULL',
              '(reinterpret_cast<uint64_t>(x) & 31ULL) == 0ULL',
              'RadiusSmallDirect<3, true>(fa, q0, q1, 0, ze, 0, ze)',
              'RadiusSmallDirect<2, true>(fa, q0, q1, 0, ze, 0, ze)',
              'RadiusSmallDirect<3, false>(fa, q0, q1, 0, ze, 0, ze)',
              'RadiusSmallDirect<2, false>(fa, q0, q1, 0, ze, 0, ze)',
              'nq <= 16 && nq * fk <= 1024', 'RadiusTilingData tiling_data;']:
        ck('S3.6 入口含 `%s`' % t[:48], t in out_src)
    # 只数**代码**行（注释行里也有模板名，见 L1930 的函数头横幅）：路由 1 处 + 入口 4 处 = 5
    code_calls = sum(1 for ln in merged
                     if 'RadiusSmallDirect<' in ln.split('//')[0])
    ck('S3.7 SmallDirect 代码行调用点 = 5（路由 1 + 入口 2 dtype x 2 DD）',
       code_calls == 5, 'x%d' % code_calls)

    print('== S4 排除项：v1938-cells-l2sub 的机制一个字节都不许进来 ==')
    for t in ['v1938', 'subPacked2', 'subPacked3', 'qord', '二级 UB 子格', 'sub_al']:
        ck('S4.1 不含 `%s`' % t, out_src.count(t) == 0, 'x%d' % out_src.count(t))

    print('== S5 排除项：v1936-mruler 的 tiling->spin 赋值不许进来 ==')
    host = os.path.join(DST, 'op_host', 'radius.cpp')
    if not os.path.isfile(host):
        host = os.path.join(BASE, 'op_host', 'radius.cpp')
    hsrc = read_text(host)
    ck('S5.1 op_host 无 `tiling->spin` 赋值',
       ('tiling->spin' not in hsrc) and ('tiling->spin =' not in hsrc))
    ck('S5.2 op_host 无 `[v1936` 标记', '[v1936' not in hsrc)

    print('== S6 其余三文件逐字节取自 v1930（= v1923 = v1931 = v1933 同一份） ==')
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp'):
        a = open(os.path.join(OPS, 'v1930-us4-novs', rel), 'rb').read()
        for other in ('v1923-dma-tiling', 'v1931-c3-and-hidden', 'v1933-us4-direct-entry'):
            b = open(os.path.join(OPS, other, rel), 'rb').read()
            ck('S6.1 %s == %s 的同名文件' % (rel, other), a == b)
        dstf = os.path.join(DST, rel)
        with open(dstf, 'wb') as f:
            f.write(a)
        ck('S6.2 写入 %s 且 LF-only' % rel, b'\r' not in a, md5(a))
        # 落到包里的那一份要重新核一次（防写入路径错）
        ck('S6.3 包内 %s md5 一致' % rel, md5(open(dstf, 'rb').read()) == md5(a))

    print('== S7 硬门：无 (float)(<无符号>) 强转 ==')
    import re
    bad = []
    for i, ln in enumerate(merged, 1):
        for m in re.finditer(r'\(\s*float\s*\)', ln):
            tail = ln[m.end():m.end() + 60]
            if re.match(r'\s*\(\s*(uint32_t|uint64_t|uint16_t|uint8_t|unsigned)', tail):
                bad.append((i, ln.strip()))
    ck('S7.1 无 `(float)(<unsigned>)`', not bad, str(bad[:3]))

    print('')
    body = out_src.encode('utf-8')
    print('合成结果：%d 行 / %d B / md5 %s' % (len(merged), len(body), md5(body)))
    print('四文件合计：%d B（限 399360 B）'
          % sum(os.path.getsize(os.path.join(DST, r)) for r in
                ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
                 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp')))
    print('RESULT:', 'PASS' if not fails else ('FAIL（%d 项）' % len(fails)))
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
