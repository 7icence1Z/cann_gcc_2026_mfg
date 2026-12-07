import io, os, shutil, hashlib, sys
P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
print('before', len(s.encode('utf-8')), 'CRLF', s.count('\r\n'))
shutil.copyfile(P, P + '.bakv2')

def rep(a, b, n=1):
    global s
    if s.count(a) != n:
        print('MISS(%d!=%d): %r' % (s.count(a), n, a[:90])); sys.exit(1)
    s = s.replace(a, b)

# 1) 远端哨兵：1e30 < 3e38 上界 => 会被开了口的谓词选中。改为 max float。
rep('    const float PSN = 1.0e30f;',
    '    const float PSN = 3.4e38f;   // 必须 > 3e38：谓词上界开着口（3e38）时哨兵仍要被排除')

# 2) 逐批查询号落地槽（selI 在 Cast 之后不稳定，改成显式隔离的 4 槽）
rep('    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 153600, 512};',
    '    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 153600, 512};\n'
    '    LocalTensor<int32_t> rqi  {TPosition::VECCALC, 156672, NB};')

# 3) P2/P3 标量补尾之前必须排空向量写（32B 粒度会盖到补的槽）
rep('        const int32_t nEnd = (nRes + got + 7) & ~7;',
    '        PipeBarrier<PIPE_ALL>();\n'
    '        const int32_t nEnd = (nRes + got + 7) & ~7;')
rep('        const int32_t qEnd = (nqc + got + 7) & ~7;',
    '        PipeBarrier<PIPE_ALL>();\n'
    '        const int32_t qEnd = (nqc + got + 7) & ~7;')

# 4) j 行：Adds(.., kk8) 已经把 gathJ[nh,kk8) 的 -1 一起搬过去，标量补尾 + 尾段 Duplicate 全冗余
rep('                Adds(rowI[jOf], gathJ, (int32_t)0, kk8);\n'
    '                for (int32_t t = nh; t < nh8; ++t) { rowI.SetValue(jOf + (uint32_t)t, (int32_t)-1); }\n'
    '                if (nh8 < kk8) { Duplicate(rowI[jOf + (uint32_t)nh8], (int32_t)-1, kk8 - nh8); }\n',
    '                Adds(rowI[jOf], gathJ, (int32_t)0, kk8);\n')

# 5) i 行：Duplicate 之后标量补尾 -> 先排空
rep('                if (nh > 0) {\n'
    '                    Duplicate(rowI[(uint32_t)(q * kk8)], qi, nh8);\n',
    '                if (nh > 0) {\n'
    '                    Duplicate(rowI[(uint32_t)(q * kk8)], qi, nh8);\n'
    '                    PipeBarrier<PIPE_ALL>();\n')

# 6) 循环 1 存查询号、循环 2 读它（跨 Cast 读同一个 selI 槽位＝两次读可能不同）
rep('                if (qi < 0 || qi >= (int32_t)m) { over = true; continue; }   // tripwire',
    '                if (qi < 0 || qi >= (int32_t)m) { over = true; continue; }   // tripwire\n'
    '                rqi.SetValue((uint32_t)q, qi);')
rep('                const int32_t qidx = (int32_t)selI.GetValue((uint32_t)(b + q));',
    '                const int32_t qidx = rqi.GetValue((uint32_t)q);')

open(P, 'w', encoding='utf-8', newline='').write(s)
b = io.open(P, 'rb').read()
print('after', len(b), 'CRLF', b.count(b'\r\n'), 'BOM', b[:3] == b'\xef\xbb\xbf',
      'md5', hashlib.md5(b).hexdigest())
