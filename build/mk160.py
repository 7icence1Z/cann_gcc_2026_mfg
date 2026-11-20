# -*- coding: utf-8 -*-
import io, os, shutil
src = r'ops/radius/v159-windowprobe'
dst = r'ops/radius/v160-fullwindowprobe'
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(kp, encoding='utf-8').read()
a = '''        }
        // 查询行 y[i, :]'''
assert a in t
b = '''        }
        // [v160] 探针下强制全量窗 [0, a.n)：直接量 min(a.n, K)，把「窗口」和「算术」彻底分开
        if (a.probe2) {
            xb = 0;
            xe = a.n;
        }
        // 查询行 y[i, :]'''
t = t.replace(a, b, 1)
io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
