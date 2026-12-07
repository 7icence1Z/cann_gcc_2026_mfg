# -*- coding: utf-8 -*-
"""us4f_arith5.py: 在 ops/radius/v2334-arith5 上做**唯一变量**：
D=3 距离链（L2612-2627）重排 —— 三条 diff 先全落、三条平方并行、((s0+s1)+s2) 归约。
语义逐 lane 等价（同样的 op、同样的两次舍入、同样的加法次序），只改调度。"""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2334-arith5\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t and not t.startswith('\ufeff')

old = '''        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(tt, tt, tt, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }
            PipeBarrier<PIPE_V>();
            Mul(tt, tt, tt, (uint32_t)tl);
            PipeBarrier<PIPE_V>();
            Add(d2, d2, tt, (uint32_t)tl);
        }
'''

new = '''        //   ===== [v2334 · 唯一变量] D=3 距离链**重排**：三条 diff 先全落、三条平方并行、((s0+s1)+s2) 归约 =====
        //   改前（父包）：d0 的 (Adds,Mul) 与 d1 的 (Adds,Mul) 交替烧同一块 `tt`，随后 `Add(d2,tt)`
        //     ⇒ 第三条坐标的 `Adds(tt,…)` 必须等前一笔 `Add(d2,d2,tt)` **读完** `tt`（WAR）才能发，
        //       依赖深度 6 条向量 op（Adds→Mul→Adds→Mul→Add→Adds→Mul→Add 里串起来的那 6 条）。
        //   改后：三条 diff 落**三个独立缓冲**（`d2` / `tt` / `c2d`= 点数据缓冲 `raw` 的 24 KB 已死区，
        //     见 L2541-2543 `Gather` 之后 `raw` 在批循环内不再被读），三条 `Mul` 互不依赖，
        //     最后两笔 `Add` 按 ((s0+s1)+s2) —— **与父包逐 lane 同式、同两次舍入、同加法次序**。
        //   ⇒ op 条数不变（8 条），改的只是依赖深度 6 → 3（第三条坐标不再等第一批的归约）。
        //   ⚠️ 为什么不是 5 条：见 `NOTES.md`「条数下界」——同形态（先减、再平方、再相加）的算术下界就是
        //     3(diff)+3(平方)+2(归约)=8；要 5 只能换公式（展开 `|x|²-2x·y+|y|²` 或 FMA），两者都改舍入 ⇒ 不采用。
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        if (DD == 3) {
            for (int32_t t = 0; t < rem; ++t) { Adds(c2d[t * asw], c2, -yy2[t], al); }
        }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        Mul(tt, tt, tt, (uint32_t)tl);
        if (DD == 3) { Mul(c2d, c2d, c2d, (uint32_t)tl); }
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            Add(d2, d2, c2d, (uint32_t)tl);
        }
'''
assert t.count(old) == 1
t = t.replace(old, new, 1)

# c2d 的声明：紧跟 raw 的声明之后（同址，`raw` 在批循环内已死）
decl_old = '    LocalTensor<float>    raw  (TPosition::VECCALC, oRAW,  NB * 3u);\n'
decl_new = ('    LocalTensor<float>    raw  (TPosition::VECCALC, oRAW,  NB * 3u);\n'
            '    //   [v2334] D=3 第三条坐标的 diff 落点：**复用 `raw` 的 24 KB 死区**（`Gather` 之后本函数不再读 raw）。\n'
            '    //     `tl <= 4096`、`as` 与 `al` 同为 2048 档 ⇒ `c2d[t*asw + al) <= 4096` 恒不越 6144 float 的容量。\n'
            '    LocalTensor<float>    c2d  (TPosition::VECCALC, oRAW,  NB * 3u);\n')
assert t.count(decl_old) == 1
t = t.replace(decl_old, decl_new, 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('ok bytes=%d crlf=%d' % (len(t), t.count('\r\n')))
