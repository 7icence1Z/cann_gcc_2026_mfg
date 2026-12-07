# -*- coding: utf-8 -*-
"""v2285 三路合并的**只读**差异报告：把 v2278 / v2281 / v2280 相对母包 v2265 的 hunk 逐条打出来。
用法： python -X utf8 -B build/v2285_diff.py [--full N]
只读四个既有包，不写任何文件（报告写 build/v2285_deep/*.diff）。
"""
import io, os, sys, difflib, hashlib

BASE = r'ops\radius\v2265-c5-postS-ign\op_kernel\radius.cpp'
PKGS = {
    'v2278': r'ops\radius\v2278-c6-rowdirect\op_kernel\radius.cpp',
    'v2281': r'ops\radius\v2281-c3-runsort\op_kernel\radius.cpp',
    'v2280': r'ops\radius\v2280-us4-c3-combo\op_kernel\radius.cpp',
}
OUT = r'build\v2285_deep'


def load(p):
    b = open(p, 'rb').read()
    assert b.count(b'\r') == 0, p + ' has CR'
    return b.decode('utf-8').split('\n')


def main():
    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    base = load(BASE)
    print('base %s : %d lines  md5 %s' % (BASE, len(base),
          hashlib.md5(open(BASE, 'rb').read()).hexdigest()))
    summary = {}
    for name, p in PKGS.items():
        cur = load(p)
        sm = difflib.SequenceMatcher(None, base, cur, autojunk=False)
        ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
        summary[name] = ops
        print('%-6s : %d lines  md5 %s  hunks %d' % (name, len(cur),
              hashlib.md5(open(p, 'rb').read()).hexdigest(), len(ops)))
        with io.open(os.path.join(OUT, name + '_vs_v2265.diff'), 'w',
                     encoding='utf-8', newline='\n') as f:
            for tag, i1, i2, j1, j2 in ops:
                f.write('=== %s  base[%d:%d]  %s[%d:%d]  (-%d +%d)\n' %
                        (tag, i1, i2, name, j1, j2, i2 - i1, j2 - j1))
                for l in base[i1:i2]:
                    f.write('- %s\n' % l[:400])
                for l in cur[j1:j2]:
                    f.write('+ %s\n' % l[:400])
    # 正交性检查：v2278 的 hunk 与 v2281 的 hunk 是否在 base 上重叠
    def spans(ops):
        return [(o[1], o[2]) for o in ops]
    a, b = spans(summary['v2278']), spans(summary['v2281'])
    clash = []
    for x in a:
        for y in b:
            if x[0] < y[1] and y[0] < x[1]:
                clash.append((x, y))
    print('\nv2278 hunk spans (base coords):', a)
    print('v2281 hunk spans (base coords):', b)
    print('clashes:', clash if clash else 'NONE  ==> 可纯并集合并')
    seg = [o for o in summary['v2280'] if any('segA' in l for l in base[o[1]:o[2]] + [])]
    print('\nv2280 里含 segA 的 base 段:', [(o[1], o[2]) for o in seg])


if __name__ == '__main__':
    main()
