# -*- coding: utf-8 -*-
"""一次性探针包 `ops/radius/zz-c3t4probe`（**用完即删，绝不提交**）。

只回答两个问题（lead 的 `csr_shaped` 路线可行性）：
  Q1 `RadiusGridScan<DD,FP16>` 之后的 `RadiusTile4Scan`，对 c3（D=2/fp16/k=32/n=16540/!seg）
     到底 `return true` 还是 `false`？
  Q2 一旦 `USE_CSR=0`（host 关掉 c3 那族的 `csr_shaped`），`L3506` 的 `RadiusUbDirect` 会对 fp16
     打开，且它在 Tile4 **之前** —— 它对 c3 是 `true`（抢走）还是 `false`（让位）？
做法：把两处 `if constexpr` 条件临时放开 + 在调用点 `fprintf(stderr, ...)`（本地 shim TU 是普通 C++）。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-c3t4probe')

if os.path.exists(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8').read()

# 0) 探针需要 <cstdio>（真机不用；这是本地 shim TU 专用包）
s = s.replace('#include "kernel_operator.h"',
              '#include "kernel_operator.h"\n#include <cstdio>   // [probe-only] 本地 shim TU 用', 1)

# 1) RadiusUbDirect：临时对所有 !SMALL_US 打开（模拟 USE_CSR=0 的 fp16 后果）
old = '    if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {\n' \
      '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n' \
      '    }'
assert s.count(old) == 1
new = ('    if constexpr (!SMALL_US) {            // [probe] 原式: (!USE_CSR || (!FP16 && DD == 2))\n'
       '        const bool ubd = RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
       '        std::fprintf(stderr, "[UBD] ret=%d fp16=%d DD=%d nq=%d n=%lld k=%lld m=%lld\\n",\n'
       '                     (int)ubd, (int)FP16, (int)DD, (int)(qs1 - qs0),\n'
       '                     (long long)a.n, (long long)a.k, (long long)a.m);\n'
       '        if (ubd) { return; }\n'
       '    }')
s = s.replace(old, new)

# 2) Tile4Scan：临时放开 `if constexpr (!USE_CSR)`（两处：fp32 与 fp16）
oldf = ('            if constexpr (!USE_CSR) {\n'
        '                if (RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
        '            }')
assert s.count(oldf) == 1
newf = ('            if constexpr (true) {              // [probe] 原式: (!USE_CSR)\n'
        '                const bool t4 = RadiusTile4Scan<DD, false>(a, qs0, qs1, a0, b0, a1, b1);\n'
        '                std::fprintf(stderr, "[T4] fp32 ret=%d nq=%d n=%lld k=%lld\\n",\n'
        '                             (int)t4, (int)(qs1 - qs0), (long long)a.n, (long long)a.k);\n'
        '                if (t4) { return; }\n'
        '            }')
s = s.replace(oldf, newf)

oldh = ('            if constexpr (!USE_CSR) {\n'
        '                if (RadiusTile4Scan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
        '            }')
assert s.count(oldh) == 1
newh = ('            if constexpr (true) {              // [probe] 原式: (!USE_CSR)\n'
        '                const bool t4 = RadiusTile4Scan<DD, true>(a, qs0, qs1, a0, b0, a1, b1);\n'
        '                std::fprintf(stderr, "[T4] fp16 ret=%d nq=%d n=%lld k=%lld\\n",\n'
        '                             (int)t4, (int)(qs1 - qs0), (long long)a.n, (long long)a.k);\n'
        '                if (t4) { return; }\n'
        '            }')
s = s.replace(oldh, newh)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote', P, len(s.encode('utf-8')), 'B md5', hashlib.md5(s.encode('utf-8')).hexdigest())
print('CRLF', s.count('\r'))
