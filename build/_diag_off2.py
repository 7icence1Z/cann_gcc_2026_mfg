# -*- coding: utf-8 -*-
"""诊断二(改法): 恢复 gate, 在调用处短路 => Exact4 一次都不进, 只走原路。
   用来判定 cbase=0 重定向是否伤到原路。mode=on 恢复正常。"""
import io, sys

P = 'ops/radius/v2402-c5cells/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
mode = sys.argv[1]

G_OFF = "    if (true) { return false; }   // DIAG: 机制整体关闭"
G_ON = "    if (DD != 3 || nq < 12 || used < 256 || used > u.slab) { return false; }"
if s.count(G_OFF) == 1:
    s = s.replace(G_OFF, G_ON)
    print('gate restored')

C_ON = "                if (!RadiusCellExact4<DD>(a,u,epoch,first,nq,used)) {"
C_OFF = "                if (true || !RadiusCellExact4<DD>(a,u,epoch,first,nq,used)) {   // DIAG"
if mode == 'off':
    assert s.count(C_ON) == 1
    s = s.replace(C_ON, C_OFF)
else:
    assert s.count(C_OFF) == 1
    s = s.replace(C_OFF, C_ON)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('caller mode', mode)
