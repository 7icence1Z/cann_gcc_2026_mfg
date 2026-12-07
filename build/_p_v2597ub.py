# -*- coding: utf-8 -*-
# [v2597-c3vec] 一次性补丁：把向量写回的第二落点接上（burst UB 缓冲）
import io

p = r'ops/radius/v2597-c3vec/op_kernel/radius.cpp'
t = io.open(p, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0
orig = t

# ---- 1) `vecUBw` 标志（chunk 作用域，供 burst 收尾插 V_MTE3）
a1 = ('            WaitFlag<HardEvent::V_S>(0);\n'
      '        }\n'
      '        int64_t remain = 0;\n')
assert t.count(a1) == 1
t = t.replace(a1, a1 + '        bool vecUBw = false;   // [v2597] 本 chunk 是否用向量往 burst UB 缓冲写过'
                        '（决定收尾要不要 V→MTE3）\n')

# ---- 2) 进入门：允许 `bs`（落点变成已有 burst UB 缓冲）
old_gate = '''        // ===== [v2597] 命中行向量写回的进入门（每 chunk 算一次）=====
        //   `bs` 必须关：burst 收尾会用 -1 铺底再整段落盘，会盖掉本路已经写进 GM 的行。
        const bool vecOK = vOK && (!bs) && (DD == 2) && (!a.ignSame) && (kk >= 64) &&
                           (kk <= (int64_t)vcap) && ((kk & 7) == 0) &&
                           ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0u) &&
                           ((reinterpret_cast<uint64_t>(a.o1) & 31u) == 0u);
'''
new_gate = '''        // ===== [v2597] 命中行向量写回的进入门（每 chunk 算一次）=====
        //   两个落点，同一套向量装配（`Duplicate`/`Adds`/`Cast(int64<-int32)`）：
        //     ① `bs`（burst 收尾本来就会整段落盘）⇒ 直接写进**已有的** burst UB 缓冲
        //        `sk.u0/sk.u1`：把「逐命中 2 次标量 `SetValue`」换成 4 条向量指令；
        //     ② `!bs`（逐命中各自标量写 GM）⇒ 写进本包新增的 `RadiusRowSink` 批缓冲，
        //        攒满后一次 `DataCopyPad` 落盘。
        //   `a.ignSame` 必须关（向量路不剔除 `j==i`）；`!bs` 分支还要 32 B 对齐
        //   —— burst 分支的对齐由 `bs` 自己那串条件保证（`sbase*8`、`nslot*8`）。
        const bool vecOK = vOK && (DD == 2) && (!a.ignSame) && (kk >= 64) &&
                           (kk <= (int64_t)vcap) && ((kk & 7) == 0) &&
                           (bs || (((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0u) &&
                                   ((reinterpret_cast<uint64_t>(a.o1) & 31u) == 0u)));
'''
assert t.count(old_gate) == 1
t = t.replace(old_gate, new_gate)

# ---- 3) 命中行整行装配：两个落点
old_push = '''                        if (nh >= kk) {
                            sink.Push(qi, sel, a.o0, a.o1);
                            cntq = kk;
                        } else {'''
new_push = '''                        if (nh >= kk) {
                            if (bs) {
                                // 落点①：写进 burst UB 缓冲的第 `qrow - sbase` 行（`kk` 个 int64 槽）
                                const uint32_t sl = (uint32_t)(qrow - sbase);
                                Duplicate(sink.w0, (int32_t)qi, (int32_t)kk);
                                Adds(sink.w1, sel, 0, (int32_t)kk);
                                PipeBarrier<PIPE_V>();                 // V(写批缓冲) -> V(下面 Cast 读)
                                Cast(sk.u0[sl], sink.w0, RoundMode::CAST_NONE, (int32_t)kk);
                                Cast(sk.u1[sl], sink.w1, RoundMode::CAST_NONE, (int32_t)kk);
                                vecUBw = true;
                            } else {
                                sink.Push(qi, sel, a.o0, a.o1);
                            }
                            cntq = kk;
                        } else {'''
assert t.count(old_push) == 1
t = t.replace(old_push, new_push)

# ---- 4) burst 收尾：向量写过就先 V_MTE3 再 DMA
old_fl = '''        if (sk.burst) {
            SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）
            WaitFlag<HardEvent::S_MTE3>(0);'''
new_fl = '''        if (sk.burst) {
            if (vecUBw) {                       // [v2597] 向量写过批缓冲 -> 先等 V 队列，再放 MTE3
                SetFlag<HardEvent::V_MTE3>(0);
                WaitFlag<HardEvent::V_MTE3>(0);
            }
            SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）
            WaitFlag<HardEvent::S_MTE3>(0);'''
assert t.count(old_fl) == 1
t = t.replace(old_fl, new_fl)

io.open(p, 'w', encoding='utf-8', newline='').write(t)
print('patched; bytes %d -> %d (delta %+d)' % (len(orig.encode()), len(t.encode()),
                                               len(t.encode()) - len(orig.encode())))
