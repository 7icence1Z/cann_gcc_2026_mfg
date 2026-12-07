# -*- coding: utf-8 -*-
# shim 的 GlobalTensor 没有 SetValue（真机有）=> 投票走 DataCopy（40*8B，o0 是 64B 对齐）
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
n0 = len(s.encode())


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:80])
    s = s.replace(old, new, cnt)


OLD = """    // ===== [v2277 VOTE] 40 核一致退出 =====
    //   老路注释的判据纪律：回退判据必须与核号无关，否则 40 线程屏障计数不齐 => 死锁。
    //   o0[0..40) 是输出行 0 的头 40 槽，投票暂借；#A..#D 保证「保存->写旗->读旗->复原」
    //   对所有核同序，复原值就是 P5 写的真值（#A 之后才读，非本核写的也不会被抢）。
    LocalTensor<int64_t> sv = u.row32.ReinterpretCast<int64_t>();
    syncAll();                                                            // #A P5 全写完
    for (int32_t t = 0; t < 40; ++t) { sv.SetValue((uint32_t)t, gO0.GetValue((uint32_t)t)); }
    gO0.SetValue((uint32_t)bidI, over ? (int64_t)1 : (int64_t)0);
    PipeBarrier<PIPE_ALL>();
    syncAll();                                                            // #B 旗子可见
    int32_t all = 0;
    for (int32_t t = 0; t < 40; ++t) { if (gO0.GetValue((uint32_t)t) != 0) { all = 1; } }
    syncAll();                                                            // #C 都读完再复原
    for (int32_t t = 0; t < 40; ++t) { gO0.SetValue((uint32_t)t, sv.GetValue((uint32_t)t)); }
    PipeBarrier<PIPE_ALL>();
    syncAll();                                                            // #D 复原完再交棒
    if (all) { return false; }
    return true;
"""
NEW = """    // ===== [v2277 VOTE] 40 核一致退出（回退判据必须与核号无关，否则屏障死锁）=====
    //   o0[0..40) 暂借为旗子；sv[0..40) 存原值、sv[40..80) 是旗子副本。shim 无 GM SetValue。
    LocalTensor<int64_t> sv = u.row32.ReinterpretCast<int64_t>();
    syncAll();
    DataCopy(sv, gO0, 40);
    PipeBarrier<PIPE_ALL>();
    for (int32_t t = 0; t < 40; ++t) { sv.SetValue((uint32_t)(40 + t), sv.GetValue((uint32_t)t)); }
    sv.SetValue((uint32_t)(40 + bidI), over ? (int64_t)1 : (int64_t)0);
    PipeBarrier<PIPE_ALL>();
    DataCopy(gO0, sv[40], 40);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    int32_t all = 0;
    for (int32_t t = 0; t < 40; ++t) { if (gO0.GetValue((uint32_t)t) != 0) { all = 1; } }
    syncAll();
    DataCopy(gO0, sv, 40);
    PipeBarrier<PIPE_ALL>();
    syncAll();
    if (all) { return false; }
    return true;
"""
rep(OLD, NEW)

# 腾字节：收掉顶部 5 行功能说明
rep("""// ===================== [v2277 · FLAT-IDX · 方案 A] =====================
//   DD==2 / fp32 / !seg / !ignSame / bn==40：零 S1-S4、零排序、零 SyncAll、零 GM scratch。
//   P1 bbox：8 段 x 16 点抽样，每核抽全部 8 段 => 40 核逐位一致 => 无跨核归约。
//   P2 8 列 x 5 行矩形（bid=row*8+col）+ r 光晕 => j 升序全扫 + GatherMask 压实常驻池。
//   P3 每核矩形内再切 8x5 子格，子格池 = 其 3x3（R <= 256）=> 摊薄固定价。
//   P4 查询按子格矩形归组（纯 Maxs/Adds 谓词，无 floor / 无位运算 / 无 Select）。
//   P5 i 行整批预填 + j 行逐行 GatherMask，两行 Cast 成 int64 后一次 DataCopyPad。
//   ※ 任一核返回 false 即退回老路；两条路写出的值逐字节相同 => 重叠写良性。
""",
    """// ===================== [v2277 · FLAT-IDX · 方案 A] =====================
//   DD==2/fp32/!seg/!ignSame/bn==40：零 S1-S4、零排序、零 GM scratch。
//   P1 bbox(8 段抽样, 每核全抽=>40 核一致) P2 8x5 矩形+r 光晕常驻池 P3 8x5 子格+3x3 池
//   P4 查询按子格归组(Maxs/Adds 谓词) P5 i 行整批预填 + j 行逐行 GatherMask + 一次 DataCopyPad
//   ※ 回退只在末尾投票发生；两条路写出的值逐字节相同 => 重叠写良性。
""")

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('delta %+d -> %d B (total %d)' % (len(s.encode()) - n0, len(s.encode()),
                                        len(s.encode()) + 22801 + 1562 + 3430))
