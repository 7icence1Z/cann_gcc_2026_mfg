# -*- coding: utf-8 -*-
# 触发器率测量：把非连续回退臂的写回**故意删掉**（只在我那一支，4 行锚点保唯一）
import io, sys
P = r'ops\radius\v2270-c6-batch\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
mode = sys.argv[1] if len(sys.argv) > 1 else 'probe'
ANCH = ('                    } else {\n'
        '                    for (int32_t tq = 0; tq < nb; ++tq) {\n'
        '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
        '                        if (kW && kScal) {\n')
INS = '                        if (kW && (!kScal)) { continue; }   // [PROBE] 非连续臂不计\n'
if mode == 'probe':
    assert s.count(ANCH) == 1, s.count(ANCH)
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s.replace(ANCH, ANCH + INS))
    print('PROBE ON')
else:
    assert s.count(INS) == 1
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s.replace(INS, ''))
    print('PROBE OFF')
