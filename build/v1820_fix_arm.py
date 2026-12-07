# -*- coding: utf-8 -*-
"""对 build/v1820_arm_patch.py 里的 ARM 串做一次定点修补（幂等：缺锚点就报错退出）。"""
import io
import sys

P = r'build\v1820_arm_patch.py'
REP = [
    ("    if (a.seg || a.probe) { return false; }",
     "    if (a.seg || a.probe) { V1820_GATE(11); return false; }"),
    ("    if (!(a.r > 0.0f)) { return false; }",
     "    if (!(a.r > 0.0f)) { V1820_GATE(12); return false; }"),
    ("    if (kk <= 0 || kk > (int64_t)KMAX) { return false; }",
     "    if (kk <= 0 || kk > (int64_t)KMAX) { V1820_GATE(13); return false; }"),
    ("    if (nq <= 0 || n < 256 || n > 8192) { return false; }",
     "    if (nq <= 0 || n < 256 || n > 8192) { V1820_GATE(14); return false; }"),
    ("    if (cap1 > 1024 || cs * NB1 > n + 16384) { return false; }",
     "    if (cap1 > 1024 || cs * NB1 > n + 16384) { V1820_GATE(15); return false; }"),
    ("    if (ubEnd > (188u * 1024u)) { return false; }",
     "    if (ubEnd > (188u * 1024u)) { V1820_GATE(16); return false; }"),
    ("    if (ovf) { return false; }",
     "    if (ovf) { V1820_GATE(17); return false; }"),
    ("        if (nch > (int32_t)MCH) { return false; }",
     "        if (nch > (int32_t)MCH) { V1820_GATE(18); return false; }"),
    ("            if (g >= 3 && win > (int32_t)QCH) { return false; }",
     "            if (g >= 3 && win > (int32_t)QCH) { V1820_GATE(19); return false; }"),
    ("        const int32_t bl  = len & ~7;\n"
     "        if (bl > 0) { DataCopy(raw, gx[(uint32_t)(st * DD)], (uint32_t)(bl * DD)); }",
     "        const int32_t nf8 = (int32_t)(((len * DD) + 7) & ~7);   // ≥ len*DD ⇒ 尾部点也进 UB\n"
     "        DataCopy(raw, gx[(uint32_t)(st * DD)], (uint32_t)nf8);"),
    ("                    const int64_t id = (int64_t)(vo >> 3);            // 字节偏移 / (DD·4) = 点号",
     "                    const int64_t id = (int64_t)(vo >> 2);            // C 存 4·rank ⇒ /4 = 点号"),
    ("        const int32_t qbl = qn & ~7;\n"
     "        const int32_t qal = ((qn + 7) / 8) * 8;\n"
     "        if (qbl > 0) { DataCopy(raw, gy[(uint32_t)(qb * DD)], (uint32_t)(qbl * DD)); }",
     "        const int32_t qf8 = ((qn * DD) + 7) & ~7;\n"
     "        DataCopy(raw, gy[(uint32_t)(qb * DD)], (uint32_t)qf8);"),
    ("        Gather(qv0, raw, id8u, 0u, (uint32_t)qal);            // 查询的 y0 / y1 两个平面\n"
     "        Gather(qv1, raw, id8u, 4u, (uint32_t)qal);\n"
     "        SetFlag<HardEvent::V_S>(0);\n"
     "        WaitFlag<HardEvent::V_S>(0);\n"
     "        for (int32_t t = qbl; t < qn; ++t) {                   // 尾部 < 8 条查询：标量读（同基线做法）\n"
     "            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qb + t) * DD;\n"
     "            qv0.SetValue((uint32_t)t, yf[0]);\n"
     "            qv1.SetValue((uint32_t)t, yf[1]);\n"
     "        }\n"
     "        PipeBarrier<PIPE_ALL>();",
     "        Gather(qv0, raw, id8u, 0u, (uint32_t)qn);             // 查询的 y0 / y1 两个平面\n"
     "        Gather(qv1, raw, id8u, 4u, (uint32_t)qn);             //   （qf8 已盖住尾部不满 8 的查询）\n"
     "        SetFlag<HardEvent::V_S>(0);\n"
     "        WaitFlag<HardEvent::V_S>(0);"),
]


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    if 'V1820_GATE(11)' in s:
        print('already fixed')
        return 0
    for a, b in REP:
        n = s.count(a)
        if n != 1:
            print('anchor count %d for %r' % (n, a[:70]))
            return 1
        s = s.replace(a, b, 1)
    if b'\r\n' in s.encode('utf-8'):
        print('CRLF leaked')
        return 1
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
    print('fixed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
