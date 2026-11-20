# -*- coding: utf-8 -*-
import io

# ---------- 1) 骨架里加"门控读取步长"开关（R1：桩与真机的 WholeReduceMax 写入布局不同）----------
p = 'build/research/vecseg/vecseg_core.h'
s = io.open(p, encoding='utf-8', newline='').read()

anchor = "constexpr int64_t SEGVEC_LL = 0x7FFFFFFFFFFFFFFFLL;"
add = anchor + """

// 门控读取步长（元素）。**这一格只能真机定音，模拟器替代不了**：
//   真机口径 = 2：WholeReduceMax 每次 repeat 输出 2 个元素（max 在 gg[2r]、index 在 gg[2r+1]）。
//   桩口径   = 8：build/vec_shim.h 的 WholeReduceMax 每次 repeat 只写 1 个元素，且按
//                 dstRepStride=1（= 32 B 一格）落在 gg[8r]。
// 两种口径各自内部一致，所以**本地全绿/全红都证明不了**哪边对；v133 就是按 8 读，
// 真机读数被判为门控全错（DESIGN §f R1）。CPU 对拍必须用 8 才能跑通语义，
// 所以 xcheck.py 在装配 TU 时会在本头文件**之前**插入 `#define SEGVEC_GATE_STRIDE 8`。
#ifndef SEGVEC_GATE_STRIDE
#define SEGVEC_GATE_STRIDE 2
#endif"""
assert anchor in s
s = s.replace(anchor, add, 1)

old_read = """        if (gg.GetValue((uint32_t)(rb * 2)) <= 0.0f) { continue; }   // 整块无指示 ⇒ 零成本跳过"""
new_read = """        if (gg.GetValue((uint32_t)(rb * SEGVEC_GATE_STRIDE)) <= 0.0f) { continue; }  // 整块无指示 ⇒ 零成本跳过"""
assert old_read in s
s = s.replace(old_read, new_read)

# 主入口里的注释也同步（原文写死了 rb*2）
old_c = """    // [坑] WholeReduceMax 的输出布局：**每次 repeat 写 2 个元素**（max 在 gg[2r]、
    //   index 在 gg[2r+1]）⇒ 读 gate 必须用 gg[rb*2]。"""
new_c = """    // [坑] WholeReduceMax 的输出布局：**每次 repeat 写 2 个元素**（max 在 gg[2r]、
    //   index 在 gg[2r+1]）⇒ 读 gate 用 gg[rb*2]（= rb*SEGVEC_GATE_STRIDE，见上方开关）。"""
assert old_c in s
s = s.replace(old_c, new_c)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)

# ---------- 2) xcheck.py：装配时插桩口径 + 增加 K/R 直连组 ----------
p = 'build/research/vecseg/xcheck.py'
t = io.open(p, encoding='utf-8', newline='').read()

old = """        shim,
        'using namespace AscendC;',"""
new = """        shim,
        'using namespace AscendC;',
        '// 桩口径：桩的 WholeReduceMax 每次 repeat 只写 1 个 float（dstRepStride=1 ⇒ 8 个一格）',
        '#define SEGVEC_GATE_STRIDE 8',"""
assert old in t
t = t.replace(old, new)

old2 = """        if by == bx:   # 无越界查询 ⇒ closed / wrap 格与出厂窗定义逐字对应
            add('G6 R-wrap', to_out(qlists(r_wrap, k, m), k, m), res[4])"""
new2 = """        if by == bx:   # 无越界查询 ⇒ closed / wrap 格与出厂窗定义逐字对应
            # G0：两个 oracle 直连（先证明 K 列 == R 列，V 列的不一致才能归因到 V）
            add('G0 K==R-wrap', to_out(qlists(r_wrap, k, m), k, m), res[0])
            add('G0b K==R-bhead', to_out(splice_bhead(qlists(r_closed, k, m),
                                                      qlists(r_full, k, m), k), k, m), res[1])
            add('G6 R-wrap', to_out(qlists(r_wrap, k, m), k, m), res[4])"""
assert old2 in t
t = t.replace(old2, new2)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched')
