# -*- coding: utf-8 -*-
"""v2047 修两个真 bug：

  BUG-1（致命，A≠B 的全部来源）：`c0h/c1h` 与 `c0/c1` **同址** ⇒ `Cast(c0h, c0, al)` 把 fp32
        平面（前 al/2 个 float）覆盖成 half 位型 ⇒ 之后 `RadiusBandHit` 里 `c0.GetValue(li)` 读到的是
        "两个 half 拼成的 float"（实测 li=0：c0 读到 -1.005859 = (-1.875,-2.0) 两个 half 的 32 位
        拼接），精确复核必然算错 ⇒ 真命中被判否 ⇒ 整行少命中。
        修法：给 c0h/c1h 单独开 UB 槽（各 NBu 个 half = 4096 B，FP16 实例才占），不再同址。

  BUG-2（判题才可能咬）：half 链把第 t 批的 d2 写在 `[t*al, (t+1)*al)`，而 `RadiusBandHit` 只按
        `li` 读 d2 ⇒ t>0 时读的是**第 0 批**的同号 lane。`db <= loBits` 只是一条"直接放行"的快路
        ⇒ 读错 lane 只会**多放**（2 % 带内的假阳性会被当真命中写出去），不会少放，所以 A≠B 主要
        由 BUG-1 造成；但这一条必须一起修，否则判题数据上会出现"多几个命中"。
        修法：新增 `liD2` 参数，簿记时传 `t*al + li`。
"""
import io

P = 'ops/radius/v2047-c3-fp16/op_kernel/radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()

# ---------- 1) 布局：为 c0h/c1h 单开槽 ----------
A = '''        const uint32_t oC1   = cur; cur = ((cur + NBu * 4u + 63u) & ~63u);'''
B = '''        const uint32_t oC1   = cur; cur = ((cur + NBu * 4u + 63u) & ~63u);
        // [v2047] half 粗筛用的 fp16 视图**必须独占**，不许与 c0/c1 同址：
        //   `Cast(c0h, c0, al)` 写在 c0 的槽里会把 fp32 平面自己盖掉（half 只占一半字节），
        //   而落在带内的候选还要用 fp32 平面做精确复核 ⇒ 同址就等于把复核输入毁了。
        const uint32_t oC0H  = cur; cur = ((cur + (FP16 ? NBu * 2u : 0u) + 63u) & ~63u);
        const uint32_t oC1H  = cur; cur = ((cur + (FP16 ? NBu * 2u : 0u) + 63u) & ~63u);'''
assert t.count(A) == 1
t = t.replace(A, B)

# ---------- 2) 句柄指向新槽 ----------
A = '''        LocalTensor<HT>      c0h  (TPosition::VECCALC, oC0,  NBu);
        LocalTensor<HT>      c1h  (TPosition::VECCALC, oC1,  NBu);'''
B = '''        LocalTensor<HT>      c0h  (TPosition::VECCALC, oC0H, FP16 ? NBu : 1u);
        LocalTensor<HT>      c1h  (TPosition::VECCALC, oC1H, FP16 ? NBu : 1u);'''
assert t.count(A) == 1
t = t.replace(A, B)

# ---------- 3) 注释里的"零增长"改成实际值 ----------
A = '''        // [v2047] FP16 原生粗筛的**同址复用**视图（零 UB 增长：half 元素宽度是 fp32 的一半）：
        //   c0h/c1h 各 NBu 个 half = 4096 B，落在 c0/c1 的 8192 B 槽内（只写前 4096 B）；
        //   d2h/tth 各 4*NBu 个 half = 16384 B，落在 d2b/ttb 的 32768 B 槽内；
        //   d2i 是 d2h 的 int32 视图（读 half 位型用真机已验证的 int32 GetValue）。'''
B = '''        // [v2047] FP16 原生粗筛视图：
        //   c0h/c1h 各 NBu 个 half = 4096 B，**独占槽**（见上：同址会把 fp32 复核平面盖掉）；
        //   d2h/tth 各 4*NBu 个 half = 16384 B，落在 d2b/ttb 的 32768 B 槽内（half 臂下 d2b/ttb
        //     一次都不写，所以这一处同址是安全的）；
        //   d2i 是 d2h 的 int32 视图（读 half 位型用真机已验证的 int32 GetValue）。'''
assert t.count(A) == 1
t = t.replace(A, B)

# ---------- 4) RadiusBandHit 增加 liD2 ----------
A = '''template <int DD>
__aicore__ inline bool RadiusBandHit(LocalTensor<int32_t> d2i, LocalTensor<float> c0,
                                     LocalTensor<float> c1, uint32_t loBits, uint32_t li,
                                     float r2, float y0, float y1) {
    const uint32_t w = (uint32_t)d2i.GetValue(li >> 1u);
    const uint32_t db = (((li & 1u) == 0u) ? (w & 0xFFFFu) : (w >> 16));'''
B = '''template <int DD>
__aicore__ inline bool RadiusBandHit(LocalTensor<int32_t> d2i, LocalTensor<float> c0,
                                     LocalTensor<float> c1, uint32_t loBits, uint32_t li,
                                     uint32_t liD2, float r2, float y0, float y1) {
    // `liD2` = `t*al + li`：half 链把第 t 批的 d2 写在自己的窗口里，读错窗口会把
    // "2 % 带内的假阳性"直接当真命中放出去（只多不少），所以两个下标必须分开。
    const uint32_t w = (uint32_t)d2i.GetValue(liD2 >> 1u);
    const uint32_t db = (((liD2 & 1u) == 0u) ? (w & 0xFFFFu) : (w >> 16));'''
assert t.count(A) == 1
t = t.replace(A, B)

# ---------- 5) 调用点 ----------
A = '''                                okc = RadiusBandHit<DD>(d2i, c0, c1, (uint32_t)r2LoBits, li,
                                                        a.r2, y0v[t], y1v[t]);'''
B = '''                                okc = RadiusBandHit<DD>(d2i, c0, c1, (uint32_t)r2LoBits, li,
                                                        (uint32_t)(t * al + li),
                                                        a.r2, y0v[t], y1v[t]);'''
assert t.count(A) == 1
t = t.replace(A, B)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched; CRLF =', io.open(P, 'rb').read().count(b'\r\n'))
