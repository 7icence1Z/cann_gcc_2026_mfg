# -*- coding: utf-8 -*-
import io, os, shutil
src = r'ops/radius/v160-fullwindowprobe'
dst = r'ops/radius/v161-fixedhprobe'
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(kp, encoding='utf-8').read()
a = '''        int64_t w = xe - xb;
        if (w < 0) { w = 0; }
        if (w > k) { w = k; }'''
assert a in t
b = '''        // [v161] 写死 H 槽：与窗口、n、算术全都无关 ⇒ 只量「有多少查询被我们真正写过」(F)
        int64_t w = 16;
        (void)xe;
        (void)xb;
        if (w > k) { w = k; }'''
t = t.replace(a, b, 1)
io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
