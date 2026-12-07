# -*- coding: utf-8 -*-
"""[v711 临时探针 R2] 查询阶段：查询格 / 每格 AABB 拒绝情况 / 每格命中数 / 每查询总数。--revert 摘掉。"""
import sys

P = r'ops\radius\v711-c6space\op_kernel\radius.cpp'

MARKS = [
    # 1. 查询格
    ('        Duplicate(bmi, (int32_t)0, (uint32_t)nwds);',
     '#ifdef V711_DBG\n'
     '        if (i == qs0) {\n'
     '            fprintf(stderr, "[dbg] q=%lld y=[%g,%g] qcell=[%lld,%lld]\\n", (long long)i,\n'
     '                    (double)yy0, (double)yy1, (long long)qc0, (long long)qc1);\n'
     '        }\n'
     '#endif\n'),
    # 2. 每格 AABB 盒与拒绝判定
    ('                const int32_t cst = stt.GetValue((uint32_t)c);',
     '#ifdef V711_DBG\n'
     '                if (i == qs0) {\n'
     '                    fprintf(stderr, "   cell c=%lld len=%d dx=%g dy=%g box0=[%g,%g]\\n",\n'
     '                            (long long)c, (int)clen, (double)dx, (double)dy, (double)alo0, (double)ahi0);\n'
     '                }\n'
     '#endif\n'),
    # 3. 每格命中数
    ('                int32_t nh = (int32_t)selv;\n'
     '                if (nh > (int32_t)cul) { nh = (int32_t)cul; }',
     '#ifdef V711_DBG\n'
     '                if (i == qs0) {\n'
     '                    fprintf(stderr, "     hit c=%lld cul=%u selv=%llu\\n", (long long)c,\n'
     '                            (unsigned)cul, (unsigned long long)selv);\n'
     '                }\n'
     '#endif\n'),
    # 4. 每查询落盘槽数
    ('        // 空槽 `(-1,-1)`（题面契约）；写端与基线**非 burst** 形态逐字节同形',
     '#ifdef V711_DBG\n'
     '        if (i == qs0) { fprintf(stderr, "   -> cntq=%lld / kk=%lld\\n", (long long)cntq, (long long)kk); }\n'
     '#endif\n'),
]

def main():
    b = open(P, 'rb').read()
    if '--revert' in sys.argv:
        k = b.count(b'#ifdef V711_DBG')
        while b'#ifdef V711_DBG' in b:
            i = b.index(b'#ifdef V711_DBG')
            j = b.index(b'#endif\n', i) + len(b'#endif\n')
            b = b[:i] + b[j:]
        open(P, 'wb').write(b)
        print('reverted %d, bytes %d crlf %d' % (k, len(b), b.count(b'\r\n')))
        return 0
    for anchor, probe in MARKS:
        a = anchor.encode('utf-8')
        assert b.count(a) == 1, (anchor[:50], b.count(a))
        b = b.replace(a, probe.encode('utf-8') + a)
    open(P, 'wb').write(b)
    print('inserted %d, bytes %d crlf %d' % (len(MARKS), len(b), b.count(b'\r\n')))
    return 0

sys.exit(main())
