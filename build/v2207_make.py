# -*- coding: utf-8 -*-
"""v2207-us4-pubmin 生成器：从 v2202-c5-cidfold 复制 4 个文件，只改 op_kernel/radius.cpp 的 4 处。

唯一变量（一个轴：**每查询串行开销**，两个互不相交的子项）：
  A) 发布段 op 数 3/查询 -> 1/查询
     A-① 每核一次 `Duplicate(cS, -1, tot8i)`（原来是每查询一次 `Duplicate`，非 segA 落在 `tmpf`、
          segA 落在 `cS` 行上）
     A-② 删掉每查询一次的预填（两个分支都删）
     A-③ 非 segA 的 `GatherMask` 直写发布行 `cS[rowOff]`，删掉每查询一次的 32-lane `Adds(...,0.0f)` 拷贝
  B) segA 的段指针 GM 标量读 3/查询 -> 每个**段**一次（`px[]`/`px[1]`/`py[]` 是常量 GM 数组，
     `scB` 单调不减、段内不变）

不动 host / tiling_key / radius_tiling.h（三件与父包逐字节相同 ⇒ `B` 与 `t0(B)` 原样）。
"""
import hashlib
import os
import shutil

KD = os.path.join('ops', 'radius')
PAR = 'v2202-c5-cidfold'
PKG = 'v2207-us4-pubmin'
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


H1_OLD = '    LocalTensor<uint32_t> mk8U = mk8.template ReinterpretCast<uint32_t>();   // 128 个 32-bit 掩码字 = 4096 bit\n'

H1_NEW = H1_OLD + """    //   ===== [v2207 · 唯一变量 A-①] 发布行 `-1` 预填：每查询 1 次 → **每核 1 次** =====
    //   `cS` 是本核全部查询的发布行（`tot8 = nq*kk8` 个 float，入口已闸 `tot8 <= 1024 == cS 容量`），
    //   每行在本核生命周期内只被写一次 ⇒ 预填只需在**批次循环之前**做一次。
    //   父包把它放在批次循环里、每查询一次（非 `segA` 落在 `tmpf[t*asw]`，`segA` 落在 `cS[rowOff]`），
    //   那是 `rem` 条 32-lane 的向量 op（每条 ≥73 cycle 的独立 op 价，与 lane 数无关）。
    //   落点 `oIX` 与 `ixs`/`pmsk` 同址：`ixs`/`pmsk` 的**最后一次**读是上面的解交错
    //   （`GatherMask` DD==2 / `Gather` DD==3），其后的 `PipeBarrier<PIPE_V>` 已保证 WAR 安全。
    Duplicate(cS, -1.0f, tot8i);
    PipeBarrier<PIPE_V>();
"""

H2_OLD = """            if (!segA) {
                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）
            } else {
                // [v2136] 三区序要重排，-1 的预填必须落在**发布行** `cS` 上（`tmpf` 在这一支不用）
                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
            }
"""

H2_NEW = """            //   [v2207 · 唯一变量 A-②] 每查询一次的 `-1` 预填已上提到本函数上方（每核一次）。
"""

H3_OLD = """            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）
        }
        PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）
"""

H3_NEW = """            //   ===== [v2207 · 唯一变量 A-③] 压实**直写发布行**，删掉每查询一次的 32-lane 拷贝 =====
            //   等价的三个前提：① A-① 已把本核全部 `cS` 行铺满 `-1`；② `GatherMask` 覆写前
            //   `rsvdCnt` 个槽、尾巴保持原值；③ `rowOff = (q0+t)*kk8`，而 `kk8 % 8 == 0`
            //   ⇒ 行基址 32 B 对齐（`oIX` 自身是 512 的倍数，见 UB 布局）。
            GatherMask(cS[(uint32_t)((q0 + (int64_t)t) * kk8)].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask ⇒ 下一轮(CompareScalar 覆写 mk8)
"""

H4_DECL_OLD = """    int64_t scB = 0;
    if (segA) {
"""

H4_DECL_NEW = """    int64_t scB = 0;
    //   ===== [v2207 · 唯一变量 B] 段指针缓存 =====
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

H4_BODY_NEW = """            //   ===== [v2207 · 唯一变量 B] 段指针 GM 读 3/查询 → 每个段一次 =====
            if (cSeg < 0) {                          // 本核第一查询：三笔读全做一次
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
        with open(os.path.join(src, rel), 'rb') as f:
            b = f.read()
        if rel != KREL:
            with open(d, 'wb') as f:
                f.write(b)
            print('  复制 %-32s %8d B  md5=%s（逐字节同父包）' % (rel, len(b), md5b(b)))
            continue
        s = b.decode('utf-8')
        assert '\r' not in s, '父包 kernel 含 CR'
        s = rep(s, H1_OLD, H1_NEW, 'H1')
        s = rep(s, H2_OLD, H2_NEW, 'H2')
        s = rep(s, H3_OLD, H3_NEW, 'H3')
        s = rep(s, H4_DECL_OLD, H4_DECL_NEW, 'H4d')
        s = rep(s, H4_BODY_OLD, H4_BODY_NEW, 'H4b')
        nb = s.encode('utf-8')
        with open(d, 'wb') as f:
            f.write(nb)
        print('  生成 %-32s %8d B  md5=%s（父包 %d B, %+d B）'
              % (rel, len(nb), md5b(nb), len(b), len(nb) - len(b)))
    tot = 0
    print()
    for rel in FILES4:
        b = rdb(os.path.join(dst, rel))
        tot += len(b)
        print('  %-32s %8d B  CRLF=%d  md5=%s'
              % (rel, len(b), b.count(b'\r\n'), md5b(b)))
    print('  合计 %d B / 上限 390000 B（余 %d）' % (tot, 390000 - tot))


if __name__ == '__main__':
    main()
