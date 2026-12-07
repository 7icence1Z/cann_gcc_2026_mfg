# -*- coding: utf-8 -*-
"""v2289 一次性改写辅助：毒尾 64 槽 + 缓冲扩到 8256，避免哨兵 id = n 落在 UB 外。
（自建脚本，仅改 build/v2289_arm.py 的生成源码，不碰任何冻结文件）"""
import io

P = r'D:\cann_gcc_2026_mfg\build\v2289_arm.py'
s = io.open(P, encoding='utf-8').read()

OLD_MAP = """    LocalTensor<float>   px (TPosition::VECCALC, 0,      8192);   // 32 KB
    LocalTensor<float>   py (TPosition::VECCALC, 32768,  8192);   // 32 KB
    LocalTensor<int32_t> ix4(TPosition::VECCALC, 65536,  2048);   // 8 KB 块内 4*i 字节偏移
    LocalTensor<int32_t> cbf(TPosition::VECCALC, 73728,  8192);   // 32 KB 候选 x 平面 cf[0] / y 平面 cf[2048]
    LocalTensor<int32_t> ix8(TPosition::VECCALC, 106496, 512);    // 2 KB 8*i 解交错索引
    LocalTensor<int32_t> hb (TPosition::VECCALC, 108544, 2048);   // 8 KB 块内偏移 / 逐块命中
    LocalTensor<int32_t> hi2(TPosition::VECCALC, 116736, 2176);   // 8.5 KB 候选偏移（8 对齐追加）
    LocalTensor<float>   sc (TPosition::VECCALC, 125440, 2048);   // 8 KB 窗测试暂存 / dx
    LocalTensor<float>   dy (TPosition::VECCALC, 133632, 2048);   // 8 KB
    LocalTensor<float>   d2 (TPosition::VECCALC, 141824, 2048);   // 8 KB |dx| / d2
    LocalTensor<uint8_t> mk (TPosition::VECCALC, 150016, 1024);   // 1 KB 位掩码
    LocalTensor<int32_t> rj (TPosition::VECCALC, 151040, 256);    // 1 KB
    LocalTensor<int32_t> ri (TPosition::VECCALC, 152064, 256);    // 1 KB
    LocalTensor<int64_t> o64(TPosition::VECCALC, 153088, 256);    // 2 KB
    LocalTensor<float>   qxs(TPosition::VECCALC, 155136, 256);    // 1 KB
    LocalTensor<float>   qys(TPosition::VECCALC, 156160, 256);    // 1 KB
    LocalTensor<int32_t> bkt(TPosition::VECCALC, 157184, 256);    // 1 KB
    LocalTensor<int32_t> qrd(TPosition::VECCALC, 158208, 256);    // 1 KB
    LocalTensor<int32_t> cbt(TPosition::VECCALC, 159232, 64);     // 256 B"""

NEW_MAP = """    LocalTensor<float>   px (TPosition::VECCALC, 0,      8256);   // 33 KB（含 >=64 槽毒尾）
    LocalTensor<float>   py (TPosition::VECCALC, 33024,  8256);   // 33 KB
    LocalTensor<int32_t> ix4(TPosition::VECCALC, 66048,  2048);   // 8 KB 块内 4*i 字节偏移
    LocalTensor<int32_t> cbf(TPosition::VECCALC, 74240,  8192);   // 32 KB 候选 x 平面 cf[0] / y 平面 cf[2048]
    LocalTensor<int32_t> ix8(TPosition::VECCALC, 107008, 512);    // 2 KB 8*i 解交错索引
    LocalTensor<int32_t> hb (TPosition::VECCALC, 109056, 2048);   // 8 KB 块内偏移 / 逐块命中
    LocalTensor<int32_t> hi2(TPosition::VECCALC, 117248, 2176);   // 8.5 KB 候选偏移（8 对齐追加）
    LocalTensor<float>   sc (TPosition::VECCALC, 125952, 2048);   // 8 KB 窗测试暂存 / dx
    LocalTensor<float>   dy (TPosition::VECCALC, 134144, 2048);   // 8 KB
    LocalTensor<float>   d2 (TPosition::VECCALC, 142336, 2048);   // 8 KB |dx| / d2
    LocalTensor<uint8_t> mk (TPosition::VECCALC, 150528, 2048);   // 2 KB 位掩码
    LocalTensor<int32_t> rj (TPosition::VECCALC, 152576, 256);    // 1 KB
    LocalTensor<int32_t> ri (TPosition::VECCALC, 153600, 256);    // 1 KB
    LocalTensor<int64_t> o64(TPosition::VECCALC, 154624, 256);    // 2 KB
    LocalTensor<float>   qxs(TPosition::VECCALC, 156672, 256);    // 1 KB
    LocalTensor<float>   qys(TPosition::VECCALC, 157696, 256);    // 1 KB
    LocalTensor<int32_t> bkt(TPosition::VECCALC, 158720, 256);    // 1 KB
    LocalTensor<int32_t> qrd(TPosition::VECCALC, 159744, 256);    // 1 KB
    LocalTensor<int32_t> cbt(TPosition::VECCALC, 160768, 64);     // 256 B"""

OLD_PAD = "    const int32_t pad64 = (n + 63) & ~63;"
NEW_PAD = ("    const int32_t pad64 = (n + 127) & ~63;                "
           "// 恒留 >=64 槽毒尾：哨兵 id = n 必须落在 UB 内的毒区")

assert s.count(OLD_MAP) == 1, 'UB map 未命中'
s = s.replace(OLD_MAP, NEW_MAP)
assert s.count(OLD_PAD) == 1, 'pad64 未命中'
s = s.replace(OLD_PAD, NEW_PAD)
s = s.replace('//   UB 峰值 183 808 B（全部基址 32 B 对齐）。',
              '//   UB 峰值 161 024 B（全部基址 32 B 对齐）。')
s = s.replace('// ---- UB（绝对偏移，全部 32 B 对齐；峰值 183 808 B）----',
              '// ---- UB（绝对偏移，全部 32 B 对齐；峰值 161 024 B）----')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
chk = io.open(P, encoding='utf-8').read()
print('patched pad64', '(n + 127)' in chk, 'peak', '161 024' in chk, 'crlf', chk.count('\r\n'))
