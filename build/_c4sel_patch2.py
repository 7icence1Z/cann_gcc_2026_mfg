import io

OLD = '每格 9（D=2）/ 27（D=3）发坐标 DataCopyPad 的发射 + 落地等待'
NEW = '每格 `nsl` 个 run × 2（D=2）/ 3（D=3）发坐标 DataCopyPad 的发射 + 落地等待'
for p in ['build/c4sel_mkdel.py', 'ops/radius/v2394-delE/op_kernel/radius.cpp']:
    s = io.open(p, encoding='utf-8').read()
    n = s.count(OLD)
    assert n == 1, (p, n)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s.replace(OLD, NEW))
    print('fixed', p)
