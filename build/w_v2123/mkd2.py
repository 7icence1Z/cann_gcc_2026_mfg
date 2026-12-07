import difflib, pathlib
for K,tag in (('op_kernel/radius.cpp','k'),('op_host/radius.cpp','h')):
    A=pathlib.Path('ops/radius/v2121-t31-combo/'+K).read_text(encoding='utf-8',newline='').split('\n')
    B=pathlib.Path('ops/radius/v2122-t32-clean-c3c4c5/'+K).read_text(encoding='utf-8',newline='').split('\n')
    u=list(difflib.unified_diff(A,B,'v2121','v2122',n=3,lineterm=''))
    pathlib.Path('build/w_v2123/d_%s_2121_2122.diff'%tag).write_text('\n'.join(u),encoding='utf-8',newline='\n')
    print(tag,'lines',len(u))
