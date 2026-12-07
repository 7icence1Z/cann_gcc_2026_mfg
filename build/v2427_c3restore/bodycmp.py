import re, hashlib

def load(p):
    return open(p, 'r', encoding='utf-8', newline='').read()

def strip_comments(s):
    out=[]; i=0; n=len(s)
    while i<n:
        if s[i]=='/' and i+1<n and s[i+1]=='/':
            j=s.find('\n',i); j=n if j<0 else j; out.append(' '); i=j
        elif s[i]=='/' and i+1<n and s[i+1]=='*':
            j=s.find('*/',i+2); j=n if j<0 else j; out.append(' '); i=j+2
        else:
            out.append(s[i]); i+=1
    return ''.join(out)

def body(lines, start_pat, brace_scan=True):
    """find first line matching start_pat, then capture brace-balanced block starting at that line."""
    for i,l in enumerate(lines):
        if re.search(start_pat, l):
            depth=0; began=False; buf=[]
            for j in range(i, len(lines)):
                buf.append(lines[j])
                depth += lines[j].count('{') - lines[j].count('}')
                if '{' in lines[j]: began=True
                if began and depth<=0:
                    return i+1, j+1, '\n'.join(buf)
            return i+1, len(lines), '\n'.join(buf)
    return None,None,None

names = ['RadiusGridScan', 'RadiusVecGateScanHalf', 'GrdChunk', 'RadiusGridSink', 'RadiusTilingArm', 'RadiusRunRange']
A = strip_comments(load(r'ops/radius/v2328-us4-b10/op_kernel/radius.cpp')).split('\n')
B = strip_comments(load(r'ops/radius/v2335-us4-fma/op_kernel/radius.cpp')).split('\n')
for nm in names:
    for tag, L in (('A',A),('B',B)):
        lo,hi,txt = body(L, r'\b%s\b' % nm)
        if txt is None:
            print(nm, tag, 'NOT FOUND'); continue
        # normalize body: strip each line, drop empties
        nb = '\n'.join([x.strip() for x in txt.split('\n') if x.strip()])
        print('%-24s %s lines %5d-%5d  norm_md5=%s  normlen=%d' % (nm, tag, lo, hi, hashlib.md5(nb.encode()).hexdigest()[:16], len(nb)))
    print()
