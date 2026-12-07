# -*- coding: utf-8 -*-
"""v2090 F3 修复：逐平面取整后再乘加（原实现整段只截断一次 ⇒ 格号偏 ±1）。"""
import io, sys

P = 'ops/radius/v2090-f3-s24-scalar/op_kernel/radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
orig_len = len(t)

HELPER = '''// ===== [v2090 \u00b7 F3] \u683c\u53f7\u5408\u6210\uff08\u5411\u91cf\u57df\uff09\uff1acid = ix + iy*gx + iz*gxy =====
//   \u26a0\ufe0f \u4e09\u4e2a\u5e73\u9762 px/py/pz \u662f `(v - mn) * iv` \u518d\u5939\u5230 [0, gn-1] \u7684**\u5e26\u5c0f\u6570**\u6d6e\u70b9\uff08\u683c\u53f7\u7684\u6807\u91cf\u8bed\u4e49\u662f `(int32_t)` \u622a\u65ad\uff09\u3002
//   \u6807\u91cf\u7236\u5305\u5bf9**\u6bcf\u4e2a\u5e73\u9762\u5404\u81ea**\u622a\u65ad\u518d\u4e58\u52a0\uff1b\u82e5\u5148\u628a\u4e09\u4e2a\u5e73\u9762\u6309\u6d6e\u70b9\u4e58\u52a0\u3001\u6700\u540e\u53ea\u622a\u65ad\u4e00\u6b21\uff0c
//   \u5219 `trunc(PY)*gx` \u4f1a\u53d8\u6210 `trunc(PY*gx)`\uff08\u5e26\u4e0a `frac(PY)*gx`\uff0cDD=3 \u65f6\u8fd8\u6709 `frac(PZ)*gxy`\uff09
//   \u21d2 \u683c\u53f7\u6574\u4f53\u504f \u00b11 \u21d2 3x3x3 \u90bb\u57df\u6f0f\u6389\u771f\u90bb\u5c45\uff08\u672c\u5305 2026-11-30 \u7684 A!=B \u5c31\u662f\u8fd9\u4e2a\uff09\u3002
//   \u6545\u5fc5\u987b**\u9010\u5e73\u9762\u53d6\u6574**\uff1a`Cast(int32\u2190float)` \u53d6\u6574\u540e\u7acb\u523b `Cast(float\u2190int32)` \u56de\u5230\u7cbe\u786e\u6574\u6570\uff0c
//   \u4e4b\u540e\u4e58\u52a0\u5728 fp32 \u91cc\u9010\u4f4d\u7cbe\u786e\uff08|cid| <= 4096 << 2^24\uff09\uff0c\u6700\u540e\u4e00\u6b21 Cast \u4e5f\u662f\u6574\u6570\u2192\u6574\u6570\u3002
//   \u53d6\u6574\u6a21\u5f0f\u5bf9\u6b63\u786e\u6027\u65e0\u5f71\u54cd\uff1a\u70b9\u4fa7\u4e0e\u67e5\u8be2\u4fa7\u8d70**\u540c\u4e00\u6761\u94fe**\uff0c\u4efb\u4f55\u5355\u8c03\u30011-Lipschitz \u6620\u5c04\u90fd\u4fdd\u8bc1
//   \u90bb\u57df\u4e0d\u53d8\u5f0f |cidP - cidQ| <= 1\uff1b\u8fd9\u91cc\u7528\u672c\u6587\u4ef6\u5df2\u5224\u9898\u9a8c\u8bc1\u8fc7\u7684 `CAST_ROUND`\uff08\u4efb\u52a1\u7981 `CAST_FLOOR`\uff09\u3002
//   \u4e24\u4e2a\u65b9\u5411\u7684 Cast \u5747\u6709**\u672c\u5305\u8840\u7edf\u5185\u7684\u771f\u673a\u5148\u4f8b**\uff1a`Cast(int32\u2190float)` = `RadiusCsrPrefixVec`\uff1b
//   `Cast(float\u2190int32)` = `RadiusCsrSortPoolG`\u91cc\u7684 `Cast(u.dd, sramp, CAST_NONE, ...)`\u3002
template <int DD>
__aicore__ inline void RadiusCsrCidCombine(LocalTensor<float> px, LocalTensor<float> py, LocalTensor<float> pz,
                                          LocalTensor<float> accF, LocalTensor<int32_t> dstI,
                                          int32_t gx, int32_t gxy, int32_t len) {
    const uint32_t n = (uint32_t)len;
    Cast(dstI, px, RoundMode::CAST_ROUND, len);   PipeBarrier<PIPE_V>();
    Cast(px, dstI, RoundMode::CAST_NONE, len);    PipeBarrier<PIPE_V>();
    Cast(dstI, py, RoundMode::CAST_ROUND, len);   PipeBarrier<PIPE_V>();
    Cast(py, dstI, RoundMode::CAST_NONE, len);    PipeBarrier<PIPE_V>();
    if (DD == 3) {
        Cast(dstI, pz, RoundMode::CAST_ROUND, len);   PipeBarrier<PIPE_V>();
        Cast(pz, dstI, RoundMode::CAST_NONE, len);    PipeBarrier<PIPE_V>();
    }
    Muls(accF, py, (float)(int32_t)gx, n);   PipeBarrier<PIPE_V>();
    Add(accF, accF, px, n);                  PipeBarrier<PIPE_V>();
    if (DD == 3) {
        Muls(pz, pz, (float)(int32_t)gxy, n);   PipeBarrier<PIPE_V>();
        Add(accF, accF, pz, n);                 PipeBarrier<PIPE_V>();
    }
    Cast(dstI, accF, RoundMode::CAST_ROUND, len);   PipeBarrier<PIPE_ALL>();
}

'''

anchor = 'template <int DD, bool FP16, class SyncFn>\n__aicore__ inline bool RadiusGlobalCSR'
assert t.count(anchor) == 1
t = t.replace(anchor, HELPER + anchor)

# ---- 8-space chain (Stage-2 point + Stage-2 query) ----
c8 = '''Muls(cidF, cidPY, (float)(int32_t)gx, (uint32_t)len);
        PipeBarrier<PIPE_V>();
        Add(cidF, cidF, cidPX, (uint32_t)len);
        PipeBarrier<PIPE_V>();
        if (DD == 3) {
            Muls(cidPZ, cidPZ, (float)(int32_t)gxy, (uint32_t)len);
            PipeBarrier<PIPE_V>();
            Add(cidF, cidF, cidPZ, (uint32_t)len);
            PipeBarrier<PIPE_V>();
        }
        Cast(cidI, cidF, RoundMode::CAST_ROUND, (int32_t)len);'''
n8 = 'RadiusCsrCidCombine<DD>(cidPX, cidPY, cidPZ, cidF, cidI, gx, gxy, len);'
assert t.count(c8) == 2, t.count(c8)
t = t.replace(c8, n8)

# ---- 12-space chain (Stage-4 point/query fail-open) ----
c12 = '''Muls(cidF, cidPY, (float)(int32_t)gx, (uint32_t)len);
            PipeBarrier<PIPE_V>();
            Add(cidF, cidF, cidPX, (uint32_t)len);
            PipeBarrier<PIPE_V>();
            if (DD == 3) {
                Muls(cidPZ, cidPZ, (float)(int32_t)gxy, (uint32_t)len);
                PipeBarrier<PIPE_V>();
                Add(cidF, cidF, cidPZ, (uint32_t)len);
                PipeBarrier<PIPE_V>();
            }
            Cast(cidI, cidF, RoundMode::CAST_ROUND, (int32_t)len);'''
n12 = 'RadiusCsrCidCombine<DD>(cidPX, cidPY, cidPZ, cidF, cidI, gx, gxy, len);'
assert t.count(c12) == 2, t.count(c12)
t = t.replace(c12, n12)

# ---- 注释块：Stage-2 点 ----
old_c1 = '''        // ===== [v2090 \u00b7 F3] \u683c\u53f7\u5408\u6210\u642c\u8fdb\u5411\u91cf\u57df\uff1acid = ix + iy*gx + iz*gxy =====
        //   \u5e73\u9762 px/py/pz \u5df2\u662f [0, gn-1] \u7684**\u7cbe\u786e\u6574\u6570\u6d6e\u70b9**\uff1bgx*gy*gz <= 4096 << 2^24 \u21d2 \u4e58\u52a0\u5728 fp32 \u91cc\u9010\u4f4d\u7cbe\u786e\uff0c
        //   \u6700\u540e\u4e00\u6b21 Cast(float\u2192int32) \u53d6 `CAST_ROUND`\uff08\u672c\u6587\u4ef6 `RadiusCsrPrefixVec` \u5df2\u5224\u9898\u9a8c\u8bc1\u8fc7\u7684\u6a21\u5f0f\uff09\uff1b
        //   \u56e0\u4e3a\u5408\u6210\u7ed3\u679c**\u672c\u8eab\u5c31\u662f\u7cbe\u786e\u6574\u6570**\uff0c`CAST_ROUND` \u4e0e `CAST_TRUNC` \u5bf9\u6574\u6570\u503c\u9010\u4f4d\u540c\u503c\uff0c\u4e0e\u6807\u91cf
        //   `(int32_t)((x-mn)*iv)` \u4e5f\u540c\u503c\uff08\u503c\u57df\u5df2\u5728 [0,gn-1] \u5185\uff09\u21d2 \u6807\u91cf\u5faa\u73af\u6bcf\u70b9\u53ea\u8bfb 1 \u4e2a int32\u3002
'''
new_c1 = '''        // ===== [v2090 \u00b7 F3] \u683c\u53f7\u5408\u6210\u642c\u8fdb\u5411\u91cf\u57df\uff1a\u9010\u5e73\u9762\u53d6\u6574\u540e\u4e58\u52a0\uff0c\u6807\u91cf\u5faa\u73af\u6bcf\u70b9\u53ea\u8bfb 1 \u4e2a int32 =====
        //   \u4e3a\u4ec0\u4e48\u5fc5\u987b\u9010\u5e73\u9762\u53d6\u6574\uff08\u800c\u4e0d\u80fd\u6574\u6bb5\u53ea\u622a\u65ad\u4e00\u6b21\uff09\u89c1 `RadiusCsrCidCombine` \u5934\u6ce8\u91ca\u3002
'''
assert t.count(old_c1) == 1
t = t.replace(old_c1, new_c1)

# ---- 注释块：Stage-2 查询 ----
old_c2 = '''        //   \u67e5\u8be2\u70b9\u4e0e\u70b9\u96c6\u5171\u7528 `cidTab`/\u4e09\u5e73\u9762\uff1b`RadiusCsrCid` \u7684"\u5148\u622a\u65ad\u540e clamp"\u4e0e\u5411\u91cf\u7684
        //   "\u5148 clamp \u540e\u622a\u65ad"\u5728 [0,gn-1] \u4e0a\u7b49\u4ef7\uff08\u8d1f\u6570\u4e24\u4fa7\u90fd\u5f52 0\uff0c\u8d85\u4e0a\u754c\u4e24\u4fa7\u90fd\u5f52 gn-1\uff09\u3002
'''
new_c2 = '''        //   \u67e5\u8be2\u4fa7\u4e0e\u70b9\u4fa7\u5171\u7528 `cidTab`/\u4e09\u5e73\u9762\u4e0e\u540c\u4e00\u6761\u53d6\u6574\u94fe \u21d2 \u4e24\u4fa7\u683c\u53f7\u6620\u5c04\u9010\u4f4d\u4e00\u81f4\uff08\u90bb\u57df\u4e0d\u53d8\u5f0f\u7684\u524d\u63d0\uff09\u3002
'''
assert t.count(old_c2) == 1
t = t.replace(old_c2, new_c2)

assert '\r\n' not in t
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('bytes %d -> %d  lines %d' % (orig_len, len(t), t.count('\n') + 1))
