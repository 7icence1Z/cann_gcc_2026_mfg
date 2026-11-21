"""v457: read the AIC's GM argument values back through `out`.

AIV arm is a pure no-op so nothing overwrites `out`; the AIC stores the raw
`workspace` argument, GetUserWorkspace(workspace), the block index and a canary
into out[0..3] with scalar GM stores. The harness (r6_16) dumps ho[0..7].
"""
import io, os

SRC = r'ops/radius/v450-aicuserws'
k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
s = io.open(k, encoding='utf-8', errors='surrogateescape', newline='').read()

HEAD_MARK = '// AIC: \u53ea\u505a DMA + cube\uff0c\u65e0\u4efb\u4f55\u6807\u91cf GM \u8bbf\u95ee\n'
TAIL_MARK = '// AIV: Process() \u4e4b\u540e\u6570 0x10'
head, tail = s[:s.index(HEAD_MARK)], s[s.index(TAIL_MARK):]

BODY = '''// AIC: publish the argument values themselves through `out` (scalar GM stores).
__aicore__ inline void AicBody(GM_ADDR wsGm, GM_ADDR outGm)
{
    if (GetBlockIdx() != 0) { return; }
    GlobalTensor<int64_t> go;
    go.SetGlobalBuffer(reinterpret_cast<__gm__ int64_t *>(outGm), 64);
    go.SetValue(0, (int64_t)(uintptr_t)wsGm);
    go.SetValue(1, (int64_t)(uintptr_t)GetUserWorkspace(wsGm));
    go.SetValue(2, (int64_t)GetBlockIdx());
    go.SetValue(3, (int64_t)0x1234);
}
'''

t = head + BODY + '\n' + tail

# AIV arm -> pure no-op (line-based, so indentation cannot break the match)
L = t.split('\n')
i0 = next(i for i, x in enumerate(L) if 'if ASCEND_IS_AIV {' in x)
i1 = next(i for i, x in enumerate(L) if '} else {' in x and i > i0)
ind = ' ' * (len(L[i0]) - len(L[i0].lstrip()))
L[i0 + 1:i1] = [ind + '    // [v457] AIV arm is a pure no-op so that `out` keeps the AIC dump',
                ind + '    (void)x; (void)y; (void)ptr_x; (void)ptr_y; (void)tiling_data;',
                ind + '    return;']
t = '\n'.join(L)

CALL_OLD = 'radprobe::AicBody(GetUserWorkspace(workspace));'
CALL_NEW = 'radprobe::AicBody(workspace, out);'
assert t.count(CALL_OLD) == 1, ('call', t.count(CALL_OLD))
t = t.replace(CALL_OLD, CALL_NEW)

out = os.path.join(r'build', 'devlab', 'v457_dump.cpp')
io.open(out, 'w', encoding='utf-8', newline='\n').write(t)
g = io.open(out, encoding='utf-8', newline='').read()
print('%-26s %6d B braces %+d' % (out, len(g.encode('utf-8')), g.count('{') - g.count('}')))

# ---- patch the harness so it prints the first 8 int64 of `out` ----
h = io.open(r'build/devlab/r6_13_run.sh', encoding='utf-8', errors='surrogateescape', newline='').read()
anchor = 'CK(aclrtMemcpy(ho.data(), bo, dout, bo, ACL_MEMCPY_DEVICE_TO_HOST));\n'
add = (anchor +
       '    { printf("  DUMP"); for (int _z = 0; _z < 8; ++_z)'
       ' printf(" %lld", (long long)ho[(size_t)_z]);'
       ' printf("   ws=%p wsSize=%llu\\n", ws, (unsigned long long)wsSize); }\n')
assert h.count(anchor) == 1, h.count(anchor)
h = h.replace(anchor, add)
ho = os.path.join(r'build', 'devlab', 'r6_16_run.sh')
io.open(ho, 'w', encoding='utf-8', newline='').write(h)
print('%-26s %6d B' % (ho, len(h.encode('utf-8'))))
