
# -*- coding: utf-8 -*-
import os
ROOT = r'D:\cann_gcc_2026_mfg'
kf = os.path.join(ROOT,'ops','radius','v2114-c6-csr-true','op_kernel','radius.cpp')
src = open(kf,'rb').read().decode('utf-8')
def sub(old, new, n=1):
    global src
    c = src.count(old)
    if c != n:
        raise SystemExit('hit %d != %d :: %r' % (c, n, old[:80]))
    src = src.replace(old, new, n)
# 1) 恢复 kW = (k&7)!=0（父包语义：rst>kk 需要掩码/补位），另立 kAln = (k&3)!=0 只用于行对齐
sub("    // [v2114] kW 的判据从 (k&7)!=0 换成 (k&3)!=0：真正的物理量是输出行跨步 kk*8 是否为 32 B 整数倍。" + chr(10) +
    "    //   k%4==0 => 行首恒对齐 => 可逐行直写；k%4!=0 => 行首落在 8/16/24 B => 补位到 rst=roundup8(k)。" + chr(10) +
    "    //   对 fp16 / D=3 是恒等变换（准入的 k 全是 8 的倍数，也是 4 的倍数）=> 零回归。" + chr(10) +
    "    const bool kW = ((a.k & 3) != 0);",
    "    // [v2114] 两个判据必须分开（P4 验证 22 例 A==B 失败换来的）：" + chr(10) +
    "    //   kW  = (k&7)!=0 —— 父包语义，管的是 rst=roundup8(k) > k 的**补位/掩码**机器；" + chr(10) +
    "    //        k%8!=0 而 k%4==0（k=4/12/20/28...）仍需 kW：行只写 kk*8=32 B 的整数倍，" + chr(10) +
    "    //        但取数是按 8 lane 一组走的，绕开掩码会把 [k,rst) 的非命中槽写脏。" + chr(10) +
    "    //   kAln = (k&3)!=0 —— 真正的**行首对齐**量：行跨步 kk*8 是 32 B 整数倍 <=> k%4==0。" + chr(10) +
    "    //        只有它决定 qa（批量写基址取整）与垫存区预算。对 fp16/D=3 恒等（准入 k 全是 8 的倍数）。" + chr(10) +
    "    const bool kW = ((a.k & 7) != 0);" + chr(10) +
    "    const bool kAln = ((a.k & 3) != 0);")
sub("    const int32_t qa = kW ? (((((int32_t)kk) & 1) == 0) ? 2 : 4) : 1;",
    "    const int32_t qa = kAln ? (((((int32_t)kk) & 1) == 0) ? 2 : 4) : 1;")
sub("    uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;",
    "    uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;")
sub("                        const uint64_t stBc = (kW && stg)", "                        const uint64_t stBc = (kW && stg)")
sub("                            stB = stBc; kScal = (kW && !stg); picked = true;",
    "                            stB = stBc; kScal = (kW && !stg); picked = true;")
sub("const uint64_t stOff = o; if (kW && !kScal) { o += stB; }   // [v2114] kScal 不占垫存区",
    "const uint64_t stOff = o; if (!kScal) { o += stB; }   // [v2114] kScal 不占垫存区（!kW 时 stB=0）")
# 检查：kAln 一旦声明必须被用到
if src.count('kAln') < 3:
    raise SystemExit('kAln 未被使用：%d' % src.count('kAln'))
open(kf,'wb').write(src.encode('utf-8'))
print('P6 ok bytes=%d kAln=%d' % (len(src.encode('utf-8')), src.count('kAln')))
