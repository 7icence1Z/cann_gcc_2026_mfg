# -*- coding: utf-8 -*-
# 临时：在循环 3 末尾，用同一个 mask 再压实一次 bin1，落到 Sid 的闲置区 [384,464)，
#       再把它通过"答案通道"吐出来 ⇒ 直接看 CompareScalar(kf==1) 到底选了哪些 lane
import io

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'
BAK = ROOT + r'\build\_bak_radius.cpp'

s = io.open(BAK, encoding='utf-8', newline='').read()

# 1) 循环 3 的 chunk 循环体末尾（bin 循环之后）加一次 bin1 的重复压实
old = '''            cntb[b] = (int32_t)(((cntb[b] + (int32_t)sv) + 7) / 8 * 8);   // 运行指针也保持 8 对齐
        }
    }'''
new = '''            cntb[b] = (int32_t)(((cntb[b] + (int32_t)sv) + 7) / 8 * 8);   // 运行指针也保持 8 对齐
        }
        {   // [DBG] 同一 mask 再压一次 bin0/1，落到闲置区 [384,464) 供 dump
            CompareScalar(mkq, kf, 1.0f, CMPMODE::EQ, (uint32_t)al);
            PipeBarrier<PIPE_V>();
            uint64_t svx = 0;
            GatherMask(Sid[384], idc, mkq.ReinterpretCast<uint32_t>(), true,
                       (uint32_t)al, {1, 1, 0, 0}, svx);
            Sid.SetValue(383u, (int32_t)svx);   // 记录个数
        }
    }'''
assert s.count(old) == 1
s = s.replace(old, new, 1)

# 2) 答案通道吐 Sid[384+...) 与计数
old2 = '''            const int64_t slot = qi * kk;'''
body = '''            best[0] = (int64_t)(Sid.GetValue(383u));
            best[1] = (int64_t)(Sid.GetValue((uint32_t)(384 + (int32_t)q * 3)) >> 2);
            best[2] = (int64_t)(Sid.GetValue((uint32_t)(385 + (int32_t)q * 3)) >> 2);
            best[3] = (int64_t)(Sid.GetValue((uint32_t)(386 + (int32_t)q * 3)) >> 2);
            nh = 4;
'''
s = s.replace(old2, body + old2, 1)
io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
print('mask-probe installed')
