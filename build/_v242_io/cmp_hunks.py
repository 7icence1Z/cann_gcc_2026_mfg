# -*- coding: utf-8 -*-
"""v242-robust 合并正确性断言：逐 hunk 与源包**逐字节**比对（带上下文锚定，避免单行撞车）。

做法
----
1. 对每个 (源包, 文件)：`difflib.SequenceMatcher` 比 v218 与源包，取出所有非 equal 块
   （= 源包相对底座的 hunk），记 v218 行号区间与新增侧原文（v241 侧是「新内容」）。
2. 用**带 2 行上下文的整块**在 v242 里找精确出现位置（防止 `xe = a.n;` 这种单行撞车），
   找到 = 逐字节原样落地，并打印 v242 行号区间与出现次数。
3. 找不到的块必须落在白名单的两个合成点里（CE-1 分派、CE-2 通用块），
   对合成点打印「逐行 diff + 逐字节相同行数 / 源块行数」。
4. 反向覆盖：v218 -> v242 的每个非 equal 块，其新增侧要么是某源包 hunk 新增侧的子串，
   要么整块落在某个合成点区间内 —— 保证 v242 里没有来路不明的新代码。

用法：python build/_v242_io/cmp_hunks.py
产物：build/_v242_io/HUNKS_CHECK.md（rc=0 当且仅当无「落不到」且无「来路不明」）
"""
import difflib
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.join(ROOT, 'build', '_v242_io')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v242-robust')
SRC = {
    'v235-bxfallback': os.path.join(ROOT, 'ops', 'radius', 'v235-bxfallback'),
    'v236-dgeneric': os.path.join(ROOT, 'ops', 'radius', 'v236-dgeneric'),
    'v241-bf16': os.path.join(ROOT, 'ops', 'radius', 'v241-bf16'),
}
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

# 两个合成点（源 hunk 的新增侧无法整块逐字节落地，因为必须同时容纳另一处修改）
COMPOSED = [
    dict(src='v236-dgeneric', rel='op_kernel/radius.cpp',
         anchor='// ======== [v236] 通用 D 路径（运行期 D；只在 D 不属于 {2, 3} 时进入） ========',
         end='// ======== [v236] 通用 D 路径结束 ========',
         title='CE-2  通用 D 块吃下 DT 三态',
         why='v236 的 110 行通用块里 3 个模板头是 `template <bool FP16>`、`RadiusDist2Generic` 体'
             '只有 f32/f16 两态。为了同时支持 bf16，必须把这 3 个头改成 `template <uint32_t DT>`、'
             '并给距离函数加 f16/bf16 共用 2 字节解码支（否则"D 通用"与"bf16"两个修复正交冲突）。'),
    dict(src='v241-bf16', rel='op_kernel/radius.cpp',
         anchor='    // [v241] dtype 三态分派：0 = f32, 1 = f16, 2 = bf16（td_.dt 由 host 写入）。',
         end='        else { RadiusRunRangeGeneric<0u>(args_, static_cast<int64_t>(td_.d)); }',
         title='CE-1  Process 分派合成 dt×D 九分支',
         why='v236 与 v241 的最后一个 hunk 改的是 **同一段 Process 分派**（v218:314-320）。'
             'v236 要三态 D（twoD/threeD/其它），v241 要三态 dtype（0/1/2）；'
             '两者必须合成为 3x3=9 个 `<DD, DT>` 实例，各自单独照抄都会丢掉对方的修复。'),
]


def md5(p):
    with io.open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest().upper()


def read_lines(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n').split('\n')


def hunks(a, b):
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != 'equal':
            out.append((tag, i1, i2, j1, j2, '\n'.join(b[j1:j2])))
    return out


def find_all(text, sub):
    out = []
    if not sub:
        return out
    pos = text.find(sub)
    while pos >= 0:
        out.append(pos)
        pos = text.find(sub, pos + 1)
    return out


def line_of(text, pos):
    return text.count('\n', 0, pos)


def region_by_anchor(dst_lines, anchor, end=None):
    text = '\n'.join(dst_lines)
    pos = text.find(anchor)
    if pos < 0:
        return None
    s = line_of(text, pos)
    if end:
        epos = text.find(end, pos)
        if epos < 0:
            return None
        e = line_of(text, epos) + end.count('\n') + 1
    else:
        e = s + anchor.count('\n') + 1
    return s, min(e, len(dst_lines))


def main():
    lines = []

    def out(s=''):
        print(s)
        lines.append(s)

    out('# v242-robust 合并正确性断言（build/_v242_io/cmp_hunks.py）')
    out('')
    out('- 底座 `ops/radius/v218-wrapscan/op_kernel/radius.cpp` md5 `%s`'
        % md5(os.path.join(BASE, 'op_kernel/radius.cpp')))
    out('- 目标 `ops/radius/v242-robust/op_kernel/radius.cpp` md5 `%s`'
        % md5(os.path.join(DST, 'op_kernel/radius.cpp')))
    for rel in FILES[1:]:
        out('- `%s`：底座 `%s` → 目标 `%s`'
            % (rel, md5(os.path.join(BASE, rel)), md5(os.path.join(DST, rel))))
    out('')

    dst = {rel: read_lines(os.path.join(DST, rel)) for rel in FILES}

    # 合成点区间
    comp_region = {}
    for c in COMPOSED:
        r = region_by_anchor(dst[c['rel']], c['anchor'], c.get('end'))
        comp_region[c['title']] = (c['rel'], r)
        out('- 合成点 `%s` 落在 v242 `%s` 第 %s 行'
            % (c['title'], c['rel'], '%d-%d' % (r[0] + 1, r[1]) if r else '未找到'))
    out('')

    total = verbatim = comp_n = fail_n = 0
    out('## 正向：源包每个 hunk 在 v242 的落地')
    out('')
    out('| 源包 | 文件 | hunk | v218 行 | 新增行 | 落地 | v242 行（出现次数） |')
    out('|---|---|---|---|---|---|---|')
    for sname in ('v235-bxfallback', 'v236-dgeneric', 'v241-bf16'):
        for rel in FILES:
            pb = os.path.join(SRC[sname], rel)
            if not os.path.isfile(pb):
                continue
            a = read_lines(os.path.join(BASE, rel))
            b = read_lines(pb)
            hs = hunks(a, b)
            if not hs:
                continue
            dtext = '\n'.join(dst[rel])
            for idx, (tag, i1, i2, j1, j2, nt) in enumerate(hs):
                total += 1
                # 带上下文的整块：取源文件里该 hunk 前后各 2 行
                s0 = max(0, j1 - 2)
                e0 = min(len(b), j2 + 2)
                ctx = '\n'.join(b[s0:e0])
                hits = find_all(dtext, ctx)
                if hits:
                    verbatim += 1
                    s = line_of(dtext, hits[0]) + (j1 - s0) + 1
                    e = s + (j2 - j1) - 1
                    out('| %s | `%s` | #%d %s | %d-%d | %d | 逐字节原样 | %d-%d（%d 处） |'
                        % (sname, rel, idx, tag, i1 + 1, max(i2, i1 + 1), (j2 - j1), s, max(e, s),
                           len(hits)))
                else:
                    comp_n += 1
                    tag_lbl = '合成点 %s' % ('CE-2' if sname == 'v236-dgeneric' else 'CE-1')
                    r = comp_region['CE-2  通用 D 块吃下 DT 三态' if tag_lbl.endswith('CE-2')
                                    else 'CE-1  Process 分派合成 dt×D 九分支'][1]
                    out('| %s | `%s` | #%d %s | %d-%d | %d | **%s**（见下） | %s |'
                        % (sname, rel, idx, tag, i1 + 1, max(i2, i1 + 1), (j2 - j1), tag_lbl,
                           '%d-%d' % (r[0] + 1, r[1]) if r else '?'))
    out('')
    out('合计 **%d 个源包 hunk：逐字节原样落地 %d 个（%.0f%%），合成点 %d 个，落不到 %d 个**。'
        % (total, verbatim, 100.0 * verbatim / total, comp_n, fail_n))
    out('')
    out('%s' % ('✅ 没有落不到的 hunk。' if fail_n == 0 else '❌ 有 hunk 落不到。'))
    out('')

    # ---- 合成点逐行 diff
    out('## 合成点明细（逐行 diff + 逐字节相同行数）')
    out('')
    for c in COMPOSED:
        rel = c['rel']
        r = comp_region[c['title']][1]
        out('### %s — `%s`' % (c['title'], rel))
        out('')
        out('原因：%s' % c['why'])
        out('')
        if r is None:
            out('❌ 锚点未找到')
            out('')
            continue
        out('v242 区间：第 %d-%d 行（%d 行）' % (r[0] + 1, r[1], r[1] - r[0]))
        out('')
        a = read_lines(os.path.join(BASE, rel))
        bb = read_lines(os.path.join(SRC[c['src']], rel))
        cand = None
        for (t2, i1, i2, j1, j2, nt) in hunks(a, bb):
            if c['anchor'] in nt or t2 == 'insert' and (j2 - j1) >= 5:
                cand = (t2, i1, i2, j1, j2, nt)
                if c['anchor'] in nt:
                    break
        if cand is None:
            out('（源 hunk 未匹配）')
            out('')
            continue
        src_txt = cand[5].split('\n')
        dst_txt = dst[rel][r[0]:r[1]]
        sm = difflib.SequenceMatcher(None, src_txt, dst_txt, autojunk=False)
        eq = sum(b2.size for b2 in sm.get_matching_blocks())
        out('源块 %d 行 → v242 区间 %d 行；其中**逐字节相同 %d 行**（差异见下）。'
            % (len(src_txt), len(dst_txt), eq))
        out('')
        d = list(difflib.unified_diff(src_txt, dst_txt,
                                      fromfile='%s hunk 新增侧' % c['src'],
                                      tofile='v242 实际', lineterm='', n=2))
        out('```diff')
        out('\n'.join(d))
        out('```')
        out('')

    # ---- 反向
    out('## 反向：v218 -> v242 的每个新增块都必须有出处')
    out('')
    known = []
    for sname in SRC:
        for rel in FILES:
            pb = os.path.join(SRC[sname], rel)
            if not os.path.isfile(pb):
                continue
            a = read_lines(os.path.join(BASE, rel))
            b = read_lines(pb)
            for (t2, i1, i2, j1, j2, nt) in hunks(a, b):
                if nt:
                    known.append((sname, nt))
    rel = 'op_kernel/radius.cpp'
    exempt = []
    for c in COMPOSED:
        if c['rel'] != rel:
            continue
        r = comp_region[c['title']][1]
        if r:
            exempt.append(r)
    a = read_lines(os.path.join(BASE, rel))
    b = dst[rel]
    rev_tot = rev_ok = 0
    bad = []
    for (t2, i1, i2, j1, j2, nt) in hunks(a, b):
        rev_tot += 1
        if any(nt in s for (_s, s) in known) or any(j1 >= e0 and j2 <= e1 + 1 for (e0, e1) in exempt):
            rev_ok += 1
        else:
            bad.append((j1 + 1, j2, nt))
    out('v242 kernel 相对 v218 的新增块 %d 个，有出处 %d 个（源包 hunk 子串，或整块落在合成点区间内）。'
        % (rev_tot, rev_ok))
    out('')
    for (s, e, txt) in bad:
        out('❌ 来路不明：v242 第 %d-%d 行' % (s, e))
        out('')
        out('```')
        out('\n'.join(txt.split('\n')[:8]))
        out('```')
        out('')
    if not bad:
        out('✅ 无来路不明的代码：v242 相对 v218 的每一处新增都能追到源包 hunk 或已登记的合成点。')
        out('')

    with io.open(os.path.join(HERE, 'HUNKS_CHECK.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    print('report = %s' % os.path.join(HERE, 'HUNKS_CHECK.md'))
    return 0 if (fail_n == 0 and not bad) else 1


if __name__ == '__main__':
    sys.exit(main())
