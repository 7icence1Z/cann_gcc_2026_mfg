# -*- coding: utf-8 -*-
"""生成 v273-v202-lineowner（v3：修掉用户从完整 kernel 入口复现的两个问题）。

用户 19:0x 实测复现的两个缺陷（v1/v2 都有）：
  A. 切点按 out 的**相对**偏移切 64 B，忽略基址低位 ⇒ 基址偏 8 B 时 39 条行被两核写。
  B. 两行接缝核把 row0 尾段与 row1 头段并成 [min,max) 单一查询区间 ⇒ 该核扫全部查询
     （M=75,K=32,39 块：旧包每核 ≤2 条，v1 这一核扫了 75 条）。

v3 设计（两处都改，且不引入"每核扫两遍"的新浪费）：
  1. 读真实基址低 6 位 off；行相位 ph = ((64-off)&63)>>3，即全局槽号 g ≡ ph (mod 8) 处是行首；
  2. 两条行**各自**按查询数均分，再把切点上取整吸附到本行行首（row1 相位 ph-(e&7)）；
     ⇒ 行内每条缓存行完整落在某一个核里；
  3. 唯一跨行的那条行（含 row0 尾段 + row1 头段）整条归**最后一个核**（它本来就有 row0 尾段），
     于是接缝行也只有一个写核 ⇒ 无需任何跨核同步/二次写；
  4. 查询区间 = 两行槽段各自的查询区间的并（两者只差 ≤7 槽）⇒ 每核 1 段，最后一个核多 1 段
     （只覆盖 row1 头段，≤2 条查询）；
  5. 快路保留：off==0 且 k%8==0 时旧分法本来就一行一写核 ⇒ 查询区间与写范围逐位沿用 v202，
     连写守卫都不开。
"""
import re

P = r'ops\radius\v273-v202-lineowner\op_kernel\radius.cpp'
raw = open(P, 'rb').read()
assert b'\r\n' not in raw, 'CRLF 进去了'
text = raw.decode('utf-8')


def sub1(old, new, what):
    global text
    n = text.count(old)
    assert n == 1, '%s: 命中 %d 次（应为 1）' % (what, n)
    text = text.replace(old, new)
    print('  ok  %s' % what)


# ---------- 0. 文件头 ----------
hdr = '''// ===== [v273] 多核输出归属：按**绝对** 64 B 缓存行分配（相对 v202 只改"谁写哪些槽"）=====
//   机制：AscendC 标量 GM 写不保证跨核合并，两个核写同一条 64 B 缓存行的不同地址
//   会互相覆盖（华为 CANN 缓存说明）。v202 按"查询数"均分，当 K 不是 8 的倍数时，
//   相邻核的接缝必然落在一条行中间 ⇒ 丢写 ⇒ 槽位停在预填 0。
//   这正好解释 v255 哨兵读出的"golden row0 != i 的 15% 死槽"：参考器 69 格里 row0
//   只有 i 和 -1 两种取值，没有任何一格能造出"既不是 i、也不是 -1"的槽。
//
//   两处必须当心（用户 19:0x 从完整 kernel 入口实测复现，v1 全中）：
//   ① 基址低位：GM 分配不保证 64 B 对齐。按 out 的**相对**偏移切 64 B，在基址偏 8 B 时
//      切点全部落在行中间（M=40,K=4,40 块：对齐 0 条共享、偏 8 B 39 条）。
//      现在读真实基址低 6 位，把切点吸附到**绝对**行首。
//   ② 两行接缝：row0 尾段与 row1 头段在全局槽空间里相距近 2E，绝不能并成
//      [min, max) 一个查询区间 —— 那等于让这一个核把全部查询扫一遍
//      （M=75,K=32,39 块：旧包每核 ≤2 条查询，并成一区间时这一核扫了 75 条）。
//      现在唯一跨行的那条行整条归最后一个核，其余核只扫自己那一段。
//
//   快路保留：基址对齐且 K % 8 == 0 时，旧分法本来就让每条缓存行只有一个写核
//      ⇒ 查询区间与写范围逐位沿用 v202，连写守卫都不开。
//
//   不变：host / tiling / FP16 解码 / 距离计算 / 窗口 / 剔除 / first-K / (-1,-1) 填充。
//   ⇒ 输出应与 v202 逐位相同，差别只在"每条缓存行只有一个写核"。
'''
text = hdr + text

# ---------- 1. RadiusPut ----------
anchor = '// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。'
putfn = '''// [v273] 按本核拥有的两行槽区间落写：row0 只写 [a0,b0)，row1 只写 [a1,b1)。
//   默认参数 = 全放行 ⇒ 旧的单参调用（本地 hostsim / 快路）行为不变。
__aicore__ inline void RadiusPut(__gm__ int64_t *o0, __gm__ int64_t *o1, int64_t s,
                                 int64_t vi, int64_t vj,
                                 int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (s >= a0 && s < b0) { o0[s] = vi; }
    if (s >= a1 && s < b1) { o1[s] = vj; }
}

// [v273] 一段输出归属：查询区间 [q0,q1) + 两行各自的槽区间
struct RadiusSeg {
    int64_t q0;
    int64_t q1;
    int64_t a0;
    int64_t b0;
    int64_t a1;
    int64_t b1;
};

'''
sub1(anchor, putfn + anchor, '插入 RadiusPut / RadiusSeg')

# ---------- 2. RadiusScanQuery 签名 ----------
sub1('''                                       float r, float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {''',
     '''                                       float r, float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1,
                                       int64_t a0 = 0, int64_t b0 = 0x7FFFFFFFFFFFFFFFLL,
                                       int64_t a1 = 0, int64_t b1 = 0x7FFFFFFFFFFFFFFFLL) {''',
     'RadiusScanQuery 签名带槽界')

# ---------- 3. 6 处写点 ----------
lines = text.split('\n')
out = []
i = 0
hit = 0
fill = 0
while i < len(lines):
    ln = lines[i]
    m = re.match(r'^(\s*)o0\[slot \+ cnt\] = i;$', ln)
    if m:
        ind = m.group(1)
        m2 = re.match(r'^\s*o1\[slot \+ cnt\] = j(?: \+ (\d+))?;$', lines[i + 1])
        assert m2, '第 %d 行后不是预期 o1 写点' % (i + 1)
        tail = (' + ' + m2.group(1)) if m2.group(1) is not None else ''
        out.append('%sRadiusPut(o0, o1, slot + cnt, i, j%s, a0, b0, a1, b1);' % (ind, tail))
        hit += 1
        i += 2
        continue
    m = re.match(r'^(\s*)o0\[slot \+ c\] = -1;$', ln)
    if m:
        ind = m.group(1)
        assert re.match(r'^\s*o1\[slot \+ c\] = -1;$', lines[i + 1])
        out.append('%sRadiusPut(o0, o1, slot + c, -1, -1, a0, b0, a1, b1);' % ind)
        fill += 1
        i += 2
        continue
    out.append(ln)
    i += 1
text = '\n'.join(out)
assert hit == 5 and fill == 1, '写点数不对 %d/%d' % (hit, fill)
print('  ok  写点改写：命中 %d + 填充 %d' % (hit, fill))

# ---------- 4. RadiusRunRange 改成显式查询区间 ----------
sub1('''template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    int64_t b = 0;''',
     '''template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    int64_t b = 0;''',
     'RadiusRunRange 改显式查询区间')
sub1('            if (a.py[mid] <= a.q0) {', '            if (a.py[mid] <= qs0) {', '二分改用 qs0')
sub1('    for (int64_t i = a.q0; i < a.q1; ++i) {',
     '    for (int64_t i = qs0; i < qs1; ++i) {', '循环改用 qs0/qs1')
sub1('RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1);',
     'RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,\n'
     '                                  a0, b0, a1, b1);',
     'ScanQuery 转发槽界')

# ---------- 5. 单参重载 + 两段调度器 ----------
tailfn = '''
// [v273] 兼容旧的单参调用（本地 hostsim）：放开全部写守卫、用 a.q0/a.q1
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
    RadiusRunRange<DD, FP16>(a, a.q0, a.q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL);
}

// [v273] 最多两段：第 2 段只给最后一个核（row1 头段，≤2 条查询）。
//   绝不能把两段并成 [min,max) —— 那会让这个核扫全部查询。
template <int DD, bool FP16>
__aicore__ inline void RadiusRunSegs(const RadiusCoreArgs &a,
                                     const RadiusSeg &s0, const RadiusSeg &s1) {
    if (s0.q0 < s0.q1) {
        RadiusRunRange<DD, FP16>(a, s0.q0, s0.q1, s0.a0, s0.b0, s0.a1, s0.b1);
    }
    if (s1.q0 < s1.q1) {
        RadiusRunRange<DD, FP16>(a, s1.q0, s1.q1, s1.a0, s1.b0, s1.a1, s1.b1);
    }
}

'''
sub1('// ======== [CORE-END] ========', tailfn + '// ======== [CORE-END] ========', '插入重载与两段调度')

# ---------- 6. Process 分核 ----------
old_part = '''    // 查询是唯一的并行轴：按查询数均分，定槽位写各自区间，跨核零通信
    args_.q0 = m * bid / bn;
    args_.q1 = m * (bid + 1) / bn;
    if (args_.q0 >= args_.q1) {
        return;
    }'''
new_part = '''    // ---- [v273] 并行轴：按**绝对** 64 B 缓存行分配输出 ----
    const int64_t kk = static_cast<int64_t>(td_.k);
    const int64_t e = m * kk;                        // 每行槽数
    // 基址真实低位：GM 分配不保证 64 B 对齐。按相对偏移切 64 B，基址偏 8 B 时切点
    //   会全部落在行中间（实测 M=40,K=4,40 块：对齐 0 条共享、偏 8 B 39 条）
    const int64_t off = static_cast<int64_t>(reinterpret_cast<uint64_t>(args_.o0) & 63u);

    RadiusSeg s0;
    RadiusSeg s1;
    s0.q0 = 0; s0.q1 = 0; s0.a0 = 0; s0.b0 = 0; s0.a1 = 0; s0.b1 = 0;
    s1.q0 = 0; s1.q1 = 0; s1.a0 = 0; s1.b0 = 0; s1.a1 = 0; s1.b1 = 0;

    if (off == 0 && (kk & 7) == 0) {
        // ---- 快路：旧分法本来就让每条缓存行只有一个写核 ----
        //   row0 切点 8*q*k、row1 切点 8E+8*q*k，k%8==0 时都是 64 的倍数
        //   ⇒ 查询区间与写范围逐位沿用 v202，连写守卫都不开
        const int64_t q0 = m * bid / bn;
        const int64_t q1 = m * (bid + 1) / bn;
        if (q0 >= q1) {
            return;
        }
        s0.q0 = q0;
        s0.q1 = q1;
        s0.a0 = 0;
        s0.b0 = e;
        s0.a1 = 0;
        s0.b1 = e;
        args_.q0 = q0;
        args_.q1 = q1;
    } else {
        // ---- 慢路：两条行各自吸附到**绝对**缓存行行首 ----
        //   slot(row r, s) 的绝对字节 = off + 8*(r*e + s)，行首处 (off + 8g) % 64 == 0
        //   ⇒ 全局槽号 g ≡ ph (mod 8)，ph = ((64-off) & 63) >> 3；上取整 = s + ((ph-s)&7)
        const int64_t ph0 = ((64 - off) & 63) >> 3;
        const int64_t ph1 = (ph0 - (e & 7)) & 7;      // row1 相位（差 e 个槽）
        const int64_t qs0 = m * bid / bn;
        const int64_t qs1 = m * (bid + 1) / bn;

        int64_t lo0;
        int64_t hi0;
        int64_t lo1;
        int64_t hi1;

        // ---- row0：[lo0, hi0) ----
        if (bid == 0) {
            lo0 = 0;
        } else {
            lo0 = qs0 * kk + ((ph0 - qs0 * kk) & 7);
            if (lo0 > e) { lo0 = e; }
        }
        hi0 = qs1 * kk + ((ph0 - qs1 * kk) & 7);
        if (hi0 > e) { hi0 = e; }
        if (bid == bn - 1) { hi0 = e; }

        // ---- row1：[lo1, hi1)；头段 [0, ph1) 归最后一个核（与 row0 尾段同属一条行）----
        if (bid == 0) {
            lo1 = (ph1 < e) ? ph1 : e;                // 头段起点；不足一行时 = e
        } else {
            lo1 = qs0 * kk + ((ph1 - qs0 * kk) & 7);
            if (lo1 > e) { lo1 = e; }
        }
        hi1 = qs1 * kk + ((ph1 - qs1 * kk) & 7);
        if (hi1 > e) { hi1 = e; }
        if (bid == bn - 1) { hi1 = e; }

        if (lo0 > hi0) { lo0 = hi0; }
        if (lo1 > hi1) { lo1 = hi1; }
        // 注意：这里**不能**因为"两段都空"就 return —— 最后一个核即使主段为空，
        //   也还欠着接缝行的 row1 头段（张量不足一行时整条 row1 都是头段）。

        // 一段查询区间覆盖两行槽段（两者只差 ≤7 槽 ⇒ 并起来只多 ≤2 条查询）
        int64_t qa0 = 0x7FFFFFFFFFFFFFFFLL;
        int64_t qa1 = 0;
        if (lo0 < hi0) {
            qa0 = lo0 / kk;
            qa1 = (hi0 + kk - 1) / kk;
        }
        if (lo1 < hi1) {
            const int64_t t0 = lo1 / kk;
            const int64_t t1 = (hi1 + kk - 1) / kk;
            if (t0 < qa0) { qa0 = t0; }
            if (t1 > qa1) { qa1 = t1; }
        }
        if (qa0 < 0) { qa0 = 0; }
        if (qa1 > m) { qa1 = m; }
        if (qa0 < qa1) {
            s0.q0 = qa0;
            s0.q1 = qa1;
            s0.a0 = lo0;
            s0.b0 = hi0;
            s0.a1 = lo1;
            s0.b1 = hi1;
            args_.q0 = qa0;
            args_.q1 = qa1;
        }

        // ---- 接缝行：row0 的尾段与 row1 的头段落在同一条缓存行 ----
        //   整条行都归最后一个核，否则这一行会被两个核写。第 2 段只覆盖 row1 头段，
        //   ≤2 条查询，且绝不与第 1 段合并（合并就会扫全部查询）。
        // 接缝行的 row0 尾段属于"覆盖 e-1 的那个核"。它不一定是最后一个核：
        //   末核的 lo0 可能被吸附到 e 而整段为空（实测 M=40,K=4,bn=40、基址偏 40 B 就是这样）。
        if (ph1 > 0 && hi0 == e && lo0 < hi0) {
            s1.a0 = 0;
            s1.b0 = 0;                                // row0 不写
            s1.a1 = 0;
            s1.b1 = (ph1 < e) ? ph1 : e;              // 张量不足一行时头段就是整条 row1
            s1.q0 = 0;
            s1.q1 = (s1.b1 + kk - 1) / kk;
            if (s1.q1 > m) { s1.q1 = m; }
        }
        if (s0.q0 >= s0.q1 && s1.q0 >= s1.q1) {
            return;                                   // 两段都空：本核不写任何槽
        }
    }'''
sub1(old_part, new_part, 'Process 改按绝对行首吸附 + 接缝行归末核')

# ---------- 7. 4 个分发调用 ----------
for dd, fp16 in ((3, 'true'), (2, 'true'), (3, 'false'), (2, 'false')):
    sub1('RadiusRunRange<%d, %s>(args_);' % (dd, fp16),
         'RadiusRunSegs<%d, %s>(args_, s0, s1);' % (dd, fp16),
         '分发 %d/%s' % (dd, fp16))

assert '\r\n' not in text
open(P, 'wb').write(text.encode('utf-8'))
print('\n写回 %s：%d 行、%d B' % (P, text.count('\n') + 1, len(text.encode('utf-8'))))
