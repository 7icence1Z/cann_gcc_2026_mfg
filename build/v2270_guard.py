# -*- coding: utf-8 -*-
# ② 加运行期连续性守卫：只有「本批 qi 确实连续」才合并成 1 次 DMA，否则逐行（与基线逐字节同构）
import io, sys
P = r'ops\radius\v2270-c6-batch\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

old = (
'                    if (false) {\n'
'                        // [v2270] gST 合并写：本核查询号连续（阶段 6 用 gST[(q0+tb)*rst] 连续读回、\n'
'                        //   与 gO1[(q0+tb)*kk] 逐行配对写，基线 8/8 Pass 已证 qi ≡ 本核行号）⇒\n'
'                        //   nb 行 u.row32（行距 kk8 ≡ rst）与 gST[qi0*rst] 逐字节同构，1 次 DMA 取代 nb 次。\n'
'                        const int64_t qi0 = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);\n'
'                        RPAD((int64_t)qi0 * (int64_t)rst * 4, (int64_t)nb * (int64_t)rst * 4);\n'
'                        DataCopyPad(gST[(uint32_t)(qi0 * rst)], u.row32,\n'
'                                    {1u, (uint32_t)(nb * rst * 4), 0u, 0u, 0u});\n'
'                    } else {\n'
)
new = (
'                    // [v2270] gST 合并写：本批 nb 行的行距恰为 kk8 ≡ rst ⇒ 与 gST 行区逐字节同构，\n'
'                    //   只要本批 qi 连续就能把 nb 次 64 B DMA 合成 1 次 nb*rst*4 B。\n'
'                    //   ★可行性**不在设计里假设**，而是每批用 nb 次 UB 标量读实测（≈7.4 cyc/条）；\n'
'                    //     不连续就退回逐行臂（与基线逐字节同构）⇒ 永远不会写错行。\n'
'                    int64_t qi0m = 0;\n'
'                    bool kwCont = false;\n'
'                    if (kW && (!kScal)) {\n'
'                        qi0m = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);\n'
'                        kwCont = true;\n'
'                        for (int32_t tt = 0; tt < nb; ++tt) {\n'
'                            if ((int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tt)) != qi0m + (int64_t)tt) {\n'
'                                kwCont = false; break;\n'
'                            }\n'
'                        }\n'
'                    }\n'
'                    if (kwCont) {\n'
'                        RPAD((int64_t)qi0m * (int64_t)rst * 4, (int64_t)nb * (int64_t)rst * 4);\n'
'                        DataCopyPad(gST[(uint32_t)(qi0m * rst)], u.row32,\n'
'                                    {1u, (uint32_t)(nb * rst * 4), 0u, 0u, 0u});\n'
'                    } else {\n'
)
assert s.count(old) == 1, s.count(old)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new))
print('BISECT-> GUARD installed')
