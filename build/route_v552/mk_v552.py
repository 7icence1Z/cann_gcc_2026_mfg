# -*- coding: utf-8 -*-
"""生成 v552 实验族（4 个目录，除 `#define RADIUS_MIN_MODE` 那一行外逐字节相同）。

血统 = ops/radius/v373-ntab（第 161 炮，判题机 8/8 Pass，内核 md5 7CB9B829557423C8F0D011D845853ACA）

    v552-minuse  mode 1  B  ：µs 格专用极简入口生效（交付包）
    v553-a0ret   mode 3  A0 ：老路 RadiusGridScan 入口即 return（老路入口天花板）
    v554-b0ret   mode 2  B0 ：极简入口的门开着，但进 RadiusRunRange 即 return（极简核入口天花板）
    v555-m0off   mode 0  —— ：门关闭 = 只多一段 `#if 0` 的原文 ⇒ 与 v373 语义逐字节同（本地 A 列）

唯一变量（逻辑上）：`RadiusRunRange` 入口处那条**先于一切路由**的极简路径接管。
具体到文件与行见各包 NOTES.md（生成后由本脚本打印）。

用法：
    python -B build/route_v552/mk_v552.py            # 生成/覆盖四个目录
    python -B build/route_v552/mk_v552.py --check    # 只校验（不写盘）
"""
import hashlib
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v373-ntab')

ARMS = [
    ('v552-minuse', 1, 'B'),
    ('v553-a0ret', 3, 'A0'),
    ('v554-b0ret', 2, 'B0'),
    ('v555-m0off', 0, 'm0'),
]

# ---------------------------------------------------------------- E1: 模式开关
E1_ANCHOR = '// ======== [CORE-BEGIN] ========\n'
E1_ADD = """// =====================================================================
// [v552] 实验模式开关（唯一定义点；必须放在 [CORE-BEGIN] **之内**）
//   0 = 关闭：与 v373-ntab **逐字节同源**（下面那段 `#if RADIUS_MIN_MODE != 0` 整段不编）
//   1 = B：µs 格专用极简入口生效（交付包默认）
//   2 = B0：极简入口的门开着，但进 `RadiusRunRange` 即 return（极简核的「入口天花板」臂）
//   3 = A0：老路 `RadiusGridScan` 入口即 return（老路的「入口天花板」臂）
//   ⇒ 2/3 两臂输出的必然是垃圾（verify=FAIL 属预期）：它们只用来测**入口固定开销**，
//     一个字节的输出都不参与语义判定。
//   本地对拍用 `-DRADIUS_MIN_MODE=0` 覆盖本默认值（build/route_v552/suite_min.py）。
// =====================================================================
#ifndef RADIUS_MIN_MODE
#define RADIUS_MIN_MODE 1
#endif

"""

# ------------------------------------------- E2: 门 + 极简扫（插在 RadiusRunRange 前）
E2_ANCHOR = ('// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数）)\n')
E2_ANCHOR = '// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）\n'
E2_ADD = """#if RADIUS_MIN_MODE != 0
// =====================================================================
// [v552] µs 格专用**极简入口**——这条线的唯一问题：
//   「我们 15~20 µs 的进入开销，是不是这个内核自己的结构/复杂度造成的？」
// 已经排除过的（都不动这个数，见 AGENTS / build/devlab/notes）：
//   编译实例数减半（v385）· 执行符号 −96.7% · 镜像/取指体积 0.005 µs/KB · `noinline` 冷路径 ≤1 µs
//   ⇒ 那些只动了「符号与体积」。**没有人试过用一个完全不同结构的极简核接管同一条查询。**
//
// 所以 B 臂在结构面上做到**归零**（这是本实验的自变量，不是顺手优化）：
//   零造表（不用 `ix`，也不用 `ixs`）· 零 `LocalTensor`（`InitBuffer` = 0，UB 一个字节不申请）·
//   零 DMA（不 `DataCopy` / `Gather` / `DataCopyPad` / `CompareScalar` / `GatherMask`）·
//   零 `SyncAll` / `SetFlag` / `WaitFlag` · 零 GM workspace · 零批号二分 · 零 hash 表
// 唯一的循环 = 一条查询从 j=0 升序扫到 n，收满 k 即停。
//
// 为什么它**不是新语义**（这条是本实验能做、且能写死门的原因）：
//   门只放行「单批（`!seg`，即 bx<=1 ∧ by<=1）∧ 非探针 ∧ m∈[1,80] ∧ n∈[1,4096] ∧ k∈[1,64)」。
//   单批时题面 L267/L268 把 `ptr_x` 端点钉成 `[0, n]` ⇒ 老路里每条查询的扫描窗恒为 `[0, n)`，
//   而「从 `xbe = n` 回绕」的两段都退化成空 ⇒ 老路（标量链 / 向量臂 / 分块臂）的列表
//   ≡「`[0,n)` 升序、收满 k 即停、空槽 (-1,-1)」。
//   ⇒ 极简入口直接调**同一个** `RadiusScanQuery`，等价是**构造性**的，不是推理：
//     写端 `RadiusPut`、扫描序、`ignSame` 判据、`m*k` 写端偏移、空槽 (-1,-1) 全部是原函数。
//   出带的形状一条都不碰（`k >= 64` 的 c3、大 m 的 c4/c5/c6、多批的 c2/c8、
//     以及任一探针态）⇒ 下一行就 fail-open 回老路，逐字节不动。
//   ⚠️ `bx==1 ∧ by>1` 被**显式排除**（那一类老路在 `bhead=true` 下把 `[0,n)` 扫两遍，
//     hits<k 时会写重复点——那是基线自己的形状，不在本实验范围内）。
// =====================================================================

// 进入门：纯函数，只读 `RadiusCoreArgs`（真机上这些字段由 `SetTiling` 填好，本地由驱动直接填）
//   ⇒ 不碰 tiling 结构、不碰 op_host ⇒ 本地能和真机跑**同一份**判定（suite_min.py 直接打边界）。
__aicore__ inline bool RadiusMinGate(const RadiusCoreArgs &a) {
    return (RADIUS_MIN_MODE == 1 || RADIUS_MIN_MODE == 2) &&
           !a.seg && a.bx <= 1 && a.by <= 1 &&   // ① 单批：窗恒 [0,n) ⇒ 等价性可证
           !a.probe &&                            // ② 探针态是诊断输出（空槽写 (i,-2)），不许接管
           a.m >= 1 && a.m <= 80 &&               // ③ 判题 µs 级格（c1/c2/c7/c8）的尺寸带
           a.n >= 1 && a.n <= 4096 &&
           a.k >= 1 && a.k < 64;
}

// 极简扫：整段 [0, n) 一遍、升序、收满 k 即停。**除了 y 的一次解码，没有任何预处理。**
template <int DD, bool FP16>
__aicore__ inline void RadiusMinScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                     int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n = a.n;
    for (int64_t i = qs0; i < qs1; ++i) {
        float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yf[0];
            y1 = yf[1];
            if (DD == 3) { y2 = yf[2]; }
        }
        // xb = 0、xe = n ⇒ 「头段 [0,xb)」与「从 xe 起的回绕」双双为空；
        //   probe = false（默认实参）⇒ 空槽写 (-1,-1)；bhead 不参与（p0end = xe = n）。
        RadiusScanQuery<DD, FP16>(i, 0, n, 0, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame,
                                  a.o0, a.o1, a0, b0, a1, b1);
    }
}
#endif  // RADIUS_MIN_MODE != 0

"""

# ------------------------------------------------- E3: A0 臂（老 GridScan 入口即 return）
E3_ANCHOR = """                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t NB  = (int64_t)GrdChunk<DD>::NB;
"""
E3_ADD = """                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
#if RADIUS_MIN_MODE == 3
    // [v553 · A0 臂] 老路入口天花板：进 `RadiusGridScan` 即 return
    //   = 第 167/170 炮那个 `ret0` 探针（当时读 15.17 µs，`p00entry` 读 16.10 µs）。
    //   本臂只测「老路在**同一台机、同一时间窗**里的入口固定开销」，输出必然是垃圾。
    (void)a; (void)qs0; (void)qs1; (void)a0; (void)b0; (void)a1; (void)b1;
    return true;
#endif
    const int64_t NB  = (int64_t)GrdChunk<DD>::NB;
"""

# --------------------------------------------------- E4: 入口接管（先于一切路由）
E4_ANCHOR = """                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    // [v326] fp32 且单批（!seg）⇒ 走向量门控扫描（第 137 炮起的新主力路径）
"""
E4_ADD = """                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
#if RADIUS_MIN_MODE != 0
    // ===== [v552] 本发唯一变量：极简入口**先于**下面所有路由接管 =====
    //   门（`RadiusMinGate`）只放行单批 ∧ 非探针 ∧ m<=80 ∧ n<=4096 ∧ k<64；
    //   其余形状在这里就是一次常量判断，紧接着落回 v373 原路 ⇒ 逐字节不动。
    if (RadiusMinGate(a)) {
#if RADIUS_MIN_MODE == 2
        // [v554 · B0 臂] 门开着但**进核即 return** ⇒ 极简核的入口天花板。
        //   与 A0（mode 3）在同一时间窗内配对 ⇒ 两者相等即「15 µs 与内核结构无关」。
        (void)qs0; (void)qs1; (void)a0; (void)b0; (void)a1; (void)b1;
        return;
#else
        RadiusMinScan<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
        return;
#endif
    }
#endif  // RADIUS_MIN_MODE != 0
    // [v326] fp32 且单批（!seg）⇒ 走向量门控扫描（第 137 炮起的新主力路径）
"""

EDITS = [
    ('E1-mode-switch', E1_ANCHOR, E1_ADD, 'after'),
    ('E2-gate+minscan', E2_ANCHOR, E2_ADD + E2_ANCHOR, 'replace'),
    ('E3-a0ret', E3_ANCHOR, E3_ADD, 'replace'),
    ('E4-dispatch', E4_ANCHOR, E4_ADD, 'replace'),
]


def md5f(p):
    h = hashlib.md5()
    with io.open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest().upper()


def patch(text, tag, anchor, add, how):
    c = text.count(anchor)
    assert c == 1, '%s: anchor appears %d times' % (tag, c)
    if how == 'replace':
        return text.replace(anchor, add)
    i = text.index(anchor) + len(anchor)
    return text[:i] + add + text[i:]


def main():
    check = '--check' in sys.argv
    ks = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    with io.open(ks, encoding='utf-8', newline='') as f:
        orig = f.read()
    assert orig.count('\r') == 0, 'v373 内核必须是纯 LF'
    print('血统 %s  radius.cpp %d B  md5 %s  LF行=%d'
          % (os.path.basename(SRC), len(orig.encode('utf-8')), md5f(ks), orig.count('\n')))

    body = orig
    for (tag, anchor, add, how) in EDITS:
        body = patch(body, tag, anchor, add, how)
    assert body.count('\r') == 0
    lines = body.split('\n')
    # 打出行号，供 NOTES 引用
    def ln(sub):
        for i, l in enumerate(lines):
            if sub in l:
                return i + 1
        return -1
    marks = {
        'mode': ln('#define RADIUS_MIN_MODE 1'),
        'gate': ln('inline bool RadiusMinGate('),
        'scan': ln('inline void RadiusMinScan('),
        'a0ret': ln('#if RADIUS_MIN_MODE == 3'),
        'dispatch': ln('if (RadiusMinGate(a)) {'),
    }
    print('生成后 %d B  LF行=%d  行号: %s' % (len(body.encode('utf-8')), body.count('\n'), marks))

    for (name, mode, tag) in ARMS:
        dst = os.path.join(ROOT, 'ops', 'radius', name)
        if check:
            print('  [check] %-14s -> %s' % (name, '存在' if os.path.isdir(dst) else '缺'))
            continue
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.copytree(SRC, dst)
        # 只改一行：默认模式
        new = body.replace('#define RADIUS_MIN_MODE 1\n#endif',
                           '#define RADIUS_MIN_MODE %d\n#endif' % mode, 1)
        assert ('#define RADIUS_MIN_MODE %d\n#endif' % mode) in new
        with io.open(os.path.join(dst, 'op_kernel', 'radius.cpp'), 'w',
                     encoding='utf-8', newline='\n') as f:
            f.write(new)
        print('  写入 %-14s mode=%d (%s)  md5=%s' %
              (name, mode, tag, md5f(os.path.join(dst, 'op_kernel', 'radius.cpp'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
