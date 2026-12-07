# -*- coding: utf-8 -*-
"""查 A5 尾部锚点唯一性。"""
s = open('ops/radius/v2041-csr-v3/op_kernel/radius.cpp', encoding='utf-8', newline='').read()
cmt = '                    //   `row64` \u662f `u.hits` \u7684 int64 \u89c6\u56fe'
print('cmt', s.count(cmt))
tail = ('                    SetFlag<HardEvent::MTE3_V>(0);\n'
        '                    WaitFlag<HardEvent::MTE3_V>(0);\n'
        '                }\n'
        '                PipeBarrier<PIPE_ALL>();')
print('tail', s.count(tail))
pcn = '                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;'
print('pcn', s.count(pcn))
mp = ('                    //   `row64` \u662f `u.hits` \u7684 int64 \u89c6\u56fe \u21d2 MTE3 \u8bfb\u5b8c\u540e\u4e0b\u4e00\u67e5\u8be2\u7684 `GatherMask` \u624d\u80fd\u8986\u5199 `hits`\uff08WAR\uff09\u3002\n'
      '                    SetFlag<HardEvent::MTE3_V>(0);\n'
      '                    WaitFlag<HardEvent::MTE3_V>(0);\n'
      '                }\n'
      '                PipeBarrier<PIPE_ALL>();')
print('cmt+tail', s.count(mp))
