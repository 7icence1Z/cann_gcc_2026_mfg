# -*- coding: utf-8 -*-
"""生成 v379-slim：从 v373-ntab **纯删减**（唯一变量 = 删掉判题里走不到的代码）。

用法： python -B build/devlab/slim/mk379.py
幂等：每次都从 v373 重新生成（目标目录会被整体覆盖）。
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
SRC_PKG = 'v373-ntab'
DST_PKG = 'v379-slim'
SRC = os.path.join(ROOT, 'ops', 'radius', SRC_PKG)
DST = os.path.join(ROOT, 'ops', 'radius', DST_PKG)

CUT_NOTE = """// ============ [v379-slim] 已删除：v325 查询分块扫描臂 ============
// 删掉的三件：`RadiusLoadPoint` / `RadiusScanBlock` / `RadiusRunRangeBlocked`（只被彼此调用）。
// 依据（纯减体积，语义逐字节不变）：该臂的唯一调用点门控是 `!a.seg && a.qblk > 0`，
//   而 host 只在 `bx<=1 && by<=1` 时下发 qblk>0（op_host/radius.cpp L96-104）⇒ 恒有 `!a.seg`；
//   RADIUS_HAVE_VEC 已定义时两条向量臂在 `!a.seg && n >= 256` 处先 return
//   ⇒ 只有 `qblk > 0 && n < 256` 能进到它。删掉后该格回落到 `RadiusScanQuery` 逐查询标量链，
//   而 Blocked 原本就自称"输出与逐查询扫描逐字节相同"（v373 L353-354）⇒ 逐字节等价。
// 收益：4 个 (DD,FP16) 实例 × 4 个 QB 档 = **16 份 RadiusScanBlock 展开**全部消失。
"""


CUT_VEC_NOTE = """// ============ [v379-slim] 已删除：两条向量门控臂 ============
// RadiusVecGateScan<DD>（fp32）/ RadiusVecGateScanHalf<DD>（fp16）+ 五个 VEC_* 常量。
// 为什么可删（不是「估计走不到」，是**静态证明不可达**）：
//   两函数的**唯一**调用点原来长这样 ——
//       if (RadiusGridScan<DD,false/true>(...)) { return; }  RadiusVecGateScan*(...); return;
//   即只有 GridScan 返回 false 才会落到它们。而删掉 NRC_GM_PLANE 探针之后，GridScan 里
//   只剩一处 `return false`：`if (ubEnd > 188u * 1024u) { return false; }`。
//   ubEnd 的 15 项全部由编译期常量决定（GrdChunk::NB=2048、QM=512、DD∈{2,3}、FP16∈{0,1}），
//   与 n / k / 数据**无关**。逐字复刻那 15 行算式实算（build/devlab/slim/ubgate.cpp，四个 static_assert）：
//       DD=2 fp32 74176 B (38.5%) / DD=3 fp32 92480 B (48.0%)
//       DD=2 fp16 82368 B (42.8%) / DD=3 fp16 104768 B (54.4%)
//   余量最小的一格也有 87744 B ⇒ **该闸对四个实例恒不成立** ⇒ 两条门控臂不可达。
// 删掉后的兜底：GridScan 万一返回 false，调用点不再有专门臂，直接落到文件末尾那段
//   `RadiusScanQuery` 逐查询标量链 —— 那正是语义 oracle，所以**最坏也只是变慢，不会算错**。
// 代价：NRC_GM_PLANE=1 那条实验路从此编不过（该路本就未被任何真机读数验证过，接受）。
"""

CALLSITE_NOTE = """    // [v379-slim] 唯一变量：两条向量臂合成一条。
    //   原来的 fp32 臂调 RadiusGridScan<DD,false>、fp16 臂调 <DD,true>，两个 flag 恰好就是
    //   本函数的模板参数 FP16 ⇒ 直接写 <DD, FP16> 与原两臂**逐字节等价**，臂门一字不动。
    //   进臂条件仍是 `(!a.seg || a.bx == 1) && a.n >= 256`；不满足就落到下面的标量链。
#ifdef RADIUS_HAVE_VEC
    if ((!a.seg || a.bx == 1) && a.n >= 256) {
        if (RadiusGridScan<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
"""

SPIN_NOTE = """    // [v379-slim] 已删除：v319 计时尺（`td_.spin` 分支）。
    //   `op_host` 从 v324 起就硬写 `spin = 0`（原 L83-84）⇒ `if (td_.spin != 0u)` 恒假、
    //   里面那条 `iters = spin * 30000` 的 64 位串行乘加链**一个字节都不产出**。
    //   第 131 炮的形状普查（s = [73,1,23,19,31,17,77,5]）早已完成，尺子不再需要。
    //   连 host 侧的两行 + `RadiusTiling::spin` 字段一起删（两侧同源同一份头文件，布局自洽）。
    //   ⇒ 对外输出逐字节不变。
"""


STAGES = []


def snap(src, label):
    """记录累计快照（用于逐项 .text 归属；只在 --stages 下写盘）。"""
    STAGES.append((label, src))


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    assert b'\r\n' not in open(p, 'rb').read(), 'CRLF leaked into ' + p


def cut_between(src, start_anchor, end_anchor, replacement, label):
    """删 [start_anchor, end_anchor) —— end_anchor 本身保留。"""
    i = src.find(start_anchor)
    assert i >= 0, 'start anchor missing: ' + label
    j = src.find(end_anchor, i + 1)
    assert j > i, 'end anchor missing: ' + label
    print('  cut  %-46s %6d B -> %d B' % (label, j - i, len(replacement)))
    return src[:i] + replacement + src[j:]


def drop_line(src, text, label):
    assert src.count(text) == 1, 'line not found exactly once: ' + label
    print('  drop %-46s %6d B' % (label, len(text.encode('utf-8'))))
    return src.replace(text, '')


def cut_span(src, start_anchor, end_anchor, replacement, label):
    i = src.find(start_anchor)
    assert i >= 0, 'start anchor missing: ' + label
    j = src.find(end_anchor, i)
    assert j > i, 'end anchor missing: ' + label
    j += len(end_anchor)
    print('  cut  %-46s %6d B -> %d B' % (label, j - i, len(replacement)))
    return src[:i] + replacement + src[j:]


def drop_dead_if(src, cond, label):
    """删掉 `#if <cond>` 块：有 #else 就保留 #else 体，没有就整块丢。"""
    lines = src.split('\n')
    out, i, done = [], 0, 0
    while i < len(lines):
        if lines[i].strip() == '#if ' + cond:
            depth, else_at, end_at = 0, -1, -1
            j = i
            while j < len(lines):
                t = lines[j].strip()
                if t.startswith('#if'):
                    depth += 1
                elif t.startswith('#endif'):
                    depth -= 1
                    if depth == 0:
                        end_at = j
                        break
                elif t.startswith('#else') and depth == 1:
                    else_at = j
                j += 1
            assert end_at > i, 'unbalanced #if ' + cond
            if else_at > 0:
                keep = lines[else_at + 1:end_at]
            else:
                keep = []
            nbytes = len('\n'.join(lines[i:end_at + 1]))
            print('  drop  %-46s %6d B  (else=%s, keep %d lines)' % (
                label, nbytes, else_at > 0, len(keep)))
            out.extend(keep)
            i = end_at + 1
            done += 1
            continue
        out.append(lines[i])
        i += 1
    assert done >= 1, 'no `#if ' + cond + '` found: ' + label
    return '\n'.join(out)


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    for rel in ('CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt',
                'op_host/radius.cpp', 'op_kernel/CMakeLists.txt',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_kernel/radius.cpp'):
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    src = rd(kp)
    n0 = len(src.encode('utf-8'))
    print('v373 kernel %d B  md5 %s' % (n0, hashlib.md5(
        open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), 'rb').read()).hexdigest().upper()))

    # ---- 1. v325 分块扫描臂（三函数 + 说明块）----
    src = cut_span(
        src,
        '// ================= [v325] 查询分块扫描',
        '            RadiusScanBlock<DD, FP16, 1>(a, i0, nq, a0, b0, a1, b1);\n        }\n    }\n}\n',
        CUT_NOTE, 'v325 arm (LoadPoint+ScanBlock+Blocked)')

    snap(src, '00_base_v373')

    # ---- 2. 该臂的调用点 ----
    call = ("    // [v325] 单批（!seg）且 host 下发了分块宽度 ⇒ 走倒置扫描（输出与逐查询扫描逐字节相同）\n"
            "    if (!a.seg && a.qblk > 0) {\n"
            "        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n"
            "        return;\n"
            "    }\n")
    assert src.count(call) == 1, 'call site not found exactly once'
    src = src.replace(call, '')
    print('  cut   %-46s %6d B' % ('RadiusRunRangeBlocked call site', len(call)))

    snap(src, '01_cut_v325_arm')

    # ---- 3. 死分支：NRC_GM_PLANE 恒 0 ⇒ 两个 `#if NRC_GM_PLANE` 块从不参与编译 ----
    src = drop_dead_if(src, 'NRC_GM_PLANE', '#if NRC_GM_PLANE blocks (all occurrences)')

    snap(src, '02_drop_NRC_GM_PLANE')

    # ---- 4. 两条门控臂（不可达）----
    #   唯一入口 = RadiusGridScan 返回 false；而 GridScan 里只剩一处 `return false`（UB 静态闸），
    #   该闸的 ubEnd 是编译期常量，四实例实算 74176 / 92480 / 82368 / 104768 B ≪ 192512 B
    #   ⇒ 恒不成立 ⇒ 两函数不可达。验证程序 build/devlab/slim/ubgate.cpp（四个 static_assert）。
    src = cut_between(
        src,
        'constexpr int64_t VEC_CH  = 1024;',
        '// ============ [v332] 网格桶分块扫描',
        CUT_VEC_NOTE, 'RadiusVecGateScan + VecGateScanHalf + VEC_* consts')

    snap(src, '03_cut_vecgate_arms')

    # ---- 5. 只被上一条删掉的东西引用的常量 ----（编译期本就不产出，省 0 二进制字节）
    for txt, lab in (
        ('constexpr int64_t GRID_NB     = 2048;   // 每块点数（64 的整数倍）\n', 'GRID_NB'),
        ('constexpr int64_t GRID_NS2    = 45;     // d=2 每轴格数 ⇒ 2025 格\n', 'GRID_NS2'),
        ('constexpr int64_t GRID_NS3    = 12;     // d=3 每轴格数 ⇒ 1728 格\n', 'GRID_NS3'),
        ('constexpr int64_t GRID_NC2    = GRID_NS2 * GRID_NS2;\n', 'GRID_NC2'),
        ('constexpr int64_t GRID_NC3    = GRID_NS3 * GRID_NS3 * GRID_NS3;\n', 'GRID_NC3'),
        ('constexpr int64_t GRID_CELMAX = 27;     // 邻域格上限（3×3×3）\n', 'GRID_CELMAX'),
        ('constexpr int64_t GRID_DEG_DIV = 4;     // 退化门限 = 块宽 / 4\n', 'GRID_DEG_DIV'),
        ('constexpr float   GRID_MAGIC  = 8388608.0f;   // 2^23：float32「加它再减它」= 取整（IEEE 精确）\n',
         'GRID_MAGIC'),
        ('template <int DD> struct GridDims {};\n'
         'template <> struct GridDims<2> { enum { NS = (int)GRID_NS2, NC = (int)GRID_NC2 }; };\n'
         'template <> struct GridDims<3> { enum { NS = (int)GRID_NS3, NC = (int)GRID_NC3 }; };\n',
         'GridDims<DD>'),
    ):
        src = drop_line(src, txt, lab)

    snap(src, '04_drop_dead_grid_consts')

    # ---- 6. 两条门控臂的调用点 ⇒ 只留稠密臂 ----
    src = cut_between(
        src,
        '    // [v326] fp32 且单批（!seg）⇒ 走向量门控扫描',
        '#endif  // RADIUS_HAVE_VEC',
        CALLSITE_NOTE, 'call sites -> RadiusGridScan<DD,FP16> 单臂')

    snap(src, '05_merge_call_sites')

    # ---- 7. spin 计时尺（host 硬写 0 ⇒ 循环永不执行）----
    src = cut_between(
        src,
        '    // ---- [v319] 计时尺子（instrument）',
        '    // ---- [v273] 并行轴：按**绝对** 64 B 缓存行分配输出 ----',
        SPIN_NOTE, 'spin 计时尺（kernel 分支）')

    snap(src, '06_cut_spin')
    wr(kp, src)

    # ---- 8. host + tiling 头：spin 一并删掉（两侧共用同一份头，布局自洽）----
    hp = os.path.join(DST, 'op_host', 'radius.cpp')
    h = rd(hp)
    h = cut_between(
        h,
        '        // ---- [v319] 计时尺子：',
        '        // ---- [v325] 查询分块宽度',
        '        // [v379-slim] v319 计时尺已删（spin 恒 0，循环永不执行）；见 op_kernel/radius.cpp 同处注释。\n\n',
        'host: spin 赋值')
    wr(hp, h)

    tp = os.path.join(DST, 'op_kernel', 'radius_tiling.h')
    t = rd(tp).split('\n')
    keep = [x for x in t if x.strip() != 'uint32_t spin;']
    assert len(keep) == len(t) - 1, 'spin field not found exactly once in radius_tiling.h'
    print('  drop %-46s %6d B' % ('radius_tiling.h: uint32_t spin;', len(t) - len(keep) and 1))
    wr(tp, '\n'.join(keep))
    n1 = len(src.encode('utf-8'))
    print('\nv379 kernel %d B  md5 %s   Δ=%+d B (%+.1f%%)' % (
        n1, hashlib.md5(open(kp, 'rb').read()).hexdigest().upper(), n1 - n0,
        100.0 * (n1 - n0) / n0))


if __name__ == '__main__':
    main()
    if '--stages' in sys.argv:
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_stages')
        os.makedirs(d, exist_ok=True)
        for lab, txt in STAGES:
            fn = os.path.join(d, lab + '.cpp')
            with io.open(fn, 'w', encoding='utf-8', newline='\n') as f:
                f.write(txt)
            print('  stage %-26s %6d B' % (lab, len(txt.encode('utf-8'))))
        print('stages -> %s  (%d)' % (d, len(STAGES)))
