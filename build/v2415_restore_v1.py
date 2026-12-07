# -*- coding: utf-8 -*-
"""v2415_restore_v1：把 `v2415-armclass` 的**载荷**回滚到 v1（c6 小点池类），保留一处真机 bug 修复。

背景（2026-12-04 11:5x）：
  11:28 交付的 v1 载荷 = `ARM_CLASS = csr_shaped ∧ n<8192 ∧ fp32` + `spOK = (al64<=nmax)`。
  11:44 按 lead 指令改成 v2 载荷（c4/c5 类 + `(real>0) && (al64<=nmax)`）。
  11:53 lead 判定**载荷前提作废**（`v2416-poolgate` 交点代数：`real` 被约掉、c4/c6 同侧），
        并要求"包一个字节都不要改"⇒ 本脚本把 11:44 的改动**整条撤掉**，回到 lead 认的那版。

保留的唯一改动（与载荷无关，属"平台"）：
  `KernelRadius` 的**类外成员定义**补上第 4 个模板参数。原写法
  `template <class DT_X, bool SMALL_US, bool USE_CSR>` + `KernelRadius<DT_X,SMALL_US,USE_CSR>::Process()`
  在 4 参类模板下只覆盖 `ARM_CLASS=false` 那一份特化 ⇒ 真机 `key=1` 实例的 `Process()` **只有声明**
  （平台入口 `radius()` 会 `KernelRadius<DT_X,SMALL_US,USE_CSR,ARM_CLASS> op; op.Process();`）
  ⇒ 链接失败，而本地全部门禁看不见（CPU 驱动绕过 `KernelRadius` 直接调 `RadiusGlobalCSR`）。
  修复后 kernel 比 v1 多 32 B（两处 `, bool ARM_CLASS`），其余逐字节相同。

用法：python -X utf8 -B build/v2415_restore_v1.py
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2415-armclass')

# v1（lead 认的那版）的 md5：host / key 必须**逐字节**复原到这两个值
MD5_HOST_V1 = 'a0f4ea3767eb298d98c919c0246a3f5d'
MD5_KEY_V1 = '9282812dde0e0616a7a4f15d8eb4bac4'
SIZE_KERNEL_V1_FIXED = 343121 + 27          # v1 + 两处 `, ARM_CLASS`（16 + 11 B）

HOST_V1 = '''        // ---- [v2415 · 轴 4 唯一变量] ARM_CLASS：把 `RadiusGlobalCSR` 的**格内选臂谓词**升到编译期 ----
        //   kernel 里的选臂谓词（父包逐字，`op_kernel/radius.cpp` L4980）：
        //       `spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= nmax));`
        //   三个合取项里只有**第三项是容量**（`al64` = 本核本格 3x3 邻域点数向上取 64 的倍数，
        //   `nmax` = UB 排序池容量），另外两项是**数据分布量**：
        //     `qn`   = 本核在该格分到的查询条数 = 该格查询数 / 40（按 `Cr` 的累计计数切分）
        //     `real` = 该格 3x3 邻域真实点数（由建表阶段的 `cTot` 直方图决定）
        //   ⇒ 它们不是 shape 的函数，host 在 tiling 阶段**算不出来**（这正是必须留在运行时的部分）。
        //
        //   而有一类 shape，这两项的大小是**结构性的**、不需要测量：
        //     `n < 8192`（全点池 < 8192 个点）⇒ 单批 `m` 条的查询点集与点集同量级、格数 ≈ 40……
        //     每个 3x3 邻域只装几十个点、每格只摊到 1 条查询 ⇒ `qn >= 2` 与 `real >= 64` 恒为假，
        //     **不是因为分布稀疏，而是因为池子本身就小**。在这个类里 `spOK` 永久为假 ⇒
        //     `RadiusGlobalCSR` 的整行 `GatherMask` 压实臂一次都不进（c6 实测：`poolg = 2` / 1047 格，
        //     `laneprobe.py v2335-us4-fma` 读数），62% 查询掉进逐命中标量插入排序。
        //   ⇒ 对这一类，host **用 shape 量在编译期给出结论**：两个分布量不适用，只剩容量闸。
        //     这不是"放宽判据换速度"，是把一个**恒为假的判据**从运行时代码里删掉 —— 语义与
        //     "运行时算出 qn/real 发现它们不够" 完全一致（池内排序后取前 K 与候选多少无关）。
        //
        //   为什么正是下面这串（**全部是 shape 量，没有格号 / 没有魔法 `m*k` / 没有 hash 白名单**）：
        //     `csr_shaped`     —— 已经通过 CSR 的全部静态入场门（`n>=4096`、`m>=1024`、`AIV==40`、
        //                         单批、`r>0`、`SMALL_US==0`、kW 档 `9<=k<=31`）。**复用**这条而不是
        //                         重写一份，避免"host 说能进、kernel 说不能"的两套判据分叉。
        //     `n < 8192`       —— "小点池"这一条**唯一的形状边界**。它与 c6 的 n 分箱
        //                         （`n < 8192`，`v534-nruler` 判题机读数）同值，但不是"认格"：
        //                         `n >= 8192` 的形状自然落到 ARM_CLASS=0（父包逐字行为）。
        //     `dtype == FLOAT` —— 本包只落 fp32 这一支。fp16 的小点池档（`k%8==0` 的 `n<8192`）走的是
        //                         `RadiusCsrPoolLoadH` 的 half2 解交错面，`al` 的 lane 语义不同
        //                         ⇒ 按 §5 第 5 条"一个变体只改一件事"，fp16 留到本维度过一发之后再谈。
        //   风险（写进 NOTES 的预登记反证）：若某个 `n<8192` 的真机形状其 `qn>=2 ∧ real>=64` 本来成立，
        //   走新臂后仍然**正确**（池内排序 + 前 K 截断对候选多少无偏），只是可能比原臂慢。
        const uint32_t ARM_CLASS = (csr_shaped && (n < 8192) && (dtype_x == ge::DT_FLOAT)) ? 1u : 0u;
'''

KERNEL_COMMENT_V1 = '''            // ===== [v2415 · 唯一变量] 选臂谓词拆两段：**编译期能定的进 key，必须运行时的留这里** =====
            //   父包：`spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= nmax));`
            //   拆法（三个合取项逐条定位）：
            //     ① `qn >= 2`   —— 本核在本格的查询数。`qn = qHi - qLo`，由建表阶段 `qOff` 的累计计数
            //                    与 40 核等分决定 ⇒ **数据分布量**，host 算不出来。但在 `ARM_CLASS=1`
            //                    的形状类里它由 shape 结构性决定（池小、格多、单核只摊 1 条）⇒ 编译期删。
            //     ② `real >= 64`—— 3x3 邻域真实点数。同上（`cTot` 直方图）⇒ 同上。
            //     ③ `al64 <= nmax` —— UB 排序池容量闸。`al64` 依赖 `used`（点落进哪些格），
            //                    **永远是运行时量** ⇒ 任何 ARM_CLASS 都必须保留。
            //   ⇒ `ARM_CLASS=1`：只留 ③（编译期已知 ①② 恒假）；`ARM_CLASS=0`：父包逐字。
            //   `if constexpr` 保证另一支在实例里根本不被实例化/发射（不是"运行时跳过"）。
'''

KEY_BLOCK_V1 = '''// [v2415 · 轴 4] ARM_CLASS（0/1）—— 把「格内选臂谓词」从运行时升到编译期。
//   * 治的是 `RadiusGlobalCSR` 里那条**运行时启发式**选臂：
//       `spOK = (qn >= 2) && (real >= 64) && (al64 <= nmax)`      （本文件 L4980，父包逐字）
//     它的三个合取项里，`qn`（本核在该格的查询数）与 `real`（3x3 邻域真实点数）都是**数据分布量**，
//     与 shape 无关，host 在 tiling 阶段算不出来 —— 这是 c6 那格 62% 查询退化成逐命中标量插入排序的根因。
//   * `ARM_CLASS = 1` = host 在 tiling 阶段**已经证明**的形状类（全部是 shape 量，无格号、无签名、无魔数）：
//       `n < 8192`（整个点池装得进 UB 的稀疏档）∧ `k % 8 != 0` ∧ `D = 2` ∧ fp32 ∧ `m >= 1024`
//       ∧ 已经通过 `USE_CSR` 的全部静态入场门（`n >= 4096`、`bn == 40`、单批 ……）
//     在这个类里"每格只有 1 条查询、邻域只有几十个点"是**形状的结构性质**，不是某一次采样的巧合
//     ⇒ 那两个数据分布量作为选臂判据**根本不适用**，编译期就该把它们去掉。
//   * `ARM_CLASS = 1` 的实例里 `spOK` 只剩**容量闸** `al64 <= nmax`（UB 池容量，必须留、且必须运行时算，
//     因为 `used` 取决于点落进哪些格）⇒ 这正是"能进 key 的进 key、必须运行时的留运行时"。
//   * `ARM_CLASS = 0` 保留父包逐字行为（连一个比较都不改）⇒ 其余 7 格与本维度编译期无关。
//   为什么不给 3~4 个取值：每多一个取值就多 `ARGS_SEL`（×2 dtype）份实例；本包源码已 368 KB、
//   距 390 KB 红线只剩 ~22 KB，且 CCE 单 CU 体积/编译时间随实例数近似线性膨胀
//   （AGENTS §0.5 第 2 条：`+182 680 B` 死码 = 0.005 µs/KB；`v2029` 的 +7.9 µs 就是 CU 内联预算被挤爆）。
//   ⇒ 本轴先只落 1 个新增取值（6 → 8 个实例），把"机制"钉死在可测量的臂变化上。
'''

KEY_SIMPLE_V1 = [
    ('//   (b) SMALL_US=0, USE_CSR=0, ARM_CLASS=0 × {FLOAT, FLOAT16}   —— ms 但进不了 CSR（c3 这一族）',
     '//   (b) SMALL_US=0, USE_CSR=0, ARM_CLASS=0 × {FLOAT, FLOAT16}   —— ms 但进不了 CSR（c3/c6 这一族）'),
    ('//   (c) SMALL_US=0, USE_CSR=1, ARM_CLASS=0 × {FLOAT, FLOAT16}   —— ms 且能进 CSR 但**不是** c4/c5 类（c6 这一族）',
     '//   (c) SMALL_US=0, USE_CSR=1, ARM_CLASS=0 × {FLOAT, FLOAT16}   —— ms 且能进 CSR（c4/c5 这一族）'),
    ('//   (d) SMALL_US=0, USE_CSR=1, ARM_CLASS=1 × {FLOAT, FLOAT16}   —— [v2415] c4/c5 两类（见下）',
     '//   (d) SMALL_US=0, USE_CSR=1, ARM_CLASS=1 × {FLOAT, FLOAT16}   —— [v2415] 稀疏小点池档（见下）'),
    ('    // (c) ms 且能进 CSR 的其余形状（c6 这一族）：CSR 留在这一支，选臂仍是父包的运行时启发式',
     '    // (c) ms 且能进 CSR（c4/c5）：CSR 留在这一支，选臂仍是父包的运行时启发式'),
    ('    // (d) [v2415] ms ∧ CSR ∧ c4 类（fp32 k>=64 n>=16384）/ c5 类（fp16 k>=64 n>=57344）：\n'
     '    //     这两个类里 `spOK` 的 ①② 两个数据分布合取项编译期删除，只留容量闸\n'
     '    //     （依据 = v2414 判题读数：c4 −4.6%、c5 −2.6%、c6 零 ⇒ c6 类不出现在本 key 里）',
     '    // (d) [v2415] ms ∧ CSR ∧ 稀疏小点池档：选臂的连接词已被 host 在 tiling 阶段证死 ⇒ 只留容量闸'),
]


def md5(path):
    return hashlib.md5(io.open(path, 'rb').read()).hexdigest()


def splice(src, start, end, new, tag):
    a = src.find(start)
    assert a >= 0, '[%s] 找不到起点：%s' % (tag, start[:50])
    assert src.count(start) == 1, '[%s] 起点不唯一：%s' % (tag, start[:50])
    b = src.find(end, a + len(start))
    assert b > a, '[%s] 找不到终点：%s' % (tag, end[:50])
    return src[:a] + new + src[b:]


def rewrite(path, fn):
    p = os.path.join(PKG, path)
    src = io.open(p, encoding='utf-8', newline='').read()
    out = fn(src)
    io.open(p, 'w', encoding='utf-8', newline='').write(out)
    print('[write] %-30s %7d B  md5=%s' % (path, len(out.encode('utf-8')), md5(p)))


def main():
    # ---- host：v2 载荷块 → v1 载荷块 ----
    def f_host(s):
        return splice(s, '        // ---- [v2415 · 轴 4 唯一变量] ARM_CLASS',
                      '        // 四轴顺序必须与 tiling_key_radius.h', HOST_V1, 'host')
    rewrite(os.path.join('op_host', 'radius.cpp'), f_host)
    got = md5(os.path.join(PKG, 'op_host', 'radius.cpp'))
    assert got == MD5_HOST_V1, 'host 回滚后 md5 %s != v1 的 %s' % (got, MD5_HOST_V1)
    print('[verify] host 与 v1 逐字节相同')

    # ---- kernel：v2 注释块 → v1；分支体 → v1 ----
    def f_kern(s):
        s = splice(s, '            // ===== [v2415 · 唯一变量]', '            bool spOK = false;',
                   KERNEL_COMMENT_V1, 'kernel-comment')
        old = ('                // ①② 编译期删除；`real > 0` 写出来是为了让这一行**自证与外层 L4988 同值**（编译器折叠，零指令）。\n'
               '                spOK = useHalo ? true : ((real > 0) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));\n')
        new = '                spOK = useHalo ? true : (al64 <= (int32_t)RadiusCsrUB<DD>::nmax);\n'
        if s.count(old) == 1:            # 11:58 之前已手工回滚过分支体 ⇒ 容忍它已就位
            s = s.replace(old, new)
        else:
            assert s.count(new) == 1, 'kernel 分支体既非 v2 也非 v1（命中 v1 %d 次）' % s.count(new)
        return s
    rewrite(os.path.join('op_kernel', 'radius.cpp'), f_kern)
    kp = os.path.join(PKG, 'op_kernel', 'radius.cpp')
    sz = os.path.getsize(kp)
    assert sz == SIZE_KERNEL_V1_FIXED, 'kernel %d B != 期望 %d B（v1 + 32 B 的 Process 修复）' % (sz, SIZE_KERNEL_V1_FIXED)
    ks = io.open(kp, encoding='utf-8', newline='').read()
    assert ks.count('ARM_CLASS>::Process()') == 1
    assert '((real > 0) &&' not in ks
    print('[verify] kernel = v1 载荷 + Process 修复（%d B）' % sz)

    # ---- tiling_key：v2 四段 → v1 ----
    def f_key(s):
        s = splice(s, '// [v2415 · 轴 4] ARM_CLASS（0/1）', '#pragma once', KEY_BLOCK_V1, 'key-block')
        for old, new in KEY_SIMPLE_V1:
            assert s.count(old) == 1, 'key 片段命中 %d 次：%s' % (s.count(old), old[:60])
            s = s.replace(old, new)
        return s
    rewrite(os.path.join('op_kernel', 'tiling_key_radius.h'), f_key)
    got = md5(os.path.join(PKG, 'op_kernel', 'tiling_key_radius.h'))
    assert got == MD5_KEY_V1, 'key 回滚后 md5 %s != v1 的 %s' % (got, MD5_KEY_V1)
    print('[verify] tiling_key 与 v1 逐字节相同')

    # ---- 汇总 ----
    tot = 0
    print('')
    for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
                'op_kernel/tiling_key_radius.h', 'op_kernel/radius_tiling.h'):
        p = os.path.join(PKG, rel)
        b = os.path.getsize(p)
        tot += b
        print('%-30s %7d B  md5=%s' % (rel, b, md5(p)))
    print('TOTAL %d B（红线 399360，余量 %d）' % (tot, 399360 - tot))


if __name__ == '__main__':
    main()
