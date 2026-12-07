# -*- coding: utf-8 -*-
# 体积收口：把 v973 的注释压到最小（门禁 A? `op_kernel/radius.cpp <= 134104 B`）
import io, hashlib

P = r'ops\radius\v973-row0v\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

def rep(s, old, new):
    assert s.count(old) == 1, 'anchor %r count=%d' % (old[:40], s.count(old))
    return s.replace(old, new)

s = rep(s,
"""            // ===== [v973 · 本包唯一变量] 行0（= 查询号 qi）从「逐命中 2 次 SetValue 里的那 1 次」
            //   改成「每查询 1 次 Duplicate + 1 次 Cast(int32->int64) 铺满整段 kk 槽」。
            //   依据（v870 自己的 cells 臂 L1565-1571，同文件 8/8 Pass 的真机形态）：
            //     `Duplicate(u.i32, i, kk) -> Cast(u.o0row, u.i32, CAST_NONE, kk)` 已经在跑。
            //   账单（v464 注释里 c3 每核 1920 槽的原始预算）：2 次 UB SetValue/槽 ≈ 20 µs/核，
            //   本次去掉**一半**的逐槽写 => 预期 c3 −8~−15%。c6 不触发（它 `bs=false`，走标量臂）。
            //   安全边界（全部 fail-closed，任一不满足 skipVi 保持 false ⇒ 与父包逐字节相同）：
            //     ① kk % 8 == 0（int32 铺底 32 B 粒度 = 8 lane；int64 Cast 落点 32 B = 4 lane）
            //     ② kk <= NB（临时 int32 缓冲复用死槽 oIX，容量 NB 个 int32）
""",
"""            // [v973 · 唯一变量] 行0 = 查询号：逐命中 SetValue -> 每查询 1 次 Duplicate+Cast
            //   形态抄本文件 cells 臂 L1565-1571（v870 真机 8/8）。见 NOTES.md。
            //   fail-closed：kk%8==0 且 kk<=NB（临时 int32 缓冲复用死槽 oIX），否则 skipVi=false
""")

s = rep(s,
"""        // ---- [v973] 行0 尾段回填：命中数 cnt < kk 的查询，把 [align4(cnt), kk) 的行0 铺回 -1 ----
        //   等价物是原来逐槽 `RadiusPut2(-1,-1)` 的那一半（父包在 bs 臂上靠 chunk 开头的 -1 铺底达成，
        //   本包给行0 铺的是查询号，所以未命中槽必须在这里补回 -1）：
        //     cnt == 0  ⇒ a4 == 0 ⇒ 整段 kk 铺回 -1（该查询全不中，契约要求 (-1,-1)）
        //     cnt == kk ⇒ 跳过（整段都是命中，行0 = qi 正确）
""",
"""        // [v973] 行0 尾段回填 [align4(cnt), kk) = -1（cnt==0 时即整段 kk；cnt==kk 跳过）
""")

data = s.encode('utf-8')
assert b'\r\n' not in data, 'CRLF!'
io.open(P, 'wb').write(data)
print('WROTE', P, 'size', len(data), 'md5', hashlib.md5(data).hexdigest().upper())
