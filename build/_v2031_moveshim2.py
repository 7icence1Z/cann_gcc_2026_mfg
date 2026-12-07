# -*- coding: utf-8 -*-
"""v2：把 FPGATE_LAND 的 Cast 补丁块挪到 `RadiusTile4Sink` 定义之前（仍在本地门禁抽取区内）。"""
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
i = t.find(BLK)
# 往上摘掉紧邻的 HEAD 注释行（以 '//' 开头）
j = i
while True:
    k = t.rfind('\n', 0, j - 1) + 1
    if t[k:j].lstrip().startswith('//'):
        j = k
    else:
        break
print('removing', len(t[j:i + len(BLK)]), 'B at line', t[:j].count('\n') + 1)
t = t[:j] + t[i + len(BLK):]

HEAD = '''// ===== [v2031 · P2-A] 下面的 `Cast` 补丁**必须**在 `RadiusTile4Scan` 之前声明 =====
//   （v809 的补丁块原本在 `RadiusCellUB` 之前 = Tile4Scan 之后 ⇒ Tile4Scan 内的
//    `Cast(pk64, w0i, …)` 在本地 CPU 门禁里看不到它，退化到 float/half 两个候选而编不过。
//    只挪位置、逐字不动；仍是 `FPGATE_LAND` 门内 ⇒ 真机一个字节都不编。）
'''
ANCH = '// ===== [v2031 · P2-A] `RadiusTile4Scan` 专用 int32 稠密行 sink ====='
assert t.count(ANCH) == 1, t.count(ANCH)
t = t.replace(ANCH, HEAD + BLK + ANCH)
assert '\r\n' not in t
open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('size', len(t.encode('utf-8')), 'line',
      t[:t.find(HEAD)].count('\n') + 1)
