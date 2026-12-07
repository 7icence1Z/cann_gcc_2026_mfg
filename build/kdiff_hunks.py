# -*- coding: utf-8 -*-
"""Line-level diff / attribution for radius kernels. READ-ONLY on ops/."""
import difflib, re, json, sys, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKGS = {
    'A': 'ops/radius/v2202-c5-cidfold/op_kernel/radius.cpp',
    'C': 'ops/radius/v2323-v2202-best/op_kernel/radius.cpp',
    'B': 'ops/radius/v2335-us4-fma/op_kernel/radius.cpp',
}

def load(p):
    with open(os.path.join(ROOT, p), encoding='utf-8', newline='') as f:
        t = f.read()
    return t.split('\n')  # last element after trailing newline is ''

FUNCS = re.compile(
    r'^(?:template\s*<[^>]*>\s*)?'
    r'(?:__aicore__\s+)?(?:inline\s+)?(?:static\s+)?(?:__attribute__\(\(noinline\)\)\s+)?'
    r'(?:[A-Za-z_][\w:<>,\s\*&]*?\s+)?'
    r'(Radius\w+|KernelRadius|RadiusCsrUB|RadiusCellUB)(?:<[^>]*>)?\s*(?:\(|::)', re.M)

def func_map(lines):
    """line_no(1-based) -> nearest preceding function-ish definition name"""
    marks = []
    for i, l in enumerate(lines, 1):
        s = l.strip()
        if s.startswith('//'):
            continue
        m = FUNCS.match(s)
        if m and not s.endswith(';'):
            marks.append((i, m.group(1)))
    return marks

def enclosing(marks, ln):
    name = '<file-scope>'
    for i, n in marks:
        if i <= ln:
            name = n
        else:
            break
    return name

def eff(lines):
    """effective (non-comment, non-blank) line count and bytes"""
    n = 0
    b = 0
    for l in lines:
        s = l.strip()
        if not s:
            continue
        if s.startswith('//') or s.startswith('/*') or s.startswith('*'):
            continue
        n += 1
        b += len(l.encode('utf-8'))
    return n, b

def hunks(A, B, gap=2):
    sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
    ops = [op for op in sm.get_opcodes() if op[0] != 'equal']
    merged = []
    for op in ops:
        if merged and op[1] - merged[-1][2] <= gap and op[3] - merged[-1][4] <= gap:
            p = merged[-1]
            merged[-1] = ('HUNK', p[1], op[2], p[3], op[4], p[5] + [op])
        else:
            merged.append(('HUNK', op[1], op[2], op[3], op[4], [op]))
    return merged

def describe(tagA, A, tagB, B):
    ma, mb = func_map(A), func_map(B)
    out = []
    for idx, (_, a0, a1, b0, b1, ops) in enumerate(hunks(A, B), 1):
        alines, blines = A[a0:a1], B[b0:b1]
        ea, eba = eff(alines)
        eb, ebb = eff(blines)
        added = sum(o[4] - o[3] for o in ops)
        removed = sum(o[2] - o[1] for o in ops)
        out.append(dict(
            idx=idx,
            a_range=[a0 + 1, a1], b_range=[b0 + 1, b1],
            a_func=enclosing(ma, max(a0 + 1, 1)),
            b_func=enclosing(mb, max(b0 + 1, 1)),
            net_lines=len(blines) - len(alines),
            net_bytes=sum(len(x.encode('utf-8')) for x in blines) - sum(len(x.encode('utf-8')) for x in alines),
            eff_a_lines=ea, eff_b_lines=eb,
            eff_net_lines=eb - ea,
            eff_net_bytes=ebb - eba,
            added=added, removed=removed,
            a_head='\n'.join(x.strip() for x in alines[:6] if x.strip())[:400],
            b_head='\n'.join(x.strip() for x in blines[:6] if x.strip())[:400],
        ))
    return out

def main():
    L = {k: load(v) for k, v in PKGS.items()}
    res = {}
    for pair in [('A', 'B'), ('A', 'C'), ('C', 'B')]:
        x, y = pair
        hs = describe(x, L[x], y, L[y])
        res[f'{x}->{y}'] = hs
    outp = os.path.join(ROOT, 'build', 'kdiff_out.json')
    with open(outp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    # print compact table
    for k, hs in res.items():
        tot_nl = sum(h['net_lines'] for h in hs)
        tot_nb = sum(h['net_bytes'] for h in hs)
        print(f"=== {k}: {len(hs)} hunks, net {tot_nl:+d} lines, {tot_nb:+d} bytes")
        for h in hs:
            print(f"[{h['idx']:02d}] A{h['a_range'][0]}-{h['a_range'][1]} B{h['b_range'][0]}-{h['b_range'][1]} "
                  f"net {h['net_lines']:+d}L/{h['net_bytes']:+d}B eff {h['eff_net_lines']:+d}L "
                  f"func={h['b_func']} added={h['added']} rem={h['removed']}")
    print('json ->', outp)

if __name__ == '__main__':
    main()
