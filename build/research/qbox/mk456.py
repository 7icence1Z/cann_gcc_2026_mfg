"""v456: can the AIC DMA from the OUTPUT tensor (arg 5)?

s0f : plain 4 KB DataCopy from `out`.  Together with v453 s0a (input x: OK) and
      s0b/s0c/s0e (workspace: always MTE-invalid) this pins down whether the AIC's
      GM argument slots are usable, i.e. whether `out` can serve as cube scratch.
"""
import io, os

SRC = r'ops/radius/v450-aicuserws'
k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

HEAD_MARK = '// AIC: \u53ea\u505a DMA + cube\uff0c\u65e0\u4efb\u4f55\u6807\u91cf GM \u8bbf\u95ee\n'
TAIL_MARK = '// AIV: Process() \u4e4b\u540e\u6570 0x10'
head, tail = s[:s.index(HEAD_MARK)], s[s.index(TAIL_MARK):]

BODY = '''// AIC: single plain DMA from the output tensor (arg 5), 4 KB.
__aicore__ inline void AicBody(GM_ADDR wsGm, GM_ADDR outGm)
{
    (void)wsGm;
    if (GetBlockIdx() != 0) { return; }
    GlobalTensor<float> go;
    go.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(outGm), 4096);
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    DataCopy(l1a, go, 1024);
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

CALL_OLD = '        radprobe::AicBody(GetUserWorkspace(workspace));\n'
CALL_NEW = '        radprobe::AicBody(GetUserWorkspace(workspace), out);\n'

t = head + BODY + '\n' + tail
assert t.count(CALL_OLD) == 1
t = t.replace(CALL_OLD, CALL_NEW)
out = os.path.join(r'build', 'devlab', 'v456_s0f.cpp')
io.open(out, 'w', encoding='utf-8', newline='\n').write(t)
g = io.open(out, encoding='utf-8', newline='').read()
print('%-24s %6d B braces %+d' % (out, len(g.encode('utf-8')), g.count('{') - g.count('}')))
