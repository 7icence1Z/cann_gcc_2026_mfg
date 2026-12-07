# -*- coding: utf-8 -*-
# [v2533-maskreuse] 生成器：从 v2523-c4dbl 的 op_kernel/radius.cpp 派生。
# 唯一变量：RadiusCellExactFast 查询批内距离算术改用「高维切分 + isSetMask=false 复用」。
# 硬约束：断言基线 md5 / 字节数，断言每个锚点命中 1 次，输出无 CR、无控制字符、无 U+FFFD。
import hashlib
import io
import os

BASE = r'ops/radius/v2523-c4dbl/op_kernel/radius.cpp'
DST = r'ops/radius/v2533-maskreuse/op_kernel/radius.cpp'
BASE_MD5 = '4fa010aeff5dc90dec3d899bebf56e37'
BASE_BYTES = 349317

b = open(BASE, 'rb').read()
assert len(b) == BASE_BYTES, ('baseline bytes', len(b))
assert hashlib.md5(b).hexdigest() == BASE_MD5, 'baseline md5 mismatch'
t = b.decode('utf-8')
assert '\r' not in t

# ---------------------------------------------------------------- 1) 本地门禁 shim
anchor_shim = """    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}
}
#endif"""
assert t.count(anchor_shim) == 1, ('shim anchor', t.count(anchor_shim))
shim_new = """    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);
    }
}
// ===== [v2533-maskreuse] 本地门禁 shim：高维切分 + `isSetMask=false` 复用形态 =====
//   只对本地 g++ 门禁生效（`FPGATE_LAND`）；真机头文件自带这些声明，本块不进提交语义。
#ifndef MASK_PLACEHOLDER
#define MASK_PLACEHOLDER 0
#endif
struct UnaryRepeatParams  { uint8_t dstBlkStride, srcBlkStride, dstRepStride, srcRepStride; };
struct BinaryRepeatParams { uint8_t dstBlkStride, src0BlkStride, src1BlkStride,
                            dstRepStride, src0RepStride, src1RepStride; };
template <typename T> inline void SetVectorMask(uint64_t) {}
inline void ResetMask() {}
template <typename T, bool isSetMask>
inline void Adds(const LocalTensor<T> &dst, const LocalTensor<T> &src, const T &s,
                 uint64_t, uint8_t rep, const UnaryRepeatParams &)
{ Adds(dst, src, s, (uint32_t)rep * 64u); }
template <typename T, bool isSetMask>
inline void Mul(const LocalTensor<T> &dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                uint64_t, uint8_t rep, const BinaryRepeatParams &)
{ Mul(dst, a, b, (uint32_t)rep * 64u); }
template <typename T, bool isSetMask>
inline void Add(const LocalTensor<T> &dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                uint64_t, uint8_t rep, const BinaryRepeatParams &)
{ Add(dst, a, b, (uint32_t)rep * 64u); }
}
#endif"""
t = t.replace(anchor_shim, shim_new, 1)

# ---------------------------------------------------------------- 2) 热循环
anchor_loop = """                for (int d = 0; d < DD; ++d) {
                    auto tgt = d ? tB : dB;
                    for (int t = 0; t < Tb; ++t) {
                        Adds(tgt[t * stride], u.packed(d), -u.ys.GetValue(d * 512 + qa + t), (uint32_t)al);
                    }
                    PipeBarrier<PIPE_V>();
                    Mul(tgt, tgt, tgt, (uint32_t)tt);
                    PipeBarrier<PIPE_V>();
                    if (d) { Add(dB, dB, tgt, (uint32_t)tt); PipeBarrier<PIPE_V>(); }
                }"""
assert t.count(anchor_loop) == 1, ('loop anchor', t.count(anchor_loop))
loop_new = """                // [v2533-maskreuse] 掩码循环外配一次：本批 `2*Tb+3` 条距离算术共用 64-lane 掩码
                SetVectorMask<float>((uint64_t)64);
                const uint8_t repA = (uint8_t)(al >> 6);
                const uint8_t repT = (uint8_t)(tt >> 6);
                for (int d = 0; d < DD; ++d) {
                    auto tgt = d ? tB : dB;
                    for (int t = 0; t < Tb; ++t) {
                        Adds<float,false>(tgt[t * stride], u.packed(d), -u.ys.GetValue(d * 512 + qa + t),
                                          MASK_PLACEHOLDER, repA, UnaryRepeatParams{1,1,8,8});
                    }
                    PipeBarrier<PIPE_V>();
                    Mul<float,false>(tgt, tgt, tgt, MASK_PLACEHOLDER, repT,
                                     BinaryRepeatParams{1,1,1,8,8,8});
                    PipeBarrier<PIPE_V>();
                    if (d) {
                        Add<float,false>(dB, dB, tgt, MASK_PLACEHOLDER, repT,
                                         BinaryRepeatParams{1,1,1,8,8,8});
                        PipeBarrier<PIPE_V>();
                    }
                }"""
t = t.replace(anchor_loop, loop_new, 1)

# ---------------------------------------------------------------- 3) 体检
out = t.encode('utf-8')
assert b'\r' not in out
assert '\ufffd' not in t
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, ctrl[:8]
assert len(out) < 390000, len(out)
open(DST, 'wb').write(out)

print('DST bytes=%d lines=%d md5=%s' % (len(out), t.count('\n'), hashlib.md5(out).hexdigest()))
