# -*- coding: utf-8 -*-
"""把 build/v2047_c3/test_c3_fp16.py 的驱动从 RadiusGlobalCSR 改成 c3 真实路由 RadiusRunRange。"""
import io

P = 'build/v2047_c3/test_c3_fp16.py'
t = io.open(P, encoding='utf-8', newline='').read()

A = '''                g_stage[t].store(0);
                bool ok = false;
                if (dd == 2) {
                    if (fp16) { ok = RadiusGlobalCSR<2, true>(a2, HostSync40{}); }
                    else { ok = RadiusGlobalCSR<2, false>(a2, HostSync40{}); }
                } else {
                    if (fp16) { ok = RadiusGlobalCSR<3, true>(a2, HostSync40{}); }
                    else { ok = RadiusGlobalCSR<3, false>(a2, HostSync40{}); }
                }
                okv[t] = ok ? 1 : 0;'''
B = '''                g_stage[t].store(0);
                // [v2047] c3 的真实路由：USE_CSR=0 ⇒ Process() 根本不实例化 RadiusGlobalCSR，
                //   快路直接进 RadiusRunRange<DD,FP16,SMALL_US=0,USE_CSR=0>（radius.cpp L5056 起）。
                //   必须调 RadiusRunRange：RadiusGlobalCSR 是 c4/c5 的铺池臂，它成功返回时
                //   RadiusTile4Scan 一次都不会跑，而本包的 fp16 臂就在 RadiusTile4Scan 里面。
                const int64_t I64M = 0x7FFFFFFFFFFFFFFFLL;
                if (dd == 2) {
                    if (fp16) { RadiusRunRange<2, true, false, false>(a2, a2.q0, a2.q1, 0, I64M, 0, I64M); }
                    else { RadiusRunRange<2, false, false, false>(a2, a2.q0, a2.q1, 0, I64M, 0, I64M); }
                } else {
                    if (fp16) { RadiusRunRange<3, true, false, false>(a2, a2.q0, a2.q1, 0, I64M, 0, I64M); }
                    else { RadiusRunRange<3, false, false, false>(a2, a2.q0, a2.q1, 0, I64M, 0, I64M); }
                }
                okv[t] = 1;'''
C = '''                g_stage[t].store(ok ? 1 : 0) ;
                if (!ok) {   // 与 Process() 同构：一致回退到出厂标量链
                    if (dd == 2) {
                        if (fp16) { RadiusRunRange<2, true>(a2); } else { RadiusRunRange<2, false>(a2); }
                    } else {
                        if (fp16) { RadiusRunRange<3, true>(a2); } else { RadiusRunRange<3, false>(a2); }
                    }
                    g_stage[t].store(2);
                }'''
D = '''                g_stage[t].store(1);'''
E = '''        okc = (hit < 0) or (nok == (40 if hit else 0))'''
F = '''        okc = (nok == 40)   # [v2047] 40 核都跑完整流水（没有 CSR 旁路）'''

for x, y in ((A, B), (C, D), (E, F)):
    assert t.count(x) == 1, (t.count(x), x[:60])
    t = t.replace(x, y)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched; CRLF =', io.open(P, 'rb').read().count(b'\r\n'))
