# -*- coding: utf-8 -*-
"""把 FPGATE_LAND 的 Cast 补丁块（原在 RadiusTile4Scan 之后）挪到 `using namespace AscendC;` 之后，
   使 RadiusTile4Scan 内的 `Cast(pk64, w0i, …)` 在本地 CPU 门禁里可见（真机不编这段）。"""
import io

p = 'ops/radius/v2031-big-leap/op_kernel/radius.cpp'
t = open(p, encoding='utf-8').read()

BLK = '''// ===== [v809] 本地门禁 shim 补丁（只对本地 shim 生效，真机不编）—— 抄 v580 L1209-1223 =====
#if defined(FPGATE_LAND)
namespace AscendC {
inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }
}
inline void Cast(LocalTensor<int32_t> dst, const LocalTensor<float> &src, RoundMode, int32_t count)
{
    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }
}
}
#endif

'''
assert t.count(BLK) == 1, t.count(BLK)
t = t.replace(BLK, '')                     # 先从原位置摘掉

ANCH = 'using namespace AscendC;\n\n'
assert t.count(ANCH) >= 1
i = t.find(ANCH)
assert i > 0
head = '''using namespace AscendC;

// ===== [v2031 · P2-A] 下面两行起的 `Cast` 补丁**必须**在 `RadiusTile4Scan` 之前声明 =====
//   （v809 的补丁块原本放在 `RadiusCellUB` 之前，位置在 Tile4Scan 之后 ⇒ Tile4Scan 内部的
//    `Cast(pk64, w0i, …)` 在本地 CPU 门禁里看不到它，会退化成 float/half 两个候选而编不过。
//    仅挪位置、逐字不动；仍然是 `FPGATE_LAND` 门内 ⇒ 真机一个字节都不编。）
''' + BLK
t = t[:i] + head + t[i + len(ANCH):]
assert '\r\n' not in t
open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('size', len(t.encode('utf-8')))
