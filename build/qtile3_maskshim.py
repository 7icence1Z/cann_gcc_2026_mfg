#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""qtile3_maskshim.py —— query-tile 掩码布局的**纯 Python 语义模型**（只证语义布局）。

靶子：radius 的 query-tile 形态
    每遍 QT=16 条查询 x BLK=256 个候选 = 4096 lane
    -> CompareScalar 出 4096 位掩码
    -> 按查询切 32 B，带跨步拷进每条查询自己的位图 acc[q]
    -> 扫完后每条查询用 GatherMask 对自己的 C 位位图压实取前 k

本文件**不读 kernel、不编译 C++、不发判题、不改任何既有文件**；模型逐字改写自
`build/research/2dtile/shim2dt.h`（CompareScalar 的 `w32[i>>5] |= 1u << ShimMaskBit(i)`、
GatherMask 的"按原序压实"、DataCopyPad 的 blockLen/srcStride/dstStride 口径），
单位口径引用 `build/research/cann-api/API_CHEATSHEET.md` §2.1（按"调用"分，不按"结构体"分）。

四件事，每件都用断言把"预期布局"钉死，并配负控制（猜错时模型必须变红）：
  T1 CompareScalar(4096) 的位序：lane i -> byte i//8, bit i%8，32 位字内 LSB-first、字序随 lane 递增
  T2 按查询切 32 B：lane [q*256,(q+1)*256) <=> 掩码字节 [q*32,(q+1)*32)，连续且 32 B 对齐
  T3 带跨步 DataCopy：16x32 B 的 q -> acc[q] 映射，以及单位陷阱（字节 gap vs 32 B 块 gap）
  T4 GatherMask(一条查询自己的 C 位位图)：输出 = 按候选次序的前 C 个置位 id，天然保住 first-K 扫描序
  T5 端到端 4 遍 x 16 查询，与标量扫描序 oracle 逐条对拍（T1..T4 的联合验证）
  T6 布局总表

所有结论都是【本地语义】，没有一条是性能或真机读数。
运行：python -X utf8 -B build\\qtile3_maskshim.py
"""

import random

NCHECK = 0


def check(cond, tag, detail=""):
    """唯一判定入口：不成立立刻炸，并把 tag 打出来。"""
    global NCHECK
    NCHECK += 1
    if not cond:
        print(f"[FAIL] {tag}  {detail}")
        raise SystemExit(2)
    print(f"[PASS] {tag}" + (f"   {detail}" if detail else ""))


def check_all(conds, tag, detail=""):
    """把一组逐项条件聚合成一行判定（避免刷屏），失败时报出前几个坏下标。"""
    global NCHECK
    NCHECK += 1
    bad = [i for i, c in enumerate(conds) if not c]
    if bad:
        print(f"[FAIL] {tag}  first_bad={bad[:6]} / {len(bad)} bad  {detail}")
        raise SystemExit(2)
    print(f"[PASS] {tag}" + (f"   {detail}" if detail else ""))


def _dw(s):
    """控制台显示宽度：CJK 记 2 列，其余 1 列（只为了让表对齐，不影响判定）。"""
    return sum(2 if ord(c) > 0x2E7F else 1 for c in str(s))


def _pad(s, w, align="<"):
    s = str(s)
    gap = max(0, w - _dw(s))
    return s + " " * gap if align == "<" else " " * gap + s


def table(headers, rows, aligns=None):
    """按显示宽度对齐的 ASCII 表（CJK 不会把边框撑歪）。"""
    aligns = aligns or ["<"] * len(headers)
    cols = len(headers)
    w = [max(_dw(headers[i]), max((_dw(r[i]) for r in rows), default=0)) for i in range(cols)]
    line = "+" + "+".join("-" * (x + 2) for x in w) + "+"
    print(line)
    print("| " + " | ".join(_pad(headers[i], w[i], aligns[i]) for i in range(cols)) + " |")
    print(line)
    for r in rows:
        print("| " + " | ".join(_pad(r[i], w[i], aligns[i]) for i in range(cols)) + " |")
    print(line)


# =====================================================================
# §0 模型（逐字对齐 shim2dt.h 的语义）
# =====================================================================
CMP = {
    "LT": lambda a, b: a < b,
    "LE": lambda a, b: a <= b,
    "GT": lambda a, b: a > b,
    "GE": lambda a, b: a >= b,
    "EQ": lambda a, b: a == b,
    "NE": lambda a, b: a != b,
}


def compare_scalar_mask(vals, scalar, mode="LE", cal_count=None, order="LSB"):
    """shim2dt.h:337-357 的逐字模型。

    真机口径（桩同形）：掩码是 uint32 字数组，第 i 个 lane 落在
        w = i>>5,  bit = (i&31) [LSB]  或  31-(i&31) [MSB]
    字再按小端存进 byte 缓冲（uint8_t 视图），于是 LSB 下
        byte = 4w + bit//8 = i//8,  bit-in-byte = i%8
    —— "byte i//8 / bit i%8" 不是凭空假设，是"字内 LSB-first + 小端存字"两件事的合成。
    """
    n = len(vals) if cal_count is None else cal_count
    nwords = (n + 31) // 32
    words = [0] * nwords
    f = CMP[mode]
    for i in range(n):
        if f(vals[i], scalar):
            p = (i & 31) if order == "LSB" else 31 - (i & 31)
            words[i >> 5] |= (1 << p)
    buf = bytearray(nwords * 4)
    for w, v in enumerate(words):
        buf[4 * w:4 * w + 4] = v.to_bytes(4, "little")
    return bytes(buf), words


def mask_bit(buf, i, order="LSB"):
    w = int.from_bytes(buf[4 * (i >> 5):4 * (i >> 5) + 4], "little")
    p = (i & 31) if order == "LSB" else 31 - (i & 31)
    return (w >> p) & 1


def lane_pos(i):
    """预期布局：lane i -> (掩码字节, 字节内位)。"""
    return (i >> 3, i & 7)


def lane_byte_msb(i):
    """MSB-first 假设下 lane i 落到的**字节**下标（用于证明 32 B 边界与位序解耦）。"""
    w, k = i >> 5, i & 31
    return 4 * w + (31 - k) // 8


def bits_rev8(x):
    r = 0
    for b in range(8):
        r |= ((x >> b) & 1) << (7 - b)
    return r


def datacopy_ext_offsets(block_count, block_len, src_stride, dst_stride, dst_stride_unit):
    """DataCopyExtParams 语义（按"调用"分单位，API_CHEATSHEET §2.1）：

      blockLen  = 字节
      srcStride = 字节 gap        -> 块 b 源起点  = b*(blockLen + srcStride)
      dstStride = UB 侧为 32 B 块 -> 块 b 目的起点 = b*(blockLen + 32*dstStride)
                  （dst_stride_unit="byte" 时按字节 gap 建模，用于对照"字面值"读法）
    返回 [(src_off, dst_off), ...]，单位字节。
    """
    gap = dst_stride if dst_stride_unit == "byte" else 32 * dst_stride
    return [(b * (block_len + src_stride), b * (block_len + gap))
            for b in range(block_count)]


def datacopy_params_offsets(block_count, block_len_blocks, src_gap_blocks, dst_gap_blocks):
    """UB->UB `DataCopy(LocalTensor,LocalTensor,DataCopyParams)`（pinv_dsl_common.h:17 一手）：
    blockLen / srcGap / dstGap **三者都是 32 B DataBlock 数**。
    """
    step_src = (block_len_blocks + src_gap_blocks) * 32
    step_dst = (block_len_blocks + dst_gap_blocks) * 32
    return [(b * step_src, b * step_dst) for b in range(block_count)]


def gather_mask(src_ids, mask, cal_count):
    """shim2dt.h:385-400 的逐字模型：按掩码把 src 的命中元素**按原序**压进 dst。"""
    out = []
    for i in range(cal_count):
        if (mask[i >> 3] >> (i & 7)) & 1:
            out.append(src_ids[i])
    return out


def popcount_lanes(mask, lo, hi):
    return sum((mask[i >> 3] >> (i & 7)) & 1 for i in range(lo, hi))


# =====================================================================
# T1 CompareScalar 的位序（4096 lane）
# =====================================================================
print("=" * 78)
print("T1  CompareScalar(dstU8, srcF32, scalar, LE, 4096) 的 lane -> 掩码位映射")
print("=" * 78)

N = 4096
check(N % 64 == 0, "T1.0 calCount=4096 是 64 的倍数（官方注释要求 256 B = 64 fp32 对齐）")
check(N // 8 == 512, "T1.1 掩码长度 = 4096/8 = 512 B（= 128 个 uint32 字）")

# 四组覆盖性图案：byte 边界 / word 边界 / 字内最高位 / 互质散点
for pname, pred in (
    ("i%8==0", lambda i: i % 8 == 0),
    ("i%32==0", lambda i: i % 32 == 0),
    ("i%32==31", lambda i: i % 32 == 31),
    ("i%97==0", lambda i: i % 97 == 0),
):
    vals = [-1.0 if pred(i) else 1.0 for i in range(N)]
    buf, words = compare_scalar_mask(vals, 0.0, "LE", N, "LSB")
    exp = bytearray(512)
    for i in range(N):
        if pred(i):
            byte, bit = lane_pos(i)
            exp[byte] |= 1 << bit
    check(buf == bytes(exp), f"T1.2 [{pname}] 512 B 逐字节 == lane->(byte i//8, bit i%8)",
          f"置位数={sum(pred(i) for i in range(N))}")
    check(all(int.from_bytes(buf[4 * w:4 * w + 4], "little") == words[w]
              for w in range(128)),
          f"T1.3 [{pname}] uint8 视图 == uint32 字视图（小端存字）")
    check(all(((words[w] >> k) & 1) == (1 if pred(32 * w + k) else 0)
              for w in range(128) for k in range(32)),
          f"T1.4 [{pname}] 字 w 的 bit k <-> lane 32w+k（LSB-first 且字序随 lane 递增）")

print()
print("  关键 lane 的落点（单点掩码：全 4096 lane 只置一位）：")
lane_rows = []
lane_ok = []
for lane in (0, 1, 7, 8, 31, 32, 63, 64, 4095):
    vals = [1.0] * N
    vals[lane] = -1.0
    buf, _ = compare_scalar_mask(vals, 0.0, "LE", N, "LSB")
    ones = [(i >> 3, i & 7) for i in range(N) if (buf[i >> 3] >> (i & 7)) & 1]
    byte, bit = lane_pos(lane)
    lane_ok.append(ones == [(byte, bit)])
    lane_rows.append([lane, byte, bit, lane >> 5, lane & 31, f"0x{buf[byte]:02x}"])
check_all(lane_ok, "T1.5 每个关键 lane 的唯一置位都在 byte i//8 / bit i%8",
          f"lane={[r[0] for r in lane_rows]}")
table(["lane", "byte", "bit", "word", "字内位", "字节值"], lane_rows,
      ["r", "r", "r", "r", "r", "r"])

# 负控制：MSB-first 模型必须给出**不同**的掩码，且恰好等于"每个 32 位字整体位反转"
vals = [-1.0 if i % 3 == 0 else 1.0 for i in range(N)]
buf_lsb, _ = compare_scalar_mask(vals, 0.0, "LE", N, "LSB")
buf_msb, _ = compare_scalar_mask(vals, 0.0, "LE", N, "MSB")
rev = bytearray(512)
for w in range(128):
    four = buf_lsb[4 * w:4 * w + 4]
    rev[4 * w:4 * w + 4] = bytes(bits_rev8(x) for x in reversed(four))
check(buf_lsb != buf_msb, "T1.6 (负控制) MSB-first 模型给出的 512 B 与 LSB-first 不同")
check(bytes(rev) == buf_msb,
      "T1.7 (负控制) 二者恰好差一个 32 位字整体位反转（字节序反 + 字节内位反）",
      "⇒ 位序猜错是可检测的差异，不是不可观测的等价变换")

# =====================================================================
# T2 按查询切 32 B
# =====================================================================
print()
print("=" * 78)
print("T2  按查询切 32 B：lane [q*256,(q+1)*256) <=> 掩码字节 [q*32,(q+1)*32)")
print("=" * 78)

Q, BLK = 16, 256
check(Q * BLK == N, "T2.0 16 查询 x 256 候选 = 4096 lane，恰好铺满一个掩码")
spans = [(q * BLK // 8, (q + 1) * BLK // 8) for q in range(Q)]
check_all([b0 == q * 32 and b1 == (q + 1) * 32 for q, (b0, b1) in enumerate(spans)],
          "T2.1 q -> lane [q*256,(q+1)*256) / 掩码字节 [q*32,(q+1)*32)，长度恒 32 B",
          f"窗口 {spans}")
check_all([b0 % 32 == 0 for b0, _ in spans],
          "T2.2 16 条查询的段起点全部是 32 B 整数倍（32 B 写粒度）")
check(spans[0][0] == 0 and spans[-1][1] == 512, "T2.3 首段起 0、末段止 512，恰好铺满 512 B")
check(all(spans[q][1] == spans[q + 1][0] for q in range(Q - 1)),
      "T2.4 16 段首尾相接、互不重叠（是 [0,512) 的一个划分）")

# 不泄漏：每条查询的 32 B 里只含自己的 256 个 lane（LSB/MSB 都成立）
vals = []
for i in range(N):
    qq = i // BLK
    vals.append(-1.0 if ((i % BLK) % 16 == 0 and qq % 2 == 0) else 1.0)
buf_lsb, _ = compare_scalar_mask(vals, 0.0, "LE", N, "LSB")
buf_msb, _ = compare_scalar_mask(vals, 0.0, "LE", N, "MSB")
check_all((popcount_lanes(buf_lsb, q * BLK, (q + 1) * BLK) ==
           sum(1 for i in range(q * BLK, (q + 1) * BLK) if vals[i] <= 0.0)
           for q in range(Q)),
          "T2.5 每条查询的 32 B 段内命中数与 lane 区间一致（无跨查询泄漏）")
check(all(popcount_lanes(buf_msb, q * BLK, (q + 1) * BLK) ==
          popcount_lanes(buf_lsb, q * BLK, (q + 1) * BLK) for q in range(Q)),
      "T2.6 (负控制) MSB-first 下段内命中数不变 ⇒ 32 B 边界与位序无关",
      "位序只改段内次序，不改段归属")
check(all(min(lane_byte_msb(i) for i in range(q * BLK, (q + 1) * BLK)) == q * 32 and
          max(lane_byte_msb(i) for i in range(q * BLK, (q + 1) * BLK)) == q * 32 + 31
          for q in range(Q)),
      "T2.7 (负控制) MSB-first 的 lane -> 字节集合仍是同一个 32 B 窗口")

# 一般化：切 32 B 的充要条件是 BLK 为 256 的倍数
print()
print("  BLK 取值与“每查询切片”的 32 B 对齐（一般式：切片字节 = BLK/8，对齐 <=> BLK%256==0）")
blk_rows = []
for blk in (64, 128, 192, 256, 320, 512, 1024):
    sb = blk // 8
    ok = (sb % 32 == 0) and (blk % 256 == 0)
    note = "本方案选定" if blk == 256 else ("更宽，仍合法" if ok else "奇数号查询切片不对齐")
    blk_rows.append([blk, sb, "yes" if ok else "NO",
                     "合法" if ok else "不合法", note])
table(["BLK", "切片字节", "%32==0", "结论", "备注"], blk_rows,
      ["r", "r", "r", "r", "<"])
check(blk_rows[3][0] == 256 and blk_rows[3][1] == 32 and blk_rows[3][3] == "合法",
      "T2.8 BLK=256 -> 切片恰 32 B 且 32 B 对齐")
check(not ((128 // 8) % 32 == 0), "T2.9 (负控制) BLK=128 -> 切片 16 B，奇数号查询起点非 32 B 对齐")

# =====================================================================
# T3 带跨步 DataCopy 追掩码
# =====================================================================
print()
print("=" * 78)
print("T3  带跨步 DataCopy：16 段 32 B（src 连续 512 B）-> acc[q] + b*32")
print("=" * 78)

P = 4                     # 4 遍，每遍 256 候选 => C = 1024 位
C = P * BLK
ACC_STRIDE = 160          # 每条查询位图的行距（>= C/8 = 128 B，且 %32==0）
check(ACC_STRIDE % 32 == 0, f"T3.0 ACC_STRIDE={ACC_STRIDE} 是 32 B 整数倍")
check((ACC_STRIDE - 32) % 32 == 0,
      f"T3.1 ACC_STRIDE-32={ACC_STRIDE - 32} 也是 32 B 整数倍",
      "（blockLen=32、gap 必须同为 32 B 倍数：32 B 硬规则）")
check(ACC_STRIDE >= C // 8, f"T3.2 行距 {ACC_STRIDE} B 装得下 C={C} 位（{C // 8} B）")

seg = 32
src = bytes((q * 7 + j) & 0xFF for q in range(Q) for j in range(seg))  # 16x32 B 连续

# 3a 字面形态：dstStride=ACC_STRIDE-32，按"字节 gap"读
plan_b = datacopy_ext_offsets(Q, seg, 0, ACC_STRIDE - 32, "byte")
check_all([s == q * seg for q, (s, _) in enumerate(plan_b)],
          "T3.3 srcStride=0 -> 源块起点 0,32,...,480（连续 512 B）")
check_all([d == q * ACC_STRIDE for q, (_, d) in enumerate(plan_b)],
          "T3.4 (字节 gap 读法) dstStride=ACC_STRIDE-32 -> 目的块起点 q*ACC_STRIDE",
          f"= {[d for _, d in plan_b][:4]} ...")
dst = bytearray(Q * ACC_STRIDE)
for b, (s, d) in enumerate(plan_b):
    dst[d:d + seg] = src[s:s + seg]
check_all([dst[q * ACC_STRIDE:q * ACC_STRIDE + seg] == src[q * seg:(q + 1) * seg]
           for q in range(Q)],
          "T3.5 16 段各自落到 acc[q] 的首 32 B，逐字节相等（q -> acc[q] 映射成立）")
check_all([d % 32 == 0 and d + seg <= len(dst) for _, d in plan_b],
          "T3.6 所有目的起点 32 B 对齐且不越界")
check_all([dst[q * ACC_STRIDE + seg:q * ACC_STRIDE + ACC_STRIDE] == bytes(ACC_STRIDE - seg)
           for q in range(Q)],
          "T3.7 行内剩余字节未被写（不是把 512 B 紧贴堆成 512 B）")

# 3b 单位反照：本仓一手单位表说 UB 侧 stride 单位是 32 B 块（API_CHEATSHEET §2.1，pinv L21/L22）
plan_a_lit = datacopy_ext_offsets(Q, seg, 0, ACC_STRIDE - 32, "block")
check([d for _, d in plan_a_lit] != [q * ACC_STRIDE for q in range(Q)],
      "T3.8 (负控制) 若 dstStride 按 32 B 块读，字面值 ACC_STRIDE-32 的落点**不是** q*ACC_STRIDE",
      f"实际 = {[d for _, d in plan_a_lit][:3]} ...")
check([d for _, d in plan_a_lit][1] >= Q * ACC_STRIDE,
      "T3.9 (负控制) 该读法下 q=1 就写出 16 行窗口（越界写邻接 UB）",
      f"q=1 落点 {[d for _, d in plan_a_lit][1]} B >= 窗口 {Q * ACC_STRIDE} B")
plan_a_ok = datacopy_ext_offsets(Q, seg, 0, (ACC_STRIDE - 32) // 32, "block")
check([d for _, d in plan_a_ok] == [q * ACC_STRIDE for q in range(Q)],
      "T3.10 单位读法为 32 B 块时，正确字面量是 (ACC_STRIDE-32)/32",
      f"= {(ACC_STRIDE - 32) // 32}")

# 3c 更合法的 UB->UB 原语：DataCopy(Local,Local,DataCopyParams)，三个数都是 32 B 块
plan_c = datacopy_params_offsets(Q, seg // 32, 0, (ACC_STRIDE - 32) // 32)
check([d for _, d in plan_c] == [q * ACC_STRIDE for q in range(Q)],
      "T3.11 DataCopyParams{blockCount=16, blockLen=1, srcGap=0, dstGap=(ACC-32)/32} 同映射",
      "（UB->UB 一手先例：pinv_dsl_common.h:17 pv_copy_ub_rows）")

# 3d 负控制：dstStride 少写一块 -> 相邻查询的段互相覆盖
plan_bad = datacopy_ext_offsets(Q, seg, 0, ACC_STRIDE - 64, "byte")
check([d for _, d in plan_bad] != [q * ACC_STRIDE for q in range(Q)],
      "T3.12 (负控制) dstStride 少 32 B -> 落点逐段前移 32 B（查询位图整体错位）",
      f"q=1 落点 {[d for _, d in plan_bad][1]} B（应 {ACC_STRIDE} B）")

print()
print("  T3 单位对照表（同一组 blockCount=16 / blockLen=32 / srcStride=0）：")
table(["写法", "目的块起点序列（q=0..3）"], [
    ["dstStride=ACC-32（按字节 gap）", str([d for _, d in plan_b][:4])],
    ["dstStride=ACC-32（按 32 B 块）", str([d for _, d in plan_a_lit][:4])],
    ["dstStride=(ACC-32)/32（32 B 块）", str([d for _, d in plan_a_ok][:4])],
    ["DataCopyParams{16,1,0,(ACC-32)/32}", str([d for _, d in plan_c][:4])],
], ["<", "<"])
print("  ⇒ 只有把 dstStride 当“字节 gap”（或按 32 B 块写 4）才得到 q*ACC_STRIDE；"
      "字面 128 按块读会跳到 4128 B。")

# =====================================================================
# T4 GatherMask：一条查询自己那张 C 位位图
# =====================================================================
print()
print("=" * 78)
print("T4  GatherMask(ids, maskQ, true, maskCount=C, {1,1,0,0}, outCnt)：C 位位图 -> 按候选次序压实")
print("=" * 78)

# 恒等 id 表按“位图字节跨度”开（ACC_STRIDE B = 1280 lane），这样 T4.8 的越界负控制才有 id 可读；
# 正常调用永远传 calCount=C，只用前 C 项（CreateVecIndex<int32_t> 形态：0..N-1）。
ids = list(range(ACC_STRIDE * 8))
acc = bytearray(Q * ACC_STRIDE)           # 落点已在 T3 验证，这里直接按 q*ACC_STRIDE 写

rng = random.Random(20261125)
d2 = [[rng.random() for _ in range(C)] for _ in range(Q)]
R2 = 0.18
hits = [[i for i in range(C) if d2[q][i] <= R2] for q in range(Q)]
for q in range(Q):
    for i in hits[q]:
        acc[q * ACC_STRIDE + (i >> 3)] |= 1 << (i & 7)

check_all([gather_mask(ids, acc[q * ACC_STRIDE:q * ACC_STRIDE + ACC_STRIDE], C) == hits[q]
           for q in range(Q)],
          "T4.1 16 条查询的压实输出各 == 自己的扫描序命中表",
          f"命中数 {[len(h) for h in hits[:8]]} ...")
check_all([len(gather_mask(ids, acc[q * ACC_STRIDE:q * ACC_STRIDE + ACC_STRIDE], C)) == len(hits[q])
           for q in range(Q)],
          "T4.2 outCnt == 置位数（一次 V->S 拿总数，无需标量位扫描）")
check_all([all(p[x] < p[x + 1] for x in range(len(p) - 1))
           for p in (gather_mask(ids, acc[q * ACC_STRIDE:q * ACC_STRIDE + ACC_STRIDE], C)
                     for q in range(Q))],
          "T4.3 压实结果全部严格递增（按候选次序，不是按距离）")

# first-K：取前 k 个 == 扫描序前 k 个命中，与"最近的 k 个"必须分得开
d2b = {3: 0.90, 10: 0.10, 250: 0.50}
m = bytearray(ACC_STRIDE)
for i in d2b:
    m[i >> 3] |= 1 << (i & 7)
packed = gather_mask(ids, m, C)
by_distance = sorted(d2b, key=lambda i: d2b[i])
k = 2
check(packed == [3, 10, 250], "T4.4 输出 = [3,10,250]（候选次序）", "按距离序是 [10,250,3]")
check(by_distance == [10, 250, 3], "T4.5 (对照) 距离最小序 != 候选次序 ⇒ 两者必须分开")
check(packed[:min(len(packed), k)] == [3, 10],
      "T4.6 first-K = 扫描序前 k 个命中（不是最近的 k 个）",
      f"按距离会取 {by_distance[:k]}")

# 越界位：bit >= C 的陈旧位必须被 calCount=C 忽略
m2 = bytearray(ACC_STRIDE)
m2[0] |= 0x01                              # candidate 0 命中
m2[C >> 3] |= 0x01                         # bit C = 陈旧位（不在 C 位位图里）
check(gather_mask(ids, m2, C) == [0],
      "T4.7 calCount=C 时 bit C 之后的位被忽略（只认前 C 个 lane）")
check(gather_mask(ids, m2, C + 8) == [0, C],
      "T4.8 (负控制) 若把 maskCount 开成 C+8，陈旧的 bit C 会变成非法 id C",
      f"越界 id = {C} >= 候选数 {C}")

# =====================================================================
# T5 端到端：4 遍 x 16 查询，与标量扫描序 oracle 对拍
# =====================================================================
print()
print("=" * 78)
print("T5  端到端：CompareScalar(4096) -> 切 32 B -> 跨步追掩码 -> GatherMask，对拍标量扫描序")
print("=" * 78)

acc2 = bytearray(Q * ACC_STRIDE)
plan = datacopy_ext_offsets(Q, 32, 0, ACC_STRIDE - 32, "byte")
check_all([plan[q][1] == q * ACC_STRIDE and plan[q][0] == q * 32 for q in range(Q)],
          "T5.0 跨步计划：src 段 q*32 -> dst acc[q] + 0（每遍再 +b*32）")
for b in range(P):
    tile = []
    for q in range(Q):
        tile.extend(d2[q][b * BLK:(b + 1) * BLK])
    check(len(tile) == N, f"T5.1.{b} 第 {b} 遍的 4096 lane 源 tile 恰好铺满（query-major）")
    mask, _ = compare_scalar_mask(tile, R2, "LE", N, "LSB")
    check_all([mask[q * 32:(q + 1) * 32] ==
               compare_scalar_mask(tile[q * BLK:(q + 1) * BLK], R2, "LE", BLK, "LSB")[0]
               for q in range(Q)],
              f"T5.2.{b} 整块掩码的第 q 段 32 B == 该查询单独比较的结果（16/16）")
    for q, (s, d) in enumerate(plan):
        off = q * ACC_STRIDE + b * 32
        acc2[off:off + 32] = mask[s:s + 32]

check_all([gather_mask(ids, acc2[q * ACC_STRIDE:q * ACC_STRIDE + ACC_STRIDE], C) == hits[q]
           for q in range(Q)],
          "T5.3 四遍累积后每条查询的压实 == 标量扫描序 oracle（q -> acc[q] 位串按全局候选号排列）")

KS = [1, 4, 8, 16, 32, 64, 128, 256, 3, 5, 7, 9, 11, 13, 17, 19]
print()
print("  端到端逐查询（C=1024，R2=0.18，k 取下表；输出行 = 前 min(命中,k) 个候选 id）")
rows = []
for q in range(Q):
    packed = gather_mask(ids, acc2[q * ACC_STRIDE:q * ACC_STRIDE + ACC_STRIDE], C)
    kq = KS[q]
    out = packed[:min(len(packed), kq)]
    check(out == hits[q][:kq],
          f"T5.4 q={q:2d} k={kq:3d} 输出前 {len(out)} 个 == oracle 前 {len(out)} 个",
          f"前 4 个 {out[:4]}")
    rows.append([q, kq, len(packed), len(out), str(out[:4])])
table(["q", "k", "命中", "输出数", "前 4 个 id"], rows, ["r", "r", "r", "r", "<"])

# 尾部补位陷阱：无效候选若填 0.0（<= R2），会冒出伪命中 id >= valid
valid = 100
tile_pad0, tile_padinf = [], []
for q in range(Q):
    tile_pad0.extend([0.0] * BLK)                                  # 头部有效、尾部也 0.0
    tile_padinf.extend([0.0] * valid + [float("inf")] * (BLK - valid))
m0, _ = compare_scalar_mask(tile_pad0, 0.0, "LE", N, "LSB")
mi, _ = compare_scalar_mask(tile_padinf, 0.0, "LE", N, "LSB")
check(popcount_lanes(m0, 0, BLK) == BLK and popcount_lanes(mi, 0, BLK) == valid,
      "T5.5 (负控制) 补位填 0.0 -> 该查询 256 lane 全命中（伪 id 冒到 255）；填 +inf -> 只剩 100",
      f"0.0: {popcount_lanes(m0, 0, BLK)} / +inf: {popcount_lanes(mi, 0, BLK)}")
check_all([popcount_lanes(mi, q * BLK, (q + 1) * BLK) == valid for q in range(Q)],
          "T5.6 补位填 +inf 时每条查询尾段都不冒伪命中（正确补位姿势）")

# =====================================================================
# T6 布局总表
# =====================================================================
print()
print("=" * 78)
print(f"T6  布局总表（QT=16, BLK=256, P=4, C={C}, ACC_STRIDE={ACC_STRIDE}）")
print("=" * 78)
pass_rows = []
for b in range(P):
    lo, hi = b * BLK, (b + 1) * BLK
    pass_rows.append([b, f"[{lo},{hi})", "256",
                      "[0,512)（每遍重用）", "32 B/查询",
                      f"acc[q] + {b * 32} (q=0..15, 步距 {ACC_STRIDE} B)"])
table(["遍 b", "lane 区间", "lane 数", "本遍整块掩码字节", "每查询切片", "落点"],
      pass_rows, ["r", "<", "r", "<", "<", "<"])
print()
q_rows = []
for q in (0, 1, 2, 7, 15):
    lo, hi = q * BLK, (q + 1) * BLK
    b0, b1 = q * 32, (q + 1) * 32
    q_rows.append([q, f"[{lo},{hi})", f"[{b0},{b1})", "yes" if b0 % 32 == 0 else "NO",
                   f"acc + q*{ACC_STRIDE} B（= {q * ACC_STRIDE} B）"])
table(["查询 q", "lane [lo,hi)", "掩码字节 [b0,b1)", "32 B 对齐", "位图基址"],
      q_rows, ["r", "<", "<", "<", "<"])
print()
print(f"  UB 账（语义自洽性检查，不是性能）：4096 f32 = 16384 B；掩码 512 B；"
      f"16 条位图 = {Q * ACC_STRIDE} B；合计 {16384 + 512 + Q * ACC_STRIDE} B << 192 KB")
check(16384 + 512 + Q * ACC_STRIDE < 192 * 1024, "T6.0 UB 账不越界（语义自洽，非性能）")

print()
print("-" * 78)
print(f"ALL GREEN：{NCHECK} 条判定全部成立（其中若干条是负控制，标 (负控制)/(对照)）")
print("注意：本文件只证语义布局。没有任何真机/性能结论。")
print("-" * 78)
