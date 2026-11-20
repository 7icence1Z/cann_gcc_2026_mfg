# -*- coding: utf-8 -*-
"""全仓文档审计：把过期/待填/已被推翻的说法逐条找出来。

只读。输出 build/audit/DOC_AUDIT_1119.md + 控制台摘要。
"""
import io
import os
import re
import time

ROOT = r'D:\cann_gcc_2026_mfg'
SKIP_DIRS = {'.git', 'node_modules', 'refs', '.secret', '__pycache__', 'build\\shots_cache'}

# 每条 = (键, 正则, 说明)
MARKERS = [
    ('shotcount', re.compile(r'(\d{2,3})\s*炮'), '炮数'),
    ('v256', re.compile(r'v256'), 'v256 那条“干净否掉 i-py[b]”'),
    ('v278', re.compile(r'v278'), 'v278'),
    ('v279', re.compile(r'v279'), 'v279'),
    ('quota', re.compile(r'额度'), '额度'),
    ('next', re.compile(r'下一发'), '下一发'),
    ('today1118', re.compile(r'11-18 当日'), '11-18 当日额度'),
    ('anchor', re.compile(r'锚点尺|哨兵窗'), '已判不可裁决的锚点尺'),
    ('todo', re.compile(r'待填|TODO|待补'), '待填'),
    ('cov065', re.compile(r'0\.65\b|13/20'), '0.65 = 13/20'),
    ('cov325', re.compile(r'0\.325'), '0.325'),
    ('p05625', re.compile(r'0\.05625'), 'v278 读数'),
    ('p0225', re.compile(r'0\.225'), 'v279 读数 9/40'),
    ('verify94', re.compile(r'9[0-9]\s*/\s*9[0-9]|9[0-9] 炮'), '台账行数'),
    ('dead990', re.compile(r'不可裁决'), '不可裁决'),
    ('ask', re.compile(r'ASK_1|ASK_2|询问通道'), '已关闭的询问通道'),
]


def walk():
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames
                       if d not in ('.git', 'node_modules', 'refs', '.secret', '__pycache__')]
        for fn in filenames:
            if not fn.lower().endswith(('.md', '.txt', '.tsv')):
                continue
            if fn == 'shots_cache.json':
                continue
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, ROOT)
            try:
                st = os.stat(p)
            except OSError:
                continue
            out.append((rel, p, st.st_size, st.st_mtime))
    out.sort(key=lambda r: -r[2])
    return out


def main():
    files = walk()
    rows = []
    for rel, p, size, mtime in files:
        try:
            with io.open(p, 'r', encoding='utf-8', errors='replace', newline='') as f:
                txt = f.read()
        except OSError:
            continue
        hits = {}
        for key, rx, _desc in MARKERS:
            n = len(rx.findall(txt))
            if n:
                hits[key] = n
        crlf = txt.count('\r\n')
        cr = txt.count('\r')
        bom = txt.startswith('\ufeff')
        rows.append(dict(rel=rel, size=size, lines=txt.count('\n') + 1,
                         mtime=time.strftime('%Y-%m-%d %H:%M', time.localtime(mtime)),
                         hits=hits, crlf=crlf, cr=cr, bom=bom, txt=txt))

    # ---- 控制台摘要 ----
    print('文件数 %d' % len(rows))
    print('\n== 有 CRLF / 裸 CR / BOM 的文件（体检不合格）==')
    bad = [r for r in rows if r['crlf'] or r['cr'] or r['bom']]
    if not bad:
        print('(无)')
    for r in bad:
        print('  %-60s crlf=%d cr=%d bom=%s' % (r['rel'], r['crlf'], r['cr'], r['bom']))

    print('\n== 各标记命中文件数 ==')
    for key, _rx, desc in MARKERS:
        n = sum(1 for r in rows if key in r['hits'])
        tot = sum(r['hits'].get(key, 0) for r in rows)
        print('  %-12s %-34s 文件 %3d  命中 %4d' % (key, desc, n, tot))

    # ---- 写报告 ----
    outdir = os.path.join(ROOT, 'build', 'audit')
    if not os.path.isdir(outdir):
        os.makedirs(outdir)
    rep = os.path.join(outdir, 'DOC_AUDIT_1119.md')
    L = []
    L.append('# 全仓文档审计（2026-11-19 00:2x，只读扫描）\n')
    L.append('> 生成脚本：`build/audit/docs_audit_1119.py`。只做**发现**，不改文件。\n')
    L.append('\n## 1. 体量最大的 30 个文档\n')
    L.append('| 字节 | 行 | 修改时间 | 路径 |')
    L.append('|---|---|---|---|')
    for r in rows[:30]:
        L.append('| %d | %d | %s | `%s` |' % (r['size'], r['lines'], r['mtime'], r['rel']))
    L.append('\n## 2. 体检不合格（CRLF / 裸 CR / BOM）\n')
    if not bad:
        L.append('**无。** 全部文档是纯 LF、无 BOM。\n')
    else:
        L.append('| 路径 | crlf | cr | bom |')
        L.append('|---|---|---|---|')
        for r in bad:
            L.append('| `%s` | %d | %d | %s |' % (r['rel'], r['crlf'], r['cr'], r['bom']))
    L.append('\n## 3. 标记命中矩阵（只列有命中的）\n')
    for key, _rx, desc in MARKERS:
        sel = [r for r in rows if key in r['hits']]
        if not sel:
            continue
        L.append('\n### `%s` —— %s（%d 个文件）\n' % (key, desc, len(sel)))
        for r in sel[:25]:
            L.append('- `%s`（%d 处）' % (r['rel'], r['hits'][key]))
    with io.open(rep, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(L) + '\n')
    print('\n报告: %s' % rep)


if __name__ == '__main__':
    main()
