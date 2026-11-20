# -*- coding: utf-8 -*-
import io, os, shutil
src = r'ops/radius/v158-fillprobe'
dst = r'ops/radius/v159-windowprobe'
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(kp, encoding='utf-8').read()

# 在 ScanQuery 开头插入纯计数器分支（r1off 即 probe2 门控）
a = '''    const int64_t slot = i * k;
    int64_t cnt = 0;'''
assert a in t
b = '''    const int64_t slot = i * k;
    // [v159] 纯计数器探针：完全不读 x，只填 min(xe - xb, k) 个槽 ⇒ 直接读出窗口的点数宽度
    if (r1off) {
        int64_t w = xe - xb;
        if (w < 0) { w = 0; }
        if (w > k) { w = k; }
        for (int64_t c = 0; c < w; ++c) {
            o0[slot + c] = i;
            o1[slot + c] = -1;
        }
        for (int64_t c = w; c < k; ++c) {
            o0[slot + c] = -1;
            o1[slot + c] = -1;
        }
        return;
    }
    int64_t cnt = 0;'''
t = t.replace(a, b, 1)
io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
