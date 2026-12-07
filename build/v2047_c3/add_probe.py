# -*- coding: utf-8 -*-
"""给 v2047 包加一个**只在本地定义 C3DBG42 时存在**的探针，用来定位 na>1 时丢候选的问题。
   真机编译时该宏永不定义 ⇒ 一个字节都不进判题。""
"""
import io

P = 'ops/radius/v2047-c3-fp16/op_kernel/radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()

# ---- 1) 文件作用域计数器（紧跟 RadiusBandHit 之后）----
A1 = '''// 一对点的平方距离。DD 与 FP16 都是编译期常量 ⇒ 内层没有任何运行期分支。'''
B1 = '''#ifdef C3DBG42
static thread_local long long g_c3dbg[16] = {0};
static thread_local long long g_c3dbg_n = 0;
#endif

// 一对点的平方距离。DD 与 FP16 都是编译期常量 ⇒ 内层没有任何运行期分支。'''

# ---- 2) landing 循环里的探针 ----
A2 = '''                        int64_t nh = (int64_t)selv4[t];
                        if (nh > NB) { nh = NB; }
                        int64_t cntq = (int64_t)cntq0;'''
B2 = '''                        int64_t nh = (int64_t)selv4[t];
                        if (nh > NB) { nh = NB; }
                        int64_t cntq = (int64_t)cntq0;
#ifdef C3DBG42
                        if (g_c3dbg_n < 1) {
                            g_c3dbg[0] = na;      g_c3dbg[1] = al;    g_c3dbg[2] = mcnt;
                            g_c3dbg[3] = mcntH;   g_c3dbg[4] = nh;    g_c3dbg[5] = selv4[0];
                            g_c3dbg[6] = selv4[1]; g_c3dbg[7] = cntq0; g_c3dbg[8] = qq;
                            g_c3dbg[9] = nvu;     g_c3dbg[10] = t;    g_c3dbg[11] = 1;
                        }
#endif'''

for a, b in ((A1, B1), (A2, B2)):
    assert t.count(a) == 1, (t.count(a), a[:50])
    t = t.replace(a, b)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('probe inserted; CRLF =', io.open(P, 'rb').read().count(b'\r\n'))
