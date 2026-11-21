"""v459: plain 4 KB DMA from the raw workspace pointer at offset 0.

Every workspace probe so far added +16 KB (kWsA>>2 elements). Every probe that passed
used offset 0. This isolates the offset from the pointer.
"""
import io, os

SRC = r'ops/radius/v450-aicuserws'
k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

HEAD_MARK = '// AIC: \u53ea\u505a DMA + cube\uff0c\u65e0\u4efb\u4f55\u6807\u91cf GM \u8bbf\u95ee\n'
TAIL_MARK = '// AIV: Process() \u4e4b\u540e\u6570 0x10'
head, tail = s[:s.index(HEAD_MARK)], s[s.index(TAIL_MARK):]

BODY = '''// AIC: 4 KB DMA from the raw workspace pointer, offset 0.
__aicore__ inline void AicBody(GM_ADDR wsGm)
{
    if (GetBlockIdx() != 0) { return; }
    GlobalTensor<float> ga; ga.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(wsGm), 4096);
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    DataCopy(l1a, ga, 1024);
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

CALL_OLD = 'radprobe::AicBody(GetUserWorkspace(workspace));'
CALL_NEW = 'radprobe::AicBody(workspace);'

t = head + BODY + '\n' + tail
assert t.count(CALL_OLD) == 1
t = t.replace(CALL_OLD, CALL_NEW)
out = os.path.join(r'build', 'devlab', 'v459_off0.cpp')
io.open(out, 'w', encoding='utf-8', newline='\n').write(t)
g = io.open(out, encoding='utf-8', newline='').read()
print('%-26s %6d B braces %+d' % (out, len(g.encode('utf-8')), g.count('{') - g.count('}')))
