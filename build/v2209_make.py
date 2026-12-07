# -*- coding: utf-8 -*-
"""`v2209-us4-pubmin2` 生成器：从 `v2202-c5-cidfold` 整目录复制 4 个上传文件，
**只**改 `op_kernel/radius.cpp` 里 `RadiusSmallDirect` 的发布段（`cS`）。

本包是 `v2207-us4-pubmin` 的**修复版**（v2207 已冻结、一个字节都不动）：
  v2207 的 `!segA` 支把 `GatherMask` 直写 `cS[rowOff]`（行步长 `kk8` = 32、`cS` 只有 1024 float），
  而 `GatherMask` 的写出长度 = 命中数 H（最多 `nvu` = 2048）⇒ H > kk8 时踩坏后面若干行已预填的
  `-1.0f`，严重时越界踩到 `oIXI`（`ixf`）。本包把 `cS` 迁进 24 KB 的 `oRAW`，并把 `!segA` 改成
  **逐查询「洗本行 → 压实本行」交错**（正序），从而对任意命中分布与父包逐位一致。

唯一变量（仍然是那一个轴：**每查询串行开销**）：
  A  `cS` 落点 `oIX`（8 KB，1024 float）→ `oRAW`（24 KB，6144 float），`-1` 预填改为
     `if (segA)` 每核一次；`!segA` 的"预填 + 压实 + 32-lane `Adds` 拷贝"三段 → 每查询
     「`Duplicate` 本行 → `GatherMask` 本行」两段（删掉 `Adds` 纯拷贝）。
  B  `segA` 的段指针 GM 标量读 3/查询 → 每个**段**一次（`px[]`/`px[+1]`/`py[]` 是常量表，
     `scB` 单调不减、段内不变）。**与 v2207 的 B 逐字相同**（该项经 v2207 验证安全）。

不动 host / tiling_key / radius_tiling.h（三件与父包逐字节相同 ⇒ `B` 与 `t0(B)` 原样）。
"""
import hashlib
import os

KD = os.path.join('ops', 'radius')
PAR = 'v2202-c5-cidfold'
PKG = 'v2209-us4-pubmin2'
FILES4 = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
KREL = 'op_kernel/radius.cpp'


def rdb(p):
    with open(p, 'rb') as f:
        return f.read()


def md5b(b):
    return hashlib.md5(b).hexdigest()


def rep(s, old, new, tag):
    n = s.count(old)
    if n != 1:
        raise SystemExit('[%s] 锚点计数 %d != 1' % (tag, n))
    return s.replace(old, new)


# ---------------------------------------------------------------- H1b: 死掉的 tmpf / 过期的"三段发射"注释
H1B_OLD = """    LocalTensor<float> tmpf(TPosition::VECCALC, oTT, NBB);   // 压实缓冲（容量 NBB >= nvu）
"""

H1B_NEW = """    //   [v2209] 原 `tmpf`（`oTT`，压实缓冲）已无任何用户：`!segA` 改成把 `GatherMask` 直接压在
    //   发布行 `cS` 上，`segA` 压在自己的 `d2` 切片上 ⇒ 这个 16 KB 的 `LocalTensor` 声明整条删除。
"""

H0_OLD = """        //   ===== [v2093 · q-vs] 压实段三段发射：屏障 3*rem → 3 =====
        //   父包每查询 Duplicate→GatherMask→Adds 各夹一道 `PIPE_V`（3 道/查询）；
        //   本包把 `rem` 条查询的同类 op 排成三段，段内落点互不相交（步长 `asw >= as >= al >= nvu`），
        //   于是只剩「预填→GatherMask」「GatherMask→Adds」「Adds→下一轮预填」三道。
        //   ⚠️ 与 v2068（T10 判题负结果）的区别：v2068 把预填长度取成 `tl`（lane ×rem 白做）；
        //   本包每条查询仍只预填 `kk8` 格 —— **只合并屏障，不放大 lane**。
"""

H0_NEW = """        //   ===== [v2209 · 发布段的屏障账（A-③ 的代价项）] =====
        //   父包（承 v2093）把 `rem` 条查询的同类 op 排成三段，一批只付 3 道 `PIPE_V`；
        //   本包必须**逐查询**交错「洗行 → 压实」，于是 2 道/查询 = 2·rem/批。
        //   净账：删掉 `rem` 条 32-lane 的 `Adds` 纯拷贝（每查询 1 条向量 op），
        //         多付 `2·rem - 3` 道屏障（`rem = 2` ⇒ +1、`rem = 4` ⇒ +5；一道 ≈ 1.04 cycle）。
        //   ⇒ 这一项是**正确性买来的**，不是回归：只有逐查询交错，压实的跨行溢出才会被
        //     下一行自己的洗行清掉（详见下面 A-③ 那段）。
        //   ⚠️ 「先洗 rem 行、再统一压实」省屏障但是**错的**（v2207 的 bug 就是这个形态）。
"""


# ---------------------------------------------------------------- H1: cS 迁入 oRAW
H1_OLD = """    LocalTensor<float> cS  (TPosition::VECCALC, oIX,         1024u);
"""

H1_NEW = """    //   ===== [v2209 · 唯一变量 A-①] 发布行 `cS` 迁入 `oRAW`（24 KB = 6144 float）=====
    //   为什么必须迁：`GatherMask` 的写出长度 = 命中数 H（`rsvdCnt`，最多 `nvu` = **2048**），
    //   而 `!segA` 的行步长只有 `kk8`（如 32）。父包让 `GatherMask` 落在 `tmpf`（`oTT`，16 KB），
    //   再把**前 `kk8` 格**拷进 `cS`；v2207 删掉那次拷贝后 `GatherMask` 直接落 `cS[rowOff]`，
    //   于是一条命中数 > `kk8` 的查询会写穿后面几行已预填的 `-1.0f`，甚至会越过 `cS` 的 8 KB
    //   踩到 `oIXI` 的 `ixf`（那是 `GatherMask` 自己的源表）。
    //   容量证明（入口已闸 `tot8 <= 1024`、`nuv <= n <= NB`）：
    //     `max_write_end = (nq-1)*kk8 + nvu < tot8 + nvu <= 1024 + 2048 = 3072 <= 6144`
    //   ⇒ 留足 12 KB 安全带，**最后一行的溢出也只落在 `oRAW` 内部**。
    //   `oRAW` 的生命周期：点 DMA 落 `raw`（fp16 时 `Cast(raw, rawH)` 也写 `raw`），
    //   最后一次读是解交错（`DD==2` `GatherMask` / `DD==3` `Gather`）及其后那道
    //   `PipeBarrier<PIPE_V>()`；此后到本函数 `return` **再无任何代码读写 `oRAW`**
    //   （y 的落点是 `oYDC`，fp32 的 y 在 `oRAWH`）⇒ 本处接管是 WAR 安全的。
    //   对齐：`oRAW` 是 512 B 的倍数，`rowOff = (q0+t)*kk8` 且 `kk8 % 8 == 0`
    //   ⇒ 行基址恒 32 B 对齐（`Duplicate` / `GatherMask` 的全宽写要求）。
    static_assert(1024u + NB <= NB * 3u,
                  "v2209: cS 在 oRAW 里必须装得下 `tot8 + nvu`（<= 1024 + 2048 = 3072 float）");
    LocalTensor<float> cS  (TPosition::VECCALC, oRAW,       NB * 3u);
"""

# ---------------------------------------------------------------- H2: segA 的每核一次预填
H2_OLD = '    LocalTensor<uint32_t> mk8U = mk8.template ReinterpretCast<uint32_t>();   // 128 个 32-bit 掩码字 = 4096 bit\n'

H2_NEW = H2_OLD + """    //   ===== [v2209 · 唯一变量 A-②] `segA` 的发布行 `-1` 预填：每查询 1 次 → **每核 1 次** =====
    //   `segA`（`bx > 1 ∧ DD == 2 ∧ !FP16 ∧ kk < 64 ∧ !gate322`，判题 c2）只由**标量**循环
    //   `SetValue(rowOff + nSl, …)` 写 `cS`，`nSl < kk <= kk8` ⇒ 绝不越过行尾 ⇒ 一行洗一次就够
    //   （父包在批次循环里每查询洗一次 `kk8` 格，删掉的是那 `rem` 条 32-lane 的向量 op）。
    //   `!segA` 不在这里预填：它**逐查询**洗本行（见下面 A-③），因为压实会往高地址溢出。
    if (segA) {
        Duplicate(cS, -1.0f, tot8i);
        PipeBarrier<PIPE_V>();                       // 预填 → 首个 GatherMask / 首个 SetValue
    }
"""

# ---------------------------------------------------------------- H3: 发布段两分支重写
H3_OLD = """        for (int32_t t = 0; t < rem; ++t) {
            if (!batchMask) {
                PipeBarrier<PIPE_V>();
                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
            }
            if (!segA) {
                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）
            } else {
                // [v2136] 三区序要重排，-1 的预填必须落在**发布行** `cS` 上（`tmpf` 在这一支不用）
                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
            }
        }
        if (!segA) {
        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）
        }
        PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）
        } else {
"""

H3_NEW = """        if (!segA) {
        //   ===== [v2209 · 唯一变量 A-③] `!segA`：**逐查询**「洗本行 → 压实直写本行」=====
        //   为什么必须交错、不能"先把 rem 行全洗成 -1、再按 t 升序统一压实"：
        //     `GatherMask` 的写出长度是 `rsvdCnt` = 本查询命中数 H，而一行的容量只有 `kk8`。
        //     H > kk8 时它的写出会越到**后面若干行**（最多 `nvu` = 2048 个 float）。
        //     先洗后压 ⇒ 第 t 行的溢出留在第 t+1 行里，而第 t+1 行已经洗过、不会再洗
        //     ⇒ 发布出去的就是被踩坏的值（v2207 的 bug 正是这个形态，见 NOTES §2）。
        //   交错（正序 t = 0..rem-1）为什么对：
        //     ① 第 t 行在被压实**之前**刚被 `Duplicate(cS[rowOff], -1, kk8i)` 洗过；
        //     ② 压实只往**高地址**写（`dst.p[w]`，w >= 0）⇒ 第 t 行不会碰它前面任何一行；
        //     ③ 于是第 t 行被洗之后，唯一还能改它的只有它自己的压实与它自己的 -1 尾巴
        //     ⇒ 循环结束时 `cS[0, tot8)` 与父包（压实到 `tmpf` 再拷前 `kk8` 格）**逐位一致**：
        //        H <= kk8 时 = H 个命中 ++ (kk8-H) 个 -1；H > kk8 时 = 前 kk8 个命中（父包也是截断）。
        //   越界上界：见 A-①，`tot8 + nvu <= 3072 <= 6144`（`cS` 在 `oRAW` 里）。
        for (int32_t t = 0; t < rem; ++t) {
            if (!batchMask) {
                PipeBarrier<PIPE_V>();               // 上一批 GatherMask 读 mk8 → 本查询覆写 mk8
                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();               // CompareScalar → 下面 GatherMask 读掩码
            }
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            const uint32_t mOff   = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            Duplicate(cS[rowOff], -1.0f, kk8i);      // 洗本行（父包洗的是 tmpf，同样 1 条/查询）
            PipeBarrier<PIPE_V>();                   // 洗本行 → 压实本行
            GatherMask(cS[rowOff].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_V>();                   // 压实本行 → 洗下一行（溢出只往高地址）
        }
        } else {
        //   ===== [v2209 · 唯一变量 A-②] `segA` 的 `-1` 预填已在批次循环之前**每核一次**做过 =====
        //   ⚠️ `!batchMask`（`rem == 1`）那条**每查询**的 `CompareScalar` 必须留在 `t` 循环里：
        //     此时 `mk8` 每条查询复用偏移 0（`mOff = 0`），掩码是"本查询的"，不能提前算。
        if (!batchMask) {
            for (int32_t t = 0; t < rem; ++t) {
                PipeBarrier<PIPE_V>();               // 上一批 GatherMask 读 mk8 → 本查询覆写 mk8
                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();               // CompareScalar → 下面 GatherMask 读掩码
            }
        }
"""

# ---------------------------------------------------------------- H4: B（段指针缓存，与 v2207 逐字相同）
H4_DECL_OLD = """    int64_t scB = 0;
    if (segA) {
"""

H4_DECL_NEW = """    int64_t scB = 0;
    //   ===== [v2209 · 唯一变量 B] 段指针缓存（与 v2207 逐字相同，已验安全）=====
    //   `a.px`/`a.py` 是 `__gm__ int64_t *`（本文件 L27-28）⇒ 每次下标都是 **GM 标量读（≈73 cycle）**。
    //   父包在每查询里读 3 次（`py[scB+1]` 判据 + `px[scB]` + `px[scB+1]`）。而这两张表都是**常量**，
    //   `scB` 单调不减、段内不变 ⇒ 三次读的值在段内恒同，只需**换段时**重读一次。
    int64_t cSeg = -1, cXb = 0, cXbe = 0, cPyN = 0;
    if (segA) {
"""

H4_BODY_OLD = """            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }   // 与标量支 L3263 同式
            int64_t xb = 0;
            int64_t xbe = 0;
            if (scB < a.bx) {
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            } else {
                scB = a.bx - 1;                      // 与标量支 L3276 同式（host 已保证 bx >= 1）
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            }
"""

H4_BODY_NEW = """            //   ===== [v2209 · 唯一变量 B] 段指针 GM 读 3/查询 → 每个段一次 =====
            if (cSeg < 0) {                          // 本核第一查询（或刚被钳位复位）：三笔读全做一次
                if ((scB + 1) < a.by) { cPyN = a.py[scB + 1]; }
                if (scB < a.bx) { cXb = a.px[scB]; cXbe = a.px[scB + 1]; }
                cSeg = scB;
            }
            while ((scB + 1) < a.by && cPyN <= qi) {  // 判据用缓存（与 L3263 同式，只是不重读）
                ++scB;
                if (scB < a.bx) { cXb = a.px[scB]; cXbe = a.px[scB + 1]; }
                cPyN = ((scB + 1) < a.by) ? a.py[scB + 1] : cPyN;
                cSeg = scB;
            }
            int64_t xb = 0;
            int64_t xbe = 0;
            if (scB < a.bx) {
                xb  = cXb;
                xbe = cXbe;
            } else {
                scB = a.bx - 1;                      // 与标量支 L3276 同式（host 已保证 bx >= 1）
                cSeg = -1;                           // 钳位支极罕见（by == bx 且走到末段外）：退回直读
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            }
"""


def main():
    dst = os.path.join(KD, PKG)
    src = os.path.join(KD, PAR)
    if os.path.isdir(dst):
        raise SystemExit('目标已存在：%s' % dst)
    os.makedirs(dst)
    for rel in FILES4:
        d = os.path.join(dst, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        b = rdb(os.path.join(src, rel))
        if rel != KREL:
            with open(d, 'wb') as f:
                f.write(b)
            print('  复制 %-32s %8d B  md5=%s（逐字节同父包）' % (rel, len(b), md5b(b)))
            continue
        s = b.decode('utf-8')
        assert '\r' not in s, '父包 kernel 含 CR'
        s = rep(s, H1_OLD, H1_NEW, 'H1')
        s = rep(s, H1B_OLD, H1B_NEW, 'H1b')
        s = rep(s, H0_OLD, H0_NEW, 'H0')
        s = rep(s, H2_OLD, H2_NEW, 'H2')
        s = rep(s, H3_OLD, H3_NEW, 'H3')
        s = rep(s, H4_DECL_OLD, H4_DECL_NEW, 'H4d')
        s = rep(s, H4_BODY_OLD, H4_BODY_NEW, 'H4b')
        nb = s.encode('utf-8')
        assert b'\r' not in nb, '生成物含 CR'
        with open(d, 'wb') as f:
            f.write(nb)
        print('  生成 %-32s %8d B  md5=%s（父包 %d B, %+d B）'
              % (rel, len(nb), md5b(nb), len(b), len(nb) - len(b)))
    tot = 0
    print()
    for rel in FILES4:
        b = rdb(os.path.join(dst, rel))
        tot += len(b)
        print('  %-32s %8d B  CRLF=%d  CR=%d  md5=%s'
              % (rel, len(b), b.count(b'\r\n'), b.count(b'\r'), md5b(b)))
    print('  合计 %d B / 上限 390000 B（余 %d）' % (tot, 390000 - tot))


if __name__ == '__main__':
    main()
