# -*- coding: utf-8 -*-
"""给 driver_r.cpp 加"地址切换/形状切换真的生效"的三处证明（原地改设备缓冲，不用新 tensor）。"""
import pathlib
import re

p = pathlib.Path('build/_reuse22/driver_r.cpp')
s = p.read_text(encoding='utf-8')
assert 'ADDRPROOF2' not in s, 'already patched'

helpers = '''
static void dev_fill(void* buf, size_t bytes, unsigned char pat) {
    std::vector<char> v(bytes, (char)pat);
    aclrtMemcpy(buf, bytes, v.data(), bytes, ACL_MEMCPY_HOST_TO_DEVICE);
}
static std::vector<char> dev_read(void* buf, size_t bytes) {
    std::vector<char> v(bytes);
    aclrtMemcpy(v.data(), bytes, buf, bytes, ACL_MEMCPY_DEVICE_TO_HOST);
    return v;
}
static int ndiff(const std::vector<char>& a, const std::vector<char>& b) {
    int d = 0;
    for (size_t i = 0; i < a.size() && i < b.size(); ++i) if (a[i] != b[i]) ++d;
    return d;
}

static void report('''
s = s.replace('\nstatic void report(', helpers, 1)

proof1 = '''    verify(dout, bref, "B_out1");
    // ---- 证明 1：原地把 x1 改成 0x7f（= 巨大坐标），不换 executor ⇒ 输出必须变
    //      （变 ⇒ executor 每次读的是该地址的当前内容，不存在"host 侧把 x 复制走"的假热态）
    {
        std::vector<char> prev = dev_read(dout, bref.size());
        dev_fill(dx, bx.size(), 0x7f);
        Times t = timed_call(ws, wsSize, exec, stream, e0, e1);
        report("P1_fill_x1", 0, t);
        printf("ADDRPROOF1 x1 filled in place => out1 diff=%d/%zu (must > 0)\\n",
               ndiff(dev_read(dout, bref.size()), prev), prev.size());
        aclrtMemcpy(dx, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        Times t2 = timed_call(ws, wsSize, exec, stream, e0, e1);
        report("P1_restore", 0, t2);
        printf("ADDRPROOF1 x1 restored => out1 diff=%d (must == 0)\\n",
               ndiff(dev_read(dout, bref.size()), prev));
    }
'''
s = s.replace('    verify(dout, bref, "B_out1");\n', proof1, 1)

# 用"原地改 dx2"替换原来那个"新 tensor 扰动"的弱证明
old = re.search(r'    // 地址证明：扰动 dx2 首点.*?\n    \}\n(?=    // 复原 out1)', s, re.S)
assert old, 'anchor for old proof not found'
proof2 = '''    // ---- 证明 2：原地把 x2（exec2 的输入）改花 ⇒ 输出必须变 ⇒ 相位 C 真的连到了新地址
    {
        std::vector<char> prev = dev_read(dout, bref.size());
        dev_fill(dx2, bx.size(), 0x7f);
        Times tp = timed_call(ws, wsSize, exec2, stream, e0, e1);
        report("P2_fill_x2", 0, tp);
        printf("ADDRPROOF2 x2 filled in place => out1 diff=%d/%zu (must > 0)\\n",
               ndiff(dev_read(dout, bref.size()), prev), prev.size());
        aclrtMemcpy(dx2, bx.size(), bx.data(), bx.size(), ACL_MEMCPY_HOST_TO_DEVICE);
        Times tr = timed_call(ws, wsSize, exec2, stream, e0, e1);
        report("P2_restore_x2", 0, tr);
        printf("ADDRPROOF2 x2 restored => out1 diff=%d (must == 0)\\n",
               ndiff(dev_read(dout, bref.size()), prev));
    }
'''
s = s[:old.start()] + proof2 + s[old.end():]

proof3 = '''    verify(dout2, bref, "D_out2");
    // ---- 证明 3：把 out2 先填花，再跑 exec3 ⇒ out2 必须被写回 ref ⇒ 新输出地址真的生效
    {
        dev_fill(dout2, bref.size(), 0x7f);
        Times t = timed_call(ws, wsSize, exec3, stream, e0, e1);
        report("P3_fill_out2", 0, t);
        verify(dout2, bref, "ADDRPROOF3_out2_rewritten");
    }
'''
s = s.replace('    verify(dout2, bref, "D_out2");\n', proof3, 1)

shapeproof = '''            verify(dout3, bref2, "F_out3");
            {   // 形状证明：F 的输出必须与 shape1 的输出不同，否则说明 shape 没切换
                std::vector<char> o1s = dev_read(dout, bref.size());
                std::vector<char> o3s = dev_read(dout3, bref2.size());
                printf("SHAPEPROOF out3 vs out1 diff=%d/%zu (n2=%ld vs n=%ld)\\n",
                       ndiff(o3s, o1s), o3s.size(), A.n2, A.n);
            }
'''
s = s.replace('            verify(dout3, bref2, "F_out3");\n', shapeproof, 1)
p.write_text(s, encoding='utf-8')
print('patched, bytes =', len(s))
print('ADDRPROOF1' in s, 'ADDRPROOF2' in s, 'ADDRPROOF3' in s, 'SHAPEPROOF' in s)
