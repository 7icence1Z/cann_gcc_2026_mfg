# -*- coding: utf-8 -*-
"""独立复算 `v354-al256` 的 UB 布局（作用域限定在 `RadiusGridScan` 内）。

不复用 `_mk_v354.py` 的中间量 —— 只从 kernel 源里把 `RadiusGridScan` 里那 14 行 `cur = …`
抠出来按 Python 整数重现，避免"builder 自己验自己"。
md5 只作记录，用来确认"验的是盘上这一版"。
"""
import hashlib, io, re, sys
sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\cann_gcc_2026_mfg\ops\radius\v354-al256\op_kernel\radius.cpp'
raw = open(P, 'rb').read()
print('kernel %d B  md5=%s' % (len(raw), hashlib.md5(raw).hexdigest().upper()))
src = raw.decode('utf-8')
a = src.index('RadiusGridScan(const RadiusCoreArgs')
b = src.index('if (ubEnd > (188u * 1024u))')
body = src[a:b]

NB, QM, LV_MK = 2048, 512, 288
lines = [l for l in body.split('\n') if re.search(r'const uint32_t o\w+\s*=\s*cur;', l)]
assert len(lines) == 14, len(lines)


def conv(e):
    """把 C 三元 `(A ? B : C)` 换成 Python `(B if A else C)`，允许分支里带括号。"""
    while '?' in e:
        q = e.index('?')
        # 找包住这个 '?' 的左括号
        d = 0
        i = q
        while i >= 0:
            if e[i] == ')':
                d += 1
            elif e[i] == '(':
                if d == 0:
                    break
                d -= 1
            i -= 1
        assert i >= 0, e
        lp = i
        # 在 '?' 之后找同层的 ':' 和配对的 ')'
        d = 0
        j = q
        colon = close = -1
        while j < len(e):
            if e[j] == '(':
                d += 1
            elif e[j] == ')':
                if d == 0:
                    close = j
                    break
                d -= 1
            elif e[j] == ':' and d == 0:
                colon = j
            j += 1
        assert colon > q and close > colon, e
        cond, tb, fb = e[lp + 1:q], e[q + 1:colon], e[colon + 1:close]
        e = e[:lp] + '(%s if %s else %s)' % (tb.strip(), cond.strip(), fb.strip()) + e[close + 1:]
    return e


def ev(expr, DD, GM):
    e = expr.strip().replace('(uint32_t)', '')
    e = e.replace('LV_MK', str(LV_MK))
    e = re.sub(r'\bQMAX\b|\bQM\b', str(QM), e)
    e = re.sub(r'\bNB\b', str(NB), e)
    e = re.sub(r'\bDD\b', str(DD), e)
    e = re.sub(r'\bNRC_GM_PLANE\b', str(GM), e)
    e = conv(e).replace('/', '//')
    return eval(e)


allok = True
for DD in (2, 3):
    for GM in (0, 1):
        cur, rows = 0, []
        for l in lines:
            name = re.search(r'o\w+', l).group(0)
            size_expr = l.split('cur + ', 1)[1].rsplit('+', 1)[0]
            size = ev(size_expr, DD, GM)
            start = cur
            al = int(re.search(r'&\s*~(\d+)u', l).group(1)) + 1
            cur = (cur + size + al - 1) // al * al
            rows.append((name, start, size, al))
        peak = cur
        over = peak > 188 * 1024
        print('\nDD=%d GM_PLANE=%d  peak=%d B / 闸门=%d  %s'
              % (DD, GM, peak, 188 * 1024, 'OVER!' if over else 'OK'))
        for n, s, sz, al in rows:
            print('   %-6s start=%-7d size=%-6d align=%-4d %s'
                  % (n, s, sz, al, '' if s % 256 == 0 else '<== 非 256 B'))
        if any(s % 256 for _, s, _, _ in rows) or over:
            allok = False
print('\nALL-SLOT-STARTS-256B-AND-UNDER-GATE:', allok)
