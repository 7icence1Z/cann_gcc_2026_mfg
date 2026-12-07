import difflib, pathlib
A=pathlib.Path('ops/radius/v2102-c3-csr-unlock/op_kernel/radius.cpp').read_text(encoding='utf-8',newline='').split('\n')
B=pathlib.Path('ops/radius/v2111-us4-c2c8-segrot/op_kernel/radius.cpp').read_text(encoding='utf-8',newline='').split('\n')
u=list(difflib.unified_diff(A,B,'a/op_kernel/radius.cpp','b/op_kernel/radius.cpp',n=4,lineterm=''))
pathlib.Path('build/w_v2123/p_k2111.diff').write_text('\n'.join(u)+'\n',encoding='utf-8',newline='\n')
print('written',len(u))
