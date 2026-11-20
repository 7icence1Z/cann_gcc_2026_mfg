# -*- coding: utf-8 -*-
"""v08 = v07 + 用 volatile 钉死每次乘法的 fp32 舍入（禁止乘加融合）。

依据：v07（扫描窗 [ptr_x[b], N)）把失配从 199 个元素降到 13 个，
剩下 13 = 5 个中间位置 j 不同 + 4 个尾部翻转，全部贴着 d2 == r*r 边界。
golden 是 numpy：((x-y)**2).sum(1) 是两趟独立运算，乘积各自舍入到 float32 再相加；
我的源码写成单个表达式 a0*a0 + a1*a1，clang 默认允许收缩成 FMA ⇒ 边界判定翻转。
volatile 让每个乘积必须先存成 float32 再参与加法，与 numpy 的舍入序列一致。
"""
import shutil
from pathlib import Path

SRC = Path(r'ops\radius\v07')
DST = Path(r'ops\radius\v08')
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / 'op_kernel' / 'radius.cpp'
s = p.read_text(encoding='utf-8')

old = """    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RadiusHalf2Float(p[0]) - y0;
        float a1 = RadiusHalf2Float(p[1]) - y1;
        float d2 = a0 * a0 + a1 * a1;
        if (DD == 3) {
            float a2 = RadiusHalf2Float(p[2]) - y2;
            d2 = d2 + a2 * a2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a0 = p[0] - y0;
    float a1 = p[1] - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        float a2 = p[2] - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
"""
assert old in s, 'dist2 body'

new = """    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        float a0 = RadiusHalf2Float(p[0]) - y0;
        float a1 = RadiusHalf2Float(p[1]) - y1;
        volatile float s0 = a0 * a0;   // [v08] 强制舍入到 fp32，禁止融合成 FMA
        volatile float s1 = a1 * a1;
        float d2 = s0 + s1;
        if (DD == 3) {
            float a2 = RadiusHalf2Float(p[2]) - y2;
            volatile float s2 = a2 * a2;
            d2 = d2 + s2;
        }
        return d2;
    }
    __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
    float a0 = p[0] - y0;
    float a1 = p[1] - y1;
    volatile float s0 = a0 * a0;       // [v08] 同 numpy：先舍入乘积，再相加
    volatile float s1 = a1 * a1;
    float d2 = s0 + s1;
    if (DD == 3) {
        float a2 = p[2] - y2;
        volatile float s2 = a2 * a2;
        d2 = d2 + s2;
    }
    return d2;
"""
s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8', newline='\n')
print('v08 patched, bytes =', len(s.encode('utf-8')))
