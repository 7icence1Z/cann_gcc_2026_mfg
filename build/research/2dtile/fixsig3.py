# -*- coding: utf-8 -*-
"""补丁 3：把 `ixs` 从 `ReinterpretCast` 视图改成**另一张独立表**（逐字对齐 v344 的布局）。

为什么改：v344 的真机形态里 `idx`(uint32, Gather 用) 与 `ix`(int32, CreateVecIndex/GatherMask 用)
是**两条独立声明**（v344 L1421 `LocalTensor<uint32_t> idx(...)` / L1428 `LocalTensor<int32_t> ix(...)`）。
`ReinterpretCast<uint32_t>()` 本仓确有真机先例（v344 L1373 把 uint8 掩码转 uint32），但
`uint32_t -> int32_t` 这个**具体实例**没有逐字先例 ⇒ 按 lead 的"宁可加一张表"取更硬的写法。
代价：多 NB*4 B UB（建表仍是**每核一次**，多一条 SetValue，不在块循环里）。
"""
import hashlib
import io
import sys

OPS = 'ops/radius'
REPS = [
    # A) UB 里给 ixs 开第二个槽
    ("    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);\n",
     "    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);\n"
     "    const uint32_t oIXS = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);"
     "   // int32 索引表（另开一块，见 v344 L1421/L1428 两张表并存）\n", 2),
    # B) 声明：独立张量，不再 ReinterpretCast
    ("    LocalTensor<int32_t>  ixs = ix.ReinterpretCast<int32_t>();"
     "            // 同一块内存的 int32 视图：CreateVecIndex/GatherMask 只吃 int32\n",
     "    LocalTensor<int32_t>  ixs (TPosition::VECCALC, oIXS, (uint32_t)NB);"
     "   // CreateVecIndex/GatherMask 的 int32 表（真机法则，v344 L1428 同形）\n", 2),
    # C) 建表：一个循环写两张表（每核一次，不进块循环）
    ("    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {\n"
     "        ix.SetValue(e, e * (uint32_t)(DD * 4));\n"
     "    }\n",
     "    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {\n"
     "        ix.SetValue(e, e * (uint32_t)(DD * 4));\n"
     "        ixs.SetValue(e, (int32_t)(e * (uint32_t)(DD * 4)));\n"
     "    }\n", 2),
    # D) 平面路（NRC_GM_PLANE=1，当前恒 0 = 死代码）：两张表都要恒等
    ("    CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);\n",
     "    CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);\n"
     "    for (uint32_t e = 0; e < (uint32_t)NB; ++e) { ix.SetValue(e, e); }\n", 2),
]


def main():
    p = '%s/v347-densefp16/op_kernel/radius.cpp' % OPS
    s = io.open(p, encoding='utf-8', newline='').read()
    print('before md5 %s  %d B' % (hashlib.md5(s.encode('utf-8')).hexdigest().upper(),
                                   len(s.encode('utf-8'))))
    bad = 0
    for old, new, want in REPS:
        got = s.count(old)
        if got != want:
            print('  !! 锚点 %d 次（期望 %d）: %r' % (got, want, old[:70]))
            bad += 1
            continue
        s = s.replace(old, new)
        print('  ok x%d  %s' % (got, old.strip()[:64]))
    if bad:
        print('未写入（%d 处锚点不匹配）' % bad)
        return 1
    s = s.replace('\r\n', '\n')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    print('after  md5 %s  %d B  crlf %d  lines %d' % (
        hashlib.md5(s.encode('utf-8')).hexdigest().upper(), len(s.encode('utf-8')),
        s.count('\r\n'), s.count('\n')))
    print('ReinterpretCast 残留 = %d' % s.count('ix.ReinterpretCast'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
