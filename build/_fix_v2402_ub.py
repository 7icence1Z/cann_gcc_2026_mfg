# -*- coding: utf-8 -*-
"""v2402 修正: 暂存区改到 tail 真正空闲且不与 dist/term/work/hits 别名的四个平面。"""
import io, hashlib

P = 'ops/radius/v2402-c5cells/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in s

OLD = """    LocalTensor<float> s0 = u.raw, s1 = u.raw[u.slab], s2 = u.raw[2*u.slab];
    LocalTensor<float> sI = u.plane(0);
"""
NEW = """    // tail 期真正空闲、且不与 dist/term/work/hits 别名的四个平面:
    //   stride(0 KB, u32 2048, 只有 Load/Gather 用) / serial(8 KB, 只有扫点用)
    //   plane(0)(16 KB, 与 i32/o0row/o1row 别名) / plane(1)(24 KB, 与 tie 输出别名)
    // 后两者只被 ExactFast 复用, 而四段压实全部发生在第一次 ExactFast 之前 => 安全。
    LocalTensor<float> s0 = u.stride.template ReinterpretCast<float>();
    LocalTensor<float> s1 = u.serial;
    LocalTensor<float> s2 = u.plane(0);
    LocalTensor<float> sI = u.plane(1);
"""
assert s.count(OLD) == 1
s = s.replace(OLD, NEW)
OLD2 = """// UB: 暂存区只借扫点已结束的死区 u.raw(3*2048 float) 与 u.plane(0)(2048 float), 不改 RadiusCellUB 布局,"""
NEW2 = """// UB: 暂存区只借扫点已结束的死区 u.stride/u.serial/u.plane(0)/u.plane(1)(各 2048 float), 不改 RadiusCellUB 布局,"""
assert s.count(OLD2) == 1
s = s.replace(OLD2, NEW2)
assert '\r' not in s
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
b = io.open(P, 'rb').read()
print('bytes', len(b), 'CRLF', b.count(b'\r\n'), 'md5', hashlib.md5(b).hexdigest())
