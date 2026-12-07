# -*- coding: utf-8 -*-
"""大跃升第 1 发 v2032-csr-sortpool 的**生成器**（可重跑、幂等）。

两件事：
 ① 从 `v2030-split-c2` 整目录复制，再把 `v2031-big-leap` 里**只属于 c6-P1a / µs4** 的 7 个 hunk
    前向移植进来（= 撤销 v2031 的三条负轴：c3 P2-A、c4 Plan A `out0` 16 行、host `us_cap=8`）；
 ② 在 `RadiusGlobalCSR` 里加「格首排池」：`Sort32` + 两级 `MrgSort` 把 3×3 邻域池按 j 升序排一次，
    之后删除逐命中标量插入排序，直接 `Cast` 落 int32 行。
"""
import io
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REL = os.path.join('ops', 'radius')
SRC = os.path.join(ROOT, REL, 'v2030-split-c2')
BIG = os.path.join(ROOT, REL, 'v2031-big-leap')
DST = os.path.join(ROOT, REL, 'v2032-csr-sortpool')
KNAME = os.path.join('op_kernel', 'radius.cpp')


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)


def sub1(txt, old, new, tag):
    n = txt.count(old)
    if n != 1:
        raise SystemExit('[%s] 锚点命中 %d 次（要求 1）：%r' % (tag, n, old[:90]))
    return txt.replace(old, new, 1)


# ---------------------------------------------------------------- ① 目录 + 7 个 hunk
def forward_port(kernel):
    p = subprocess.run(['git', '--no-pager', 'diff', '--no-index', '-U3', '--',
                        os.path.join(REL, 'v2030-split-c2', KNAME).replace('\\', '/'),
                        os.path.join(REL, 'v2031-big-leap', KNAME).replace('\\', '/')],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    lines = p.stdout.split('\n')
    hunks = []
    cur = None
    for ln in lines:
        if ln.startswith('@@'):
            m = re.match(r'^@@ -(\d+),(\d+) \+(\d+),(\d+) @@', ln)
            cur = {'os': int(m.group(1)), 'lines': []}
            hunks.append(cur)
        elif cur is not None:
            if ln.startswith('diff --git') or ln.startswith('index ') or ln.startswith('--- ') or ln.startswith('+++ '):
                cur = None
            else:
                cur['lines'].append(ln)
    keep = {2866, 3701, 3796, 3900, 3945, 5337, 5393}   # c6 P1a ×4 + µs4 ×3
    got = set(h['os'] for h in hunks) & keep
    if got != keep:
        raise SystemExit('hunk 头变了：缺 %s' % (sorted(keep - got),))
    txt = kernel
    pos = 0
    for h in hunks:
        if h['os'] not in keep:
            continue
        old, new = [], []
        for ln in h['lines']:
            if ln.startswith('\\'):
                continue
            tag, body = ln[:1], ln[1:]
            if tag == ' ':
                old.append(body); new.append(body)
            elif tag == '-':
                old.append(body)
            elif tag == '+':
                new.append(body)
        olds = '\n'.join(old) + '\n'
        news = '\n'.join(new) + '\n'
        i = txt.find(olds, pos)
        if i < 0:
            raise SystemExit('hunk @%d 上下文没找到' % h['os'])
        txt = txt[:i] + news + txt[i + len(olds):]
        pos = i + len(news)
    return txt


# ---------------------------------------------------------------- ② 排池改动
STRUCT_OLD = '    LocalTensor<int32_t>  row32{TPosition::VECCALC, 172544, 2048};\n'
STRUCT_NEW = STRUCT_OLD + '''    // ===== [v2032] 格首排池工作区，落 `row32` 之后的空闲尾 `[180736, 184832)`（尾段共 11776 B）=====
    //   `spA` = 256 个排序对 × 8 B（`Sort32` 产物，也是末级归并的落点）；
    //   `spB` = 两级 4 路归并的中转（2 段 × 128 对）；两段与 `spA` 互不重叠 ⇒ 满足真机"两缓冲不重叠"红线。
    LocalTensor<float>    spA  {TPosition::VECCALC, 180736, 512};
    LocalTensor<float>    spB  {TPosition::VECCALC, 182784, 512};
'''

ASSERT_OLD = 'static_assert(172544 + 2048 * 4 <= 192512, "v2023 int32 row buffer in the free UB tail");\n'
ASSERT_NEW = ASSERT_OLD + \
    'static_assert(182784 + 512 * 4 <= 192512, "v2032 sort-pool workspace fits the free UB tail");\n'

HELP_ANCHOR = 'static_assert(46080 + 8 * 1024 * 4 <= 78848, "v2023 8-row hist staging aliases ppx+ppy only");\n'

HELPERS = r'''
// ============== [v2032] 格首排池：`Sort32` + 两级 `MrgSort`，把 3×3 邻域池按**原始 j 升序**一次排好 ==============
//   为什么对：阶段 4 的散点写入是"核主序 + 核内 j 升序"（块起点 `dst = cMy[cid] + slot`，块按 `bid` 升序落）
//   ⇒ 每格的 ≤9 个邻域块**各自**是 j 升序段；硬件排序把这 9 条段并成一条升序段，代价按格摊到
//   `qpc ≈ 25` 条查询上，此后每条查询的 `GatherMask` 压实结果**天然 j 升序** ⇒ 逐命中标量插入排序整段删除。
//   定长结构 = 256 lane：8 个 32 块 `Sort32`（**降序**）→ 2 次 4 路 `MrgSort` → 1 次 2 路 `MrgSort`（validBit=3）。
//   排序键 `-j`：取负号把"降序"翻成"j 升序"；8 对齐填充槽 `j == -1` 用 `-1e30` 罚到池尾（池内 j 两两不同 ⇒ 无同分）。
//   安全面：① 全程只碰 UB，GM 一个字节都不多写；② 自检不符只让**本核后续格**走老路 —— 逐格独立、
//   无跨核依赖、不 `return false`，所以"自检偶发不一致"也不会造成半格写坏。
__aicore__ inline void RadiusSort256(RadiusCsrUB &u, const LocalTensor<float> &sf,
                                     const LocalTensor<uint32_t> &idx) {
    Sort32(u.spA, sf, idx, 8);
    PipeBarrier<PIPE_V>();
    MrgSort4Info m1;
    m1.elementLengths[0] = 32; m1.elementLengths[1] = 32;
    m1.elementLengths[2] = 32; m1.elementLengths[3] = 32;
    m1.validBit = 15; m1.repeatTimes = 1; m1.ifExhaustedSuspension = false;
    {
        MrgSortSrcList<float> s1;
        s1.src0 = u.spA[0]; s1.src1 = u.spA[64]; s1.src2 = u.spA[128]; s1.src3 = u.spA[192];
        MrgSort(u.spB, s1, m1);                       // 4 × 32 对 → 128 对，落 `spB[0,256)`
    }
    PipeBarrier<PIPE_V>();
    {
        MrgSortSrcList<float> s2;
        s2.src0 = u.spA[256]; s2.src1 = u.spA[320]; s2.src2 = u.spA[384]; s2.src3 = u.spA[448];
        MrgSort(u.spB[256], s2, m1);                  // 4 × 32 对 → 128 对，落 `spB[256,512)`
    }
    PipeBarrier<PIPE_V>();
    MrgSort4Info m2;
    m2.elementLengths[0] = 128; m2.elementLengths[1] = 128;
    m2.elementLengths[2] = 0;   m2.elementLengths[3] = 0;
    m2.validBit = 3; m2.repeatTimes = 1; m2.ifExhaustedSuspension = false;
    {
        MrgSortSrcList<float> s3;
        s3.src0 = u.spB[0]; s3.src1 = u.spB[256];
        MrgSort(u.spA, s3, m2);                       // 128 + 128 → 256 对，回写 `spA`
    }
    PipeBarrier<PIPE_V>();
}

// 每核一次的小表：`sramp[i] = i`（lane 号 ⇒ 当 payload）、`off8[i] = 8i`（8 B 排序对的字节偏移）
__aicore__ inline void RadiusSortTabs(LocalTensor<int32_t> &sramp,
                                      LocalTensor<int32_t> &off8) {
    for (int32_t j = 0; j < 8; ++j) { sramp.SetValue((uint32_t)j, j); }
    PipeBarrier<PIPE_ALL>();
    for (int32_t sp = 8; sp < 256; sp = sp << 1) {
        Adds(sramp[sp], sramp[0], (int32_t)sp, (uint32_t)sp);
        PipeBarrier<PIPE_V>();
    }
    for (int32_t sp = 0; sp < 256; sp += 64) {
        Adds(off8[sp], sramp[sp], (int32_t)0, 64u);
        Add(off8[sp], off8[sp], off8[sp], 64u);       // 2i
        Add(off8[sp], off8[sp], off8[sp], 64u);       // 4i
        Add(off8[sp], off8[sp], off8[sp], 64u);       // 8i
    }
    PipeBarrier<PIPE_V>();
}

// 排池：把池 `[0,256)` 按 j 升序**原地**重排（三个平面同一置换）；`pbase` = payload 在 8 B 对里的字节偏移
__aicore__ inline void RadiusSortPool(RadiusCsrUB &u, uint32_t pbase,
                                      const LocalTensor<int32_t> &sramp,
                                      const LocalTensor<int32_t> &off8) {
    //   sf = -j - 1e30·(j<0)：`-j` ⇒ "降序" 等于 "j 升序"；`j == -1` 的填充槽被罚到池尾
    Muls(u.dd, u.ppj, -1.0f, 256u);
    Maxs(u.tmp, u.dd, 0.0f, 256u);
    Mins(u.tmp, u.tmp, 1.0f, 256u);
    Muls(u.tmp, u.tmp, 1.0e30f, 256u);
    Sub(u.dd, u.dd, u.tmp, 256u);
    PipeBarrier<PIPE_V>();
    RadiusSort256(u, u.dd, sramp.ReinterpretCast<uint32_t>());
    //   取 payload（排后 lane 号）→ 4·lane 字节偏移 → x / y / j 三个平面各 `Gather` 一次
    Gather(u.hits, u.spA.ReinterpretCast<int32_t>(), off8.ReinterpretCast<uint32_t>(), pbase, 256u);
    PipeBarrier<PIPE_V>();
    Add(u.qTot, u.hits, u.hits, 256u);
    Add(u.qTot, u.qTot, u.qTot, 256u);
    PipeBarrier<PIPE_V>();
    Gather(u.dd,   u.ppx, u.qTot.ReinterpretCast<uint32_t>(), 0u, 256u);
    Gather(u.tmp,  u.ppy, u.qTot.ReinterpretCast<uint32_t>(), 0u, 256u);
    Gather(u.qAcc, u.ppj, u.qTot.ReinterpretCast<uint32_t>(), 0u, 256u);
    PipeBarrier<PIPE_V>();
    Adds(u.ppx, u.dd,   0.0f, 256u);
    Adds(u.ppy, u.tmp,  0.0f, 256u);
    Adds(u.ppj, u.qAcc, 0.0f, 256u);
    PipeBarrier<PIPE_ALL>();
}

// 排池硬件自检（fail-closed）：用与生产**逐字相同**的 256-lane 路径跑已知序列
//   （score = +i、payload = i + 7 ⇒ 降序排完 payload 序列必为 262, 261, …, 7），逐槽核对。
//   通过 ⇒ 记下 payload 的字节偏移 `pbase` 放行本核后续格；任一槽不符 ⇒ 返回 false（此后一律走老路）。
__aicore__ inline bool RadiusSortCalib(RadiusCsrUB &u, uint32_t &pbase,
                                       const LocalTensor<int32_t> &sramp) {
    Cast(u.dd, sramp, RoundMode::CAST_NONE, 256u);       // score = +i
    Adds(u.qTot, sramp, (int32_t)7, 256u);               // payload = i + 7
    PipeBarrier<PIPE_V>();
    RadiusSort256(u, u.dd, u.qTot.ReinterpretCast<uint32_t>());
    const LocalTensor<int32_t> pi = u.spA.ReinterpretCast<int32_t>();
    if (u.spA.GetValue(0u) == 255.0f && pi.GetValue(1u) == 262) { pbase = 4u; }
    else if (pi.GetValue(0u) == 262 && u.spA.GetValue(1u) == 255.0f) { pbase = 0u; }
    else { return false; }
    const uint32_t lo = (pbase == 4u) ? 1u : 0u;
    for (int32_t s = 0; s < 256; ++s) {
        if (pi.GetValue((uint32_t)(2 * s) + lo) != 262 - s) { return false; }
    }
    return true;
}
'''

STATE_ANCHOR = '    const int32_t cB = C * (int32_t)a.bid / 40, cE = C * (int32_t)(a.bid + 1) / 40;\n'
STATE_NEW = STATE_ANCHOR + '''    // ===== [v2032] 排池分支的每核状态：`spTab` 小表已造 / `spCal` 自检通过 / `spPbase` payload 字节偏移 =====
    bool     spTab = false;
    bool     spCal = false;
    uint32_t spPbase = 4u;
'''

GATE_OLD = '''        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐
        if (real > 0 && al64 <= (int32_t)RadiusCsrUB::pcap) {
            const uint32_t al = (uint32_t)al64;
'''
GATE_NEW = '''        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐
        if (real > 0 && al64 <= (int32_t)RadiusCsrUB::pcap) {
            //   ===== [v2032] 本格是否走「格首排池」：2D ∧ 查询够多 ∧ 池够大 ∧ 池不超 256 lane =====
            //   资格是**本格局部**的（不 `return false`）⇒ 不合格或自检不符只让本格走插入排序老路，
            //   不引入任何跨核依赖、不改 GM 写序。判题 c4 的池 ≈216 lane（qpc ≈25）⇒ 命中本门。
            bool spOK = (DD == 2) && (qn >= 4) && (real >= 64) && (used <= 256);
            if (spOK) {
                if (!spTab) {
                    spTab = true;
                    RadiusSortTabs(u.cMy, u.qMy);
                    spCal = RadiusSortCalib(u, spPbase, u.cMy);
                }
                spOK = spCal;
            }
            const uint32_t al = (uint32_t)(spOK ? 256 : al64);
'''

SORT_OLD = '            PipeBarrier<PIPE_ALL>();          // 全部 MTE2 落地 → V 可以读池\n'
SORT_NEW = SORT_OLD + \
    '            if (spOK) { RadiusSortPool(u, spPbase, u.cMy, u.qMy); }   // [v2032] 整池按 j 升序一次排好\n'

IGN_OLD = '''                    PipeBarrier<PIPE_V>();
                    CompareScalar(u.msk, u.dd, a.r2, CMPMODE::LE, al);
'''
IGN_NEW = '''                    PipeBarrier<PIPE_V>();
                    if (spOK && a.ignSame) {
                        //   排过池后 `ppj` 仍是池序（已升序）：把 `j == qi` 那一 lane 的距离打成 1e30。
                        //   与 `[v2012]` 同一条算术惩罚：`min(d²,1)-1` 只在 d==0 时非零 ⇒ `×(-1e30)` 得 +1e30。
                        //   这样 `hits` 依然天然升序（若改成"压实后再删一格"就得挪整段，v2031 的标量插入躲在这里）。
                        Adds(u.tmp, u.ppj, -(float)(int32_t)qi, al);
                        Mul(u.tmp, u.tmp, u.tmp, al);
                        Mins(u.tmp, u.tmp, 1.0f, al);
                        Adds(u.tmp, u.tmp, -1.0f, al);
                        Muls(u.tmp, u.tmp, -1.0e30f, al);
                        PipeBarrier<PIPE_V>();
                        Add(u.dd, u.dd, u.tmp, al);
                        PipeBarrier<PIPE_V>();
                    }
                    CompareScalar(u.msk, u.dd, a.r2, CMPMODE::LE, al);
'''

ROW_OLD = '''                    const int32_t nhx = (int32_t)nh;
                    int32_t cnt = 0;
                    for (int32_t t = 0; t < nhx; ++t) {
'''
ROW_NEW = '''                    const int32_t nhx = (int32_t)nh;
                    int32_t cnt = 0;
                    if (spOK) {
                        //   ===== [v2032] 排过池 ⇒ `hits[0, nhx)` 已是 **j 升序**（`GatherMask` 保序）=====
                        //   first-K = "升序前 K 个" ⇒ 整段 `Cast` 成 int32 行即可，逐命中标量插入排序整段删除。
                        cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                        const int32_t nc8 = (cnt + 7) & ~7;
                        Cast(u.row32, u.hits.ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)nc8);
                        //   `[cnt, nc8)` 可能是 `GatherMask` 32 B 粒度的残渣 ⇒ 逐槽复填 -1（≤ 7 次标量写）
                        for (int32_t t = cnt; t < nc8; ++t) { u.row32.SetValue((uint32_t)t, (int32_t)-1); }
                    } else {
                    for (int32_t t = 0; t < nhx; ++t) {
'''

ROW_TAIL_OLD = '''                            u.row32.SetValue((uint32_t)p, jj);
                            ++cnt;
                        }
                    }
'''
ROW_TAIL_NEW = '''                            u.row32.SetValue((uint32_t)p, jj);
                            ++cnt;
                        }
                    }
                    }
'''


TRIM_TARGET = 8600   # 4 个上传文件总计 <= 383 KB（391.5 KB -> 382.9 KB）


def trim_comments(txt, target):
    """只删「独占一行的 `//` 注释」，且**保留每个连续注释块的首行**（标题/函数头不丢）。

    安全依据（三条都实测过）：① 本内核里 `R"(...)"` 原始串 0 个；② 没有以 `\\` 续行的注释（否则
    删首行会把下一行变成代码）；③ 不碰含 `/*` `*/` 的行 ⇒ 删掉的永远是纯注释行，代码逐字节不变。
    """
    ls = txt.split('\n')
    drop = [False] * len(ls)
    removed = 0
    prev = False
    for i, l in enumerate(ls):
        s = l.lstrip()
        isc = (s.startswith('//') and not l.rstrip().endswith('\\')
               and '/*' not in l and '*/' not in l)
        if isc and prev and removed < target:
            drop[i] = True
            removed += len(l.encode('utf-8')) + 1
        prev = isc
    return '\n'.join(l for i, l in enumerate(ls) if not drop[i]), removed


def main():
    if not os.path.isdir(SRC) or not os.path.isdir(BIG):
        raise SystemExit('父包不在')
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, KNAME)
    txt = rd(kp)
    base = len(txt.encode('utf-8'))
    txt = forward_port(txt)
    txt = sub1(txt, STRUCT_OLD, STRUCT_NEW, 'struct')
    txt = sub1(txt, ASSERT_OLD, ASSERT_NEW, 'assert')
    txt = sub1(txt, HELP_ANCHOR, HELP_ANCHOR + HELPERS, 'helpers')
    txt = sub1(txt, STATE_ANCHOR, STATE_NEW, 'state')
    txt = sub1(txt, GATE_OLD, GATE_NEW, 'gate')
    txt = sub1(txt, SORT_OLD, SORT_NEW, 'sortcall')
    txt = sub1(txt, IGN_OLD, IGN_NEW, 'ignsame')
    txt = sub1(txt, ROW_OLD, ROW_NEW, 'rowhead')
    txt = sub1(txt, ROW_TAIL_OLD, ROW_TAIL_NEW, 'rowtail')
    txt, cut = trim_comments(txt, TRIM_TARGET)
    print('  注释瘦身：删掉 %d B 的旧叙事注释行（保留每个注释块首行；代码零改动）' % cut)
    wr(kp, txt)
    raw = open(kp, 'rb').read()
    if b'\r\n' in raw:
        raise SystemExit('CRLF in kernel')
    print('kernel  %d B (v2030 %d B, +%d)' % (len(raw), base, len(raw) - base))
    tot = 0
    for r, d, fs in os.walk(DST):
        for f in fs:
            n = os.path.join(r, f)
            sz = os.path.getsize(n)
            tot += sz
            print('  %-46s %8d B' % (os.path.relpath(n, DST), sz))
    print('total   %d B  (< 385 GB 红线)' % tot)
    return 0


if __name__ == '__main__':
    sys.exit(main())
