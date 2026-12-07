# -*- coding: utf-8 -*-
"""v874-mte3later = v870-slim-mech + 把快路径的 MTE3_V 等待从「发起后立刻阻塞」挪到
「下一条查询复用行缓冲之前」。零语义变化（同一对 SetFlag/WaitFlag，只改位置），
目的是让两次 DataCopyPad 的 GM 落盘延迟被下一条查询的 6 条向量算术 + GatherMask 遮住。
"""
import pathlib
import shutil
import hashlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'ops' / 'radius' / 'v870-slim-mech'
DST = ROOT / 'ops' / 'radius' / 'v874-mte3later'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST / 'op_kernel' / 'radius.cpp'
t = p.read_text(encoding='utf-8')

# ---- 1) 循环前声明 wrote ----
A1 = '''    const int al = (used+63)&~63;
    int pending = 0;'''
B1 = '''    const int al = (used+63)&~63;
    int pending = 0;
    int wrote = 0;   // [v874] 是否有一笔 MTE3 落盘尚未被等待'''
assert t.count(A1) == 1, ('A1', t.count(A1))
t = t.replace(A1, B1)

# ---- 2) 快路径入口处等待上一笔（此时才真正需要行缓冲可写）----
A2 = '''            int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;'''
B2 = '''            int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;
            // [v874] 上一笔落盘完成后再复用 u.o0row/u.o1row：等待从这里开始，被本条查询的向量链遮住
            if (ok && wrote) { WaitFlag<HardEvent::MTE3_V>(0); wrote = 0; }'''
assert t.count(A2) == 1, ('A2', t.count(A2))
t = t.replace(A2, B2)

# ---- 3) 发起后不再立刻阻塞，只记 flag ----
A3 = '''                SetFlag<HardEvent::MTE3_V>(0);
                WaitFlag<HardEvent::MTE3_V>(0);
                u.counts.SetValue(q, kk);
                continue;'''
B3 = '''                SetFlag<HardEvent::MTE3_V>(0);
                wrote = 1;
                u.counts.SetValue(q, kk);
                continue;'''
assert t.count(A3) == 1, ('A3', t.count(A3))
t = t.replace(A3, B3)

# ---- 4) 返回前排空最后一笔 ----
A4 = '''        u.counts.SetValue(q,count);
        pending += count < a.k;
        PipeBarrier<PIPE_ALL>();
    }
    return pending;'''
B4 = '''        u.counts.SetValue(q,count);
        pending += count < a.k;
        PipeBarrier<PIPE_ALL>();
    }
    if (wrote) { WaitFlag<HardEvent::MTE3_V>(0); }
    return pending;'''
assert t.count(A4) == 1, ('A4', t.count(A4))
t = t.replace(A4, B4)

p.write_text(t, encoding='utf-8', newline='\n')
b = p.read_bytes()
ref = len((ROOT / 'ops/radius/v848-clamp-gridpair/op_kernel/radius.cpp').read_bytes())
parent = len((SRC / 'op_kernel/radius.cpp').read_bytes())
print('v848 %d | 父包 %d | 本包 %d | 净 %+d B | 相对父包 %+d B'
      % (ref, parent, len(b), len(b) - ref, len(b) - parent))
print('CRLF', b.count(b'\r\n'), '| md5', hashlib.md5(b).hexdigest().upper())
for probe in (b'int wrote = 0;', b'if (ok && wrote)', b'wrote = 1;', b'if (wrote) { WaitFlag'):
    assert probe in b, probe
print('四处锚点全在；SetFlag/WaitFlag 配对：Set=%d Wait=%d'
      % (b.count(b'SetFlag<HardEvent::MTE3_V>(0);'), b.count(b'WaitFlag<HardEvent::MTE3_V>(0);')))
