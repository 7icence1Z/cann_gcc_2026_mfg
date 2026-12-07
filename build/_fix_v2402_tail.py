# -*- coding: utf-8 -*-
"""v2402 修正二: 压实后的中性尾巴从 cnt4 起铺到 aa(而不是从 round8(cnt4) 起),
     彻底消掉 [cnt4, round8) 这几条"原始表残留"的假候选。"""
import io, hashlib

P = 'ops/radius/v2402-c5cells/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in s

OLD = """        const uint32_t tgn = (uint32_t)(aa-uu);
        if (tgn > 0) {
            for (int d=0; d<3; ++d) { Duplicate(u.packed(d)[off+uu], 1.0e30f, tgn); }
            Duplicate(u.packed(3)[off+uu], -1.0f, tgn);
            PipeBarrier<PIPE_ALL>();
        }"""
NEW = """        const uint32_t tgn = (uint32_t)(aa-cnt4[k]);
        if (tgn > 0) {
            for (int d=0; d<3; ++d) { Duplicate(u.packed(d)[off+cnt4[k]], 1.0e30f, tgn); }
            Duplicate(u.packed(3)[off+cnt4[k]], -1.0f, tgn);
            PipeBarrier<PIPE_ALL>();
        }"""
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)
assert '\r' not in s
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
b = io.open(P, 'rb').read()
print('bytes', len(b), 'CRLF', b.count(b'\r\n'), 'md5', hashlib.md5(b).hexdigest())
