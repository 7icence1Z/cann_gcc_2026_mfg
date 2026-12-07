# -*- coding: utf-8 -*-
"""`zz-c6vop`：c6 Tile4 路径的**向量调用点名普查**（一次性，用完删）。

回答 lead 20:1x 的两问之一：`vec = 10.19 次调用/查询`，逐一报名字。
手法：在 `[CORE-BEGIN]`..L1678（`RadiusTile4Scan` 末尾）区间内，对每一个向量 API 调用点
插 `++g_v[k];`，dump 时按名字汇总。token 判定用"前一个字符不是 [A-Za-z0-9_]"，
所以 `ReinterpretCast(` 不会误记为 `Cast(`。用完删除。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-c6vop')

OPS = ['Duplicate', 'Adds', 'Muls', 'Maxs', 'Mins', 'Add', 'Sub', 'Mul',
       'CompareScalar', 'GatherMask', 'CreateVecIndex', 'Cast']

DUMP = '''// ======== [zz-c6vop] 向量调用点名（一次性仪器，用完删）========
#include <cstdio>
static long g_v[@N@] = {@INIT@};
static const char *const g_vn[@N@] = {@NAM@};
static const int g_vl[@N@] = {@LNS@};
struct T4C6VopDump {
    ~T4C6VopDump() {
        const char *names[] = {@UNIQ@};
        long per[64] = {0};
        for (int i = 0; i < @N@; ++i) {
            for (int u = 0; u < @NU@; ++u) {
                bool same = true;
                for (int c = 0; c < 24; ++c) {
                    if (g_vn[i][c] != names[u][c]) { same = false; break; }
                    if (names[u][c] == 0) { break; }
                }
                if (same) { per[u] += g_v[i]; break; }
            }
        }
        long tot = 0;
        for (int u = 0; u < @NU@; ++u) { tot += per[u]; }
        std::fprintf(stderr, "[VOP] total=%ld\\n", tot);
        for (int u = 0; u < @NU@; ++u) {
            std::fprintf(stderr, "[VOP] %-16s = %ld\\n", names[u], per[u]);
        }
        for (int i = 0; i < @N@; ++i) {
            if (g_v[i] != 0) { std::fprintf(stderr, "[VOP]   site %s L%d = %ld\\n", g_vn[i], g_vl[i], g_v[i]); }
        }
    }
};
static T4C6VopDump g_t4c6vopdump;
'''


def main():
    src = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    s = io.open(src, encoding='utf-8', newline='').read()
    L = s.split('\n')
    lo, hi = 13, 1678          # 1-based，含 `RadiusChainBatch`(L117-135) 与 `RadiusTile4Scan`(L1264-1678)
    sites = []                 # (line, col, name)
    for ln in range(lo, hi + 1):
        line = L[ln - 1]
        for name in OPS:
            tok = name + '('
            pos = line.find(tok)
            while pos >= 0:
                prev = line[pos - 1] if pos > 0 else ' '
                if not (prev.isalnum() or prev == '_'):
                    sites.append((ln, pos, name))
                pos = line.find(tok, pos + 1)
    assert len(sites) > 40, len(sites)
    # 只保留"同行前面有 `{` / `;` / `}`"的站点：语句内插入才绝对安全
    # （多行调用 / `if (c) F(` 这类前缀插入会破坏语法，跳过并单列）
    keep, skip = [], []
    for ln, col, name in sites:
        line = L[ln - 1]
        pre = line[:col]
        # ① 落在注释里 ⇒ 跳过；② 落在声明/定义行（shim 补丁里的 `inline void Cast(`）⇒ 跳过
        if '//' in pre:
            skip.append((ln, col, name, 'comment'))
            continue
        st = line.strip()
        if st.startswith(('inline ', 'template', 'static ', '#', 'using ', 'struct ', 'class ')) or ' void ' in pre:
            skip.append((ln, col, name, 'decl'))
            continue
        # ③ 语句边界在前 ⇒ 边界后插入；④ 或 token 本身是本行第一个非空字符（语句起始）⇒ 行首插入
        p = max(pre.rfind('{'), pre.rfind(';'), pre.rfind('}'))
        first = len(line) - len(line.lstrip())
        if p >= 0 or col == first:
            keep.append((ln, col, name, p))
        else:
            skip.append((ln, col, name, 'expr'))
    if skip:
        print('⚠️ 跳过 %d 个站点:' % len(skip))
        for ln, col, name, why in skip:
            print('   L%d %s [%s] %s' % (ln, name, why, L[ln - 1].strip()[:78]))
    sites = [(a, b, c) for (a, b, c, _) in keep]
    # 去重（同一 line/col 只记一次；同名 token 不会重叠）
    sites = sorted(set(sites), key=lambda x: (x[0], x[1]))
    # 从后往前插，避免列漂移
    k = len(sites) - 1
    by_line = {}
    for idx, (ln, col, name) in enumerate(sites):
        by_line.setdefault(ln, []).append((idx, col, name))
    for ln in sorted(by_line, reverse=True):
        line = L[ln - 1]
        for idx, col, name in sorted(by_line[ln], key=lambda t: -t[1]):
            p = max(line.rfind('{', 0, col), line.rfind(';', 0, col), line.rfind('}', 0, col))
            cnt = '++g_v[%d];' % idx
            if p >= 0:
                line = line[:p + 1] + ' ' + cnt + line[p + 1:]
            else:
                q = len(line) - len(line.lstrip())
                line = line[:q] + cnt + ' ' + line[q:]
        L[ln - 1] = line
    uniq = []
    for _, _, name in sites:
        if name not in uniq:
            uniq.append(name)
    body = (DUMP.replace('@N@', str(len(sites)))
                .replace('@INIT@', ', '.join(['0'] * len(sites)))
                .replace('@LNS@', ', '.join(str(x[0]) for x in sites))
                .replace('@NAM@', ', '.join('"%s"' % x[2] for x in sites))
                .replace('@NU@', str(len(uniq)))
                .replace('@UNIQ@', ', '.join('"%s"' % u for u in uniq)))
    s = '\n'.join(L)
    s = s.replace('// ======== [CORE-BEGIN] ========',
                  '// ======== [CORE-BEGIN] ========\n' + body, 1)
    assert 'T4C6VopDump' in s.split('// ======== [CORE-END]')[0]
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
    from collections import Counter
    print('zz-c6vop kernel %d B md5 %s CRLF=%d sites=%d' % (len(out), hashlib.md5(out).hexdigest(),
                                                            out.count(b'\r\n'), len(sites)))
    print('  sites by name:', dict(Counter(x[2] for x in sites)))


main()
