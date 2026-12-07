import re, sys, difflib, json

A = open(r'ops/radius/v2328-us4-b10/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
B = open(r'ops/radius/v2335-us4-fma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')

# crude function boundary detection: a line that starts at col 0..4 with a template<>/__aicore__/inline and ends with ') ... {' or '{'
pat_fn = re.compile(r'^[A-Za-z_][\w:<>, \*&\[\]]*\s+([A-Za-z_]\w*)\s*\([^;]*$')
struct_pat = re.compile(r'^(struct|class|union)\s+([A-Za-z_]\w*)')

def boundaries(lines):
    res = []
    cur = '<file>'
    for i,l in enumerate(lines):
        s = l.rstrip()
        m = struct_pat.match(s)
        if m:
            cur = '%s:%s' % (m.group(1), m.group(2))
            res.append((i+1,cur)); continue
        # function definition heuristic: no leading indent, contains '(' and ends with '{' or '{...' and not ';'
        if s and not s[0] in ' \t' and '(' in s and s.endswith('{') and not s.startswith('//') and not s.startswith('#'):
            m2 = re.search(r'([A-Za-z_]\w*)\s*\(', s)
            if m2:
                cur = m2.group(1)
                res.append((i+1,cur))
    return res

ba = boundaries(A); bb = boundaries(B)
def owner(bs, ln):
    cur = '<file>'
    for (l,n) in bs:
        if l <= ln: cur = n
        else: break
    return cur

sm = difflib.SequenceMatcher(None,A,B,autojunk=False)
ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
agg = {}
for tag,i1,i2,j1,j2 in ops:
    fa = owner(ba, i1+1 if i2==i1 else (i1+1))
    fb = owner(bb, j1+1 if j2==j1 else (j1+1))
    key = (fa, fb)
    e = agg.setdefault(key, {'n':0,'la':0,'lb':0,'a':[], 'b':[]})
    e['n'] += 1; e['la'] += i2-i1; e['lb'] += j2-j1
    e['a'].append(f'A{i1+1}-{i2}'); e['b'].append(f'B{j1+1}-{j2}')

rows = sorted(agg.items(), key=lambda kv: -(kv[1]['la']+kv[1]['lb']))
out = []
for (fa,fb),e in rows:
    out.append(f"{e['n']:3d} hunks  A[{fa}] (lines {e['la']})  ->  B[{fb}] (lines {e['lb']})   {e['a'][:4]} => {e['b'][:4]}")
open(r'build/v2427_c3restore/fn_agg.txt','w',encoding='utf-8',newline='\n').write('\n'.join(out))
print('\n'.join(out[:60]))
print('---- total groups', len(rows))
