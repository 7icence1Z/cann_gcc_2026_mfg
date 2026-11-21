"""v453: two single-DMA probes that split "workspace pointer invalid" from "nd2nz descriptor invalid".

s0a : one plain DataCopy(L1 <- GM) from the *input tensor x*  (GM address known-good, AIV reads it).
s0b : the same plain DataCopy from GetUserWorkspace(workspace) (GM address in question).
Both use the 3-argument length form, not Nd2NzParams.
"""
import io, os, shutil

SRC = r'ops/radius/v450-aicuserws'
k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

HEAD_MARK = '// AIC: \u53ea\u505a DMA + cube\uff0c\u65e0\u4efb\u4f55\u6807\u91cf GM \u8bbf\u95ee\n'
TAIL_MARK = '// AIV: Process() \u4e4b\u540e\u6570 0x10'
i0 = s.index(HEAD_MARK)
i1 = s.index(TAIL_MARK)
head, tail = s[:i0], s[i1:]

B_HEAD = '''// AIC: single plain DMA from the user workspace. 3-arg length form, no Nd2NzParams.
__aicore__ inline void AicBody(GM_ADDR wsGm)
{
    if (GetBlockIdx() != 0) { return; }
    GlobalTensor<float> ga;
    ga.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(wsGm) + (kWsA >> 2), 4096);
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    DataCopy(l1a, ga, 1024);                                 // 4 KB, workspace GM
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

A_HEAD = '''// AIC: single plain DMA from the input tensor x (known-good GM address).
__aicore__ inline void AicBody(GM_ADDR wsGm, GM_ADDR xGm)
{
    (void)wsGm;
    if (GetBlockIdx() != 0) { return; }
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(xGm), 4096);
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    DataCopy(l1a, gx, 1024);                                 // 4 KB, input tensor GM
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
}
'''

CALL_OLD = '        radprobe::AicBody(GetUserWorkspace(workspace));\n'

for name, body, call in (
        ('s0b', B_HEAD, CALL_OLD),
        ('s0a', A_HEAD, '        radprobe::AicBody(GetUserWorkspace(workspace), x);\n')):
    t = head + body + '\n' + tail
    if t.count(CALL_OLD) != 1:
        print('CALL MARKER missing for', name, t.count(CALL_OLD))
        raise SystemExit(1)
    t = t.replace(CALL_OLD, call)
    out = os.path.join(r'build', 'devlab', 'v453_%s.cpp' % name)
    io.open(out, 'w', encoding='utf-8', newline='\n').write(t)
    g = io.open(out, encoding='utf-8', newline='').read()
    print('%-24s %6d B  braces %+d  AicBody %d  DataCopy %d'
          % (out, len(g.encode('utf-8')), g.count('{') - g.count('}'),
             g.count('inline void AicBody'), g.count('DataCopy(l1a')))
