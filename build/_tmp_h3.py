import io, os, re
def rd(p):
    return io.open(p, 'r', encoding='utf-8', newline='').read().split('\n')
A = rd('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp')
B = rd('ops/radius/v2251-us4-noh5/op_kernel/radius.cpp')

def show(S, tag, pat, lo=2400, hi=3000):
    print('--- %s ---' % tag)
    for i in range(lo, hi):
        t = S[i-1]
        if re.search(pat, t):
            print('%4d %s' % (i, t.rstrip()[:150]))

# cS 的声明与容量
show(A, 'v2221 cS/oCS 声明', r'oCS|LocalTensor<[a-z0-9_]+> cS| cS\(|tmpf.*o[A-Z]|o[A-Z0-9]+\s*=', 2360, 2440)
print()
show(A, 'v2221 !segA 块（tmpf + Adds 截断）', r'tmpf|cS\[rowOff\]|GatherMask\(cS|Adds\(cS', 2700, 2790)
print()
show(B, 'v2251 !segA 块', r'tmpf|cS\[rowOff\]|GatherMask\(cS|Adds\(cS', 2700, 2790)
