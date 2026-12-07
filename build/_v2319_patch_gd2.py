# -*- coding: utf-8 -*-
"""v2319 探针：补 GM->UB 读侧逐行归因的 Python 解析/打印。"""
import io

P = 'build/v2319_c6stage.py'
t = io.open(P, encoding='utf-8').read()

a = '    agg_w = {}           # tu_line -> [写回次数, 字节]  跨用例累加'
assert t.count(a) == 1, 'agg_w anchor'
t = t.replace(a, a + '\n    agg_r = {}           # tu_line -> [读次数, 字节]  跨用例累加')

b = '        for mm in re.finditer(r"@@W (\\d+) (\\d+) (\\d+)", err or ""):'
assert t.count(b) == 1, 'parse anchor'
newb = ('        for mm in re.finditer(r"@@R (\\d+) (\\d+) (\\d+)", err or ""):\n'
        '            a = agg_r.setdefault(int(mm.group(1)), [0, 0])\n'
        '            a[0] += int(mm.group(2)); a[1] += int(mm.group(3))\n' + b)
t = t.replace(b, newb)

c = '    # ---- 写回逐行归因'
assert t.count(c) == 1, 'print anchor'
newc = ('    # ---- 读入逐行归因\n'
        '    if agg_r:\n'
        '        print("\\n================ 读入（GM->UB DataCopyPad）逐行归因（4 用例累计）")\n'
        '        ri = []\n'
        '        for tl, (cn, by) in agg_r.items():\n'
        '            cl = tl - core_off + 1\n'
        '            src = core_lines[cl - 1].strip() if 1 <= cl <= len(core_lines) else "<shim/inner>"\n'
        '            ri.append((by, cl, cn, by, src))\n'
        '        ri.sort(reverse=True)\n'
        '        print("  %5s %8s %11s %10s  %s" % ("行", "次数", "字节KB", "均B/次", "源码"))\n'
        '        for pb, cl, cn, by, src in ri[:14]:\n'
        '            print("  %5d %8d %11.0f %10.0f  %s"\n'
        '                  % (cl, cn, by / 1024.0, (by / float(cn)) if cn else 0.0, src[:104]))\n'
        '        print("  读入合计 %d 次 / %.1f MB"\n'
        '              % (sum(x[2] for x in ri), sum(x[1] for x in ri) / 1048576.0))\n' + c)
t = t.replace(c, newc)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('agg_r=%d  readprint=%d' % (t.count('agg_r'), t.count('读入逐行归因')))
