# -*- coding: utf-8 -*-
"""v2157 KEYFIX6: 阶段 6 的 `o0` 逐行落盘改成「与阶段 5 的 tq 环逐字同构」的形态。

去掉 `RadiusRowWriteG0` 辅助函数与 `u.sramp` 中转（以及临时越界护栏），
落点直接读**同一次** `u.qif` 载入的 id —— 阶段 5 的 `tq` 环就是 `Cast` 之后直接读 `u.qif`
且逐字节正确，所以这条形态是仓里已被验证过的唯一一条。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
P = os.path.join(ROOT, 'ops', 'radius', os.environ.get('PKG', 'v2157-c6-csr-optc'),
                 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()

# 1) 删掉辅助函数（连注释）
A1 = '''//   [v2157 \u00b7 KEYFIX3] `o0` \u9010\u884c\u843d\u76d8\uff1a\u7b2c `r2` \u884c\u5185\u5bb9\u5728 `src[r2*kk8 ...]`\uff0c\u843d\u70b9\u662f `o0 + id(r2)*kk`\u3002
//   `o0` \u6052 64 B \u5bf9\u9f50 \u4e14 `kk8 % 8 == 0` \u21d2 \u6bcf\u884c\u5b57\u8282\u504f\u79fb\u90fd\u662f 64 B \u7684\u6574\u500d\u6570 \u21d2 `RadiusRow64Out` \u8d70\u7eaf DMA \u5206\u652f\u3002
__aicore__ inline void RadiusRowWriteG0(const GlobalTensor<int64_t> &gt, __gm__ int64_t *gp,
                                        const LocalTensor<int32_t> &ida, const LocalTensor<int64_t> &src,
                                        int32_t nb, int32_t kk, int32_t kk8) {
    for (int32_t r2 = 0; r2 < nb; ++r2) {
        //   [v2157 \u00b7 KEYFIX4] \u884c\u53f7 id \u5728**\u6807\u91cf\u5efa\u884c\u90a3\u4e00\u8d9f**\uff08`Cast` \u4e4b\u524d\uff09\u5c31\u6293\u8fdb `ida`\uff0c\u8fd9\u91cc\u53ea\u8bfb\u6808\u6570\u7ec4\uff1a
        //   \u2460 \u6279\u5185\u4e0b\u6807\u662f `r2`\uff08`u.qif` \u6bcf\u6279\u5728 `gQJ[q0+tb]` \u91cd\u65b0\u8f7d\u5165\uff09\uff0c`tb + r2` \u5728\u591a\u6279\u65f6\u4f1a\u8bfb\u5230\u6279\u5916\u65e7\u503c\uff1b
        //   \u2461 \u4e0d\u5728 `Cast(u.row64(), ...)` \u4e4b\u540e\u518d\u78b0 `u.qif`\uff08\u771f\u673a/\u4eff\u771f\u4e0b UB \u5728\u5de8\u5927\u51fd\u6570\u91cc\u88ab\u91cd\u6392\u65f6\uff0c
        //      \u90a3\u6b21\u8bfb\u53d6\u66fe\u8bfb\u5230\u810f\u6d6e\u70b9 \u21d2 `(int32_t)` \u7ed9\u51fa `INT32_MIN` \u21d2 `off*8` \u843d\u5728 `o0 + 2^34` \u91ce\u5730\u5740\uff09\u3002
        const int64_t rid = (int64_t)ida.GetValue((uint32_t)r2);
        if (rid < 0 || rid > 1000000) { continue; }   // [DBG-TEMP] \u8d8a\u754c\u62a4\u680f\uff08\u5b9a\u4f4d\u7528\uff0c\u5b9a\u4f4d\u540e\u5fc5\u987b\u53bb\u6389\u6216\u6539\u6210 m \u754c\uff09
        RadiusRow64Out(gt, gp, rid * (int64_t)kk, src[(uint32_t)(r2 * kk8)], kk);
    }
}

'''
assert s.count(A1) == 1, 'helper block count=%d' % s.count(A1)
s = s.replace(A1, '')

# 2) 阶段 6 落盘：辅助函数调用 -> 与阶段 5 同构的逐行环
A2 = '            RadiusRowWriteG0(gO0, a.o0, u.sramp, u.row64(), nb, (int32_t)kk, (int32_t)kk8);'
B2 = ('''            for (int32_t r2 = 0; r2 < nb; ++r2) {
                //   [v2157 \u00b7 KEYFIX6] \u4e0e\u9636\u6bb5 5 \u7684 `tq` \u73af**\u9010\u5b57\u540c\u6784**\uff1a`Cast` \u4e4b\u540e\u76f4\u63a5\u8bfb `u.qif`\uff08\u9636\u6bb5 5 \u5c31\u662f\u8fd9\u4e48\u8bfb\u7684\u4e14\u9010\u5b57\u8282\u6b63\u786e\uff09\uff0c
                //   \u4e0d\u518d\u7ecf `ida`/`u.sramp` \u4e2d\u8f6c\uff1b\u672c\u6279\u7684 id \u521a\u5728 `gQJ[q0+tb]` \u8f7d\u5165 \u21d2 \u6279\u5185\u4e0b\u6807\u5c31\u662f `r2`\u3002
                const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)r2);
                RadiusRow64Out(gO0, a.o0, qi * (int64_t)kk,
                               u.row64()[(uint32_t)(r2 * kk8)], (int32_t)kk);
            }''')
assert s.count(A2) == 1, 'call count=%d' % s.count(A2)
s = s.replace(A2, B2)

# 3) 第一趟：下标 tb+r2 -> r2（每批重新载入 u.qif），并去掉 u.sramp 中转
A3 = '''                const int64_t qi = kW ? (int64_t)(int32_t)u.qif.GetValue((uint32_t)(tb + r2))
                                      : (q0 + tb + r2);'''
B3 = '''                const int64_t qi = kW ? (int64_t)(int32_t)u.qif.GetValue((uint32_t)r2)
                                      : (q0 + tb + r2);'''
assert s.count(A3) == 1, 'pass1 qi count=%d' % s.count(A3)
s = s.replace(A3, B3)

A4 = '                u.sramp.SetValue((uint32_t)r2, (int32_t)qi);          // \u884c\u53f7\u5148\u843d UB\uff08\u4e0d\u7528\u6808\u6570\u7ec4\uff09\uff1a`Cast` \u4e4b\u540e\u518d\u8bfb\n'
assert s.count(A4) == 1, 'sramp write count=%d' % s.count(A4)
s = s.replace(A4, '')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('OK bytes=%d' % len(s))
