# -*- coding: utf-8 -*-
r"""deadtext.py —— 统计一个内核源文件的「源码字节账」。

三类字节：
  A 活码（预处理后仍存活的行）
  B 预处理死区（#if 0 / 未定义宏 / 定义成 0 的宏 包住的行）—— 编译不进 .o，但仍占源文件字节
  C 纯注释行 / 行尾注释（注释也占源文件字节）

为什么要把 B、C 分开：v870 (sid 6b0646e885ad43bbe06f38ae) [REAL PLATFORM] 唯一变量 = 删 4.5 KB
**注释**，四格 c1 +6.1% → +2.0% / c7 +6.3% → +2.7% / c8 +4.7% → +1.2% ⇒ **注释字节也计体积税**。

用法：
    python -B build\revive-instr\deadtext.py ops\radius\v940-c2vec\op_kernel\radius.cpp
    python -B build\revive-instr\deadtext.py <file> --macros NRC_GM_PLANE=0,V352_LSB=1
"""
import io
import re
import sys

DEFAULT_MACROS = {'NRC_GM_PLANE': 0, 'V352_LSB': 1, 'FPGATE_LAND': None, 'RADIUS_HAVE_VEC': 1}


def nbytes(s):
    return len(s.encode('utf-8')) + 1


def scan(path, macros):
    lines = io.open(path, 'r', encoding='utf-8', newline='').read().split('\n')
    stack = []       # list of bool
    rows = []
    for i, ln in enumerate(lines):
        st = ln.strip()
        opened = False
        if re.match(r'#if\s+0\b', st):
            stack.append(False); opened = True
        elif re.match(r'#if\s+1\b', st):
            stack.append(True); opened = True
        else:
            m = re.match(r'#ifndef\s+([A-Za-z_0-9]+)', st)
            m2 = re.match(r'#ifdef\s+([A-Za-z_0-9]+)', st)
            m3 = re.match(r'#if\s+\(?\s*([A-Za-z_0-9]+)\s*\)?\s*$', st)
            if m:
                stack.append(m.group(1) not in macros); opened = True
            elif m2:
                stack.append(m2.group(1) in macros); opened = True
            elif m3 and m3.group(1) in macros:
                stack.append(bool(macros[m3.group(1)])); opened = True
            elif st.startswith('#if'):
                stack.append(True); opened = True
            elif st.startswith('#else') and stack:
                stack[-1] = not stack[-1]; opened = True
            elif st.startswith('#endif') and stack:
                stack.pop(); opened = True
        alive = all(stack)
        rows.append((i + 1, alive, ln))
    return rows


def main():
    path = sys.argv[1]
    macros = dict(DEFAULT_MACROS)
    for k in [k for k, v in macros.items() if v is None]:
        del macros[k]
    if '--macros' in sys.argv:
        for kv in sys.argv[sys.argv.index('--macros') + 1].split(','):
            k, _, v = kv.partition('=')
            macros[k.strip()] = int(v) if v else None
    rows = scan(path, macros)
    total = sum(nbytes(ln) for _, _, ln in rows)
    dead = [(n, ln) for (n, a, ln) in rows if not a]
    alive = [(n, ln) for (n, a, ln) in rows if a]
    deadbytes = sum(nbytes(ln) for _, ln in dead)

    # 注释字节：// 与 /* */ 粗算（只处理活的、且不处理块注释嵌套）
    inblock = False
    cmt = 0
    for n, ln in alive:
        st = ln.strip()
        if inblock:
            cmt += nbytes(ln)
            if '*/' in ln:
                inblock = False
            continue
        if st.startswith('/*'):
            cmt += nbytes(ln)
            if '*/' not in st:
                inblock = True
        elif st.startswith('//'):
            cmt += nbytes(ln)

    out = []
    P = out.append
    P('# deadtext.py 文件：%s' % path)
    P('')
    P('| 类 | 行数 | 字节 | 均值 B/行 |')
    P('|---|---|---|---|')
    P('| A 活码（含行内注释） | %d | %d | %.1f |' % (len(alive), total - deadbytes, (total - deadbytes) / max(1, len(alive))))
    P('| B 预处理死区 | %d | %d | %.1f |' % (len(dead), deadbytes, deadbytes / max(1, len(dead))))
    P('| C 其中纯注释行（A 里） | %d | %d | - |' % (sum(1 for _, ln in alive if ln.strip().startswith(('//', '/*'))), cmt))
    P('| 源文件总计 | %d | %d | - |' % (total and len(rows), total))
    P('')
    P('## B 预处理死区逐行')
    P('')
    P('| 行 | 字节 | 内容 |')
    P('|---|---|---|')
    for n, ln in dead:
        t = ln.strip().replace('|', '\\|')
        P('| %d | %d | `%s` |' % (n, nbytes(ln), t[:150]))
    txt = '\n'.join(out) + '\n'
    sys.stdout.write(txt)


if __name__ == '__main__':
    main()
