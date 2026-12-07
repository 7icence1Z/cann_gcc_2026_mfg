# -*- coding: utf-8 -*-
"""v2013 修复：回退分支与"仍在读 out0 碎片区"的慢核撞车（非一致回退 ⇒ 屏障死锁）。

机制（本地 40 线程实证）：
  阶段 3 各核读 40 行直方图算 `mxTot` → 池容量门 → 超限的核 `return false`，
  宿主侧立刻跑基线、**写 out0 的查询行**；而 out0 行区 [0, m*k*8) 与直方图刷写区重叠
  ⇒ 慢核读到的直方图被抹 ⇒ `mxTot` 各家不同 ⇒ 一半核回退一半核继续 ⇒ 屏障死锁
  （真机表现：cpu_timeout）。

修法（两道"封口"屏障，均**无条件**执行）：
  ①#1b 放在网格退化门之前：`bad` 只读 sync#1 之后**无人写过**的 gBB；
  ②#2b 放在池容量门之前：门只读 sync#2 之后**无人写过**的直方图。
  屏障之后才允许任何核 `return false`（此时 40 核判据必然同值 ⇒ 一起退或一起进）。
"""
import io

P = 'ops/radius/v2013-global-csr/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
n0 = len(s)

# ---- 封口 #1b：网格退化门之前 ----
a1 = """    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }   // 只在 D=2 时占位，D=3 保留真网格
    if (bad) { return false; }                    // 退化网格：40 核一致回退（此后再无屏障）
"""
b1 = """    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }   // 只在 D=2 时占位，D=3 保留真网格
    // 封口 #1b（无条件）：`bad` 只读 sync#1 之后**无人写过**的 gBB ⇒ 40 核同值。
    // 但回退分支会立刻去写 out0 的查询行，而 out0 行区与碎片刷写区重叠 ⇒ 与仍在读 gBB 的慢核撞车
    // ⇒ 必须先全员到齐，再允许任何人 `return false`。
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #1b
    if (bad) { return false; }                    // 退化网格：40 核一致回退
"""
assert s.count(a1) == 1
s = s.replace(a1, b1)

# ---- 把点池门从阶段 3 中段移到"查询前缀算完之后"，并加封口 #2b ----
a2 = """    u.cOff.SetValue((uint32_t)C, run);
    // 池容量门（只读全局量 ⇒ 40 核同值 ⇒ 一致回退，此后再无屏障）
    const int32_t neig = (DD == 2) ? 9 : 27;
    if ((int64_t)neig * (int64_t)((mxTot + 7) & ~7) > (int64_t)RadiusCsrUB::pcap) { return false; }
"""
b2 = """    u.cOff.SetValue((uint32_t)C, run);
"""
assert s.count(a2) == 1
s = s.replace(a2, b2)

a3 = """    u.qOff.SetValue((uint32_t)C, run);

    // ================= 阶段 4：点重排 + 查询重排 → sync#3 ================="""
b3 = """    u.qOff.SetValue((uint32_t)C, run);

    // ---- 池容量门（**只读 sync#2 之后无人写过的全局直方图** ⇒ 40 核同值）+ 封口 #2b（无条件）----
    //   本核回退后会立刻写 out0 的查询行 ⇒ 若此时还有慢核在读直方图，它算出的 mxTot 就被抹掉
    //   ⇒ 判据逐核不同 ⇒ 一半回退一半继续 ⇒ 屏障死锁。故先全员读完，再判、再一起退。
    const int32_t neig = (DD == 2) ? 9 : 27;
    const bool poolBad = ((int64_t)neig * (int64_t)((mxTot + 7) & ~7) > (int64_t)RadiusCsrUB::pcap);
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #2b
    if (poolBad) { return false; }

    // ================= 阶段 4：点重排 + 查询重排 → sync#3 ================="""
assert s.count(a3) == 1
s = s.replace(a3, b3)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched, bytes %d -> %d' % (n0, len(s)))
