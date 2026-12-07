import difflib, pathlib, sys
def d(a,b,out):
    A=pathlib.Path(a).read_text(encoding='utf-8',newline='').split('\n')
    B=pathlib.Path(b).read_text(encoding='utf-8',newline='').split('\n')
    u=list(difflib.unified_diff(A,B,'A','B',n=4,lineterm=''))
    pathlib.Path(out).write_text('\n'.join(u),encoding='utf-8',newline='\n')
    print(out, 'lines=',len(u), 'adds=',sum(1 for x in u if x.startswith('+') and not x.startswith('+++')), 'dels=',sum(1 for x in u if x.startswith('-') and not x.startswith('---')))
K='op_kernel/radius.cpp'; H='op_host/radius.cpp'
d('ops/radius/v2102-c3-csr-unlock/'+K,'ops/radius/v2111-us4-c2c8-segrot/'+K,'build/w_v2123/d_k2111.diff')
d('ops/radius/v2102-c3-csr-unlock/'+H,'ops/radius/v2111-us4-c2c8-segrot/'+H,'build/w_v2123/d_h2111.diff')
d('ops/radius/v2102-c3-csr-unlock/'+K,'ops/radius/v2122-t32-clean-c3c4c5/'+K,'build/w_v2123/d_k2122.diff')
d('ops/radius/v2102-c3-csr-unlock/'+H,'ops/radius/v2122-t32-clean-c3c4c5/'+H,'build/w_v2123/d_h2122.diff')
