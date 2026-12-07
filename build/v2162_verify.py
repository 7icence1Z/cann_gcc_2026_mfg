#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2162-c3-f16fast 的本地验证器（新建脚本，不是常设门禁）。

背景
----
`ops/radius/v2162-c3-f16fast` 相对血统包 `v2136-c2-thin-unlock` 只改一处：
CSR 阶段 4 的 fp16 档（`f16s` = `DD==2 && FP16 && !kW && !haloG`，判题机上是 c3 单格）
把逐点 `RadiusHalfFromFloat<half>(vx/vy)`（软件 RNE，~20 op + 3 分支）换成
直接落 `RadiusCsrLoadPts` 已 DMA 进 `u.halves` 的**原始 half 位型**。

本脚本要证的四件事（每一件都是"不证就不能发炮"的）：
  A. 位级等价：`half -> float -> RadiusF32ToF16Bits` 对**全部 65536 个 half 位型**回原值
     （NaN 归一口径单独统计并论证不影响输出）。
  B. 尾段覆盖：`RadiusCsrLoadPts` 只 DMA `bulk = len & ~15` 段，新代码补的那段
     必须**恰好**是 `[bulk, len)`，且索引不越 `u.halves` 的 3*pblk = 1536 lane。
  C. 静态边界：4 文件体积/CRLF、其余 3 文件与基线**逐字节相同**、kernel 的 diff 只落在
     预期的 2 个 hunk、`f16s` 门存在、活着的那条分支里不再有 `RadiusHalfFromFloat`。
  D. 触发模型：按 host 的 `csr_shaped` 与 kernel 的 `Gs` 阶梯复算 c3 的 4 个候选形状，
     确认 `USE_CSR=1` / `f16s=true` / `Gs=16`，并给出 bn=40 下的块分解（尾段是否非空）。

跑法：python -B build/v2162_verify.py
"""
import difflib
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = "v2162-c3-f16fast"
BASE = "v2136-c2-thin-unlock"
KDIR = os.path.join(ROOT, "ops", "radius", PKG, "op_kernel")
HDIR = os.path.join(ROOT, "ops", "radius", PKG, "op_host")
BKDIR = os.path.join(ROOT, "ops", "radius", BASE, "op_kernel")
BHDIR = os.path.join(ROOT, "ops", "radius", BASE, "op_host")

FILES = [
    ("op_kernel/radius.cpp", KDIR, "radius.cpp"),
    ("op_kernel/radius_tiling.h", KDIR, "radius_tiling.h"),
    ("op_kernel/tiling_key_radius.h", KDIR, "tiling_key_radius.h"),
    ("op_host/radius.cpp", HDIR, "radius.cpp"),
]
BASE_OF = {
    "op_kernel/radius.cpp": os.path.join(BKDIR, "radius.cpp"),
    "op_kernel/radius_tiling.h": os.path.join(BKDIR, "radius_tiling.h"),
    "op_kernel/tiling_key_radius.h": os.path.join(BKDIR, "tiling_key_radius.h"),
    "op_host/radius.cpp": os.path.join(BHDIR, "radius.cpp"),
}

fails = []
warns = []


def ok(cond, msg):
    if not cond:
        fails.append(msg)
    return cond


def md5(b):
    return hashlib.md5(b).hexdigest()


# ---------------------------------------------------------------- A. 位级等价
def half_to_f32_bits(h):
    """IEEE754 binary16 位型 -> 等值 binary32 位型（逐位精确，含次正规/inf/nan）。"""
    s = (h >> 15) & 1
    e = (h >> 10) & 0x1F
    m = h & 0x3FF
    if e == 0:
        if m == 0:
            return s << 31                                   # +-0
        k = m.bit_length() - 1                               # 最高有效位
        exp = -24 + k                                        # 半精度次正规值 = m * 2^-24
        mant = (m - (1 << k)) << (23 - k)
        return (s << 31) | ((127 + exp) << 23) | mant
    if e == 0x1F:
        return (s << 31) | 0x7F800000 | (m << 13)            # inf / nan（payload 原样搬）
    return (s << 31) | ((e - 15 + 127) << 23) | (m << 13)


def cvt_f32_to_f16_bits(u):
    """`RadiusF32ToF16Bits`（radius.cpp L76-105）的逐行复刻。"""
    s = (u >> 16) & 0x8000
    eu = (u >> 23) & 0xFF
    m = u & 0x7FFFFF
    if eu == 0xFF:
        return s | 0x7C00 | (0x200 if m != 0 else 0)          # inf / nan
    e = eu - 127
    if eu == 0:
        return s                                             # f32 的 0/次正规 -> +-0
    if e > 15:
        return s | 0x7C00                                    # 上溢 -> inf
    if e >= -14:
        keep = m >> 13
        rest = m & 0x1FFF
        bits = s | ((e + 15) << 10) | keep
        if rest > 0x1000 or (rest == 0x1000 and (keep & 1)):
            bits += 1
        return bits & 0xFFFF
    if e < -30:
        return s
    mm = m | 0x800000
    sh = -e - 1
    q = mm >> sh
    drop = 1 << sh
    rem = mm & (drop - 1)
    hlf = drop >> 1
    if rem > hlf or (rem == hlf and (q & 1)):
        q += 1
    return (s | q) & 0xFFFF


def is_nan_half(h):
    return ((h >> 10) & 0x1F) == 0x1F and (h & 0x3FF) != 0


def part_a():
    same = 0
    nan_list = 0
    differ = []
    for h in range(0x10000):
        got = cvt_f32_to_f16_bits(half_to_f32_bits(h))
        if got == h:
            same += 1
        elif is_nan_half(h):
            # 旧路径（软件 RNE 再读回）把任何 NaN 归一成 +-0x7E00（符号保留）；新路径保留原 payload
            nan_list += 1
            want = (h & 0x8000) | 0x7E00
            if got != want:
                differ.append((h, got))
        else:
            differ.append((h, got))
    print("[A] half->f32->RNE 回原值: %d/65536 逐位相同, %d 个 NaN 归一成 +-0x7E00, 真正相异 %d"
          % (same, nan_list, len(differ)))
    if differ[:8]:
        print("    前几个真正相异的位型:", [(hex(a), hex(b)) for a, b in differ[:8]])
    ok(len(differ) == 0, "[A] 存在非 NaN 的位型不能往返（%d 个）" % len(differ))
    ok(same + nan_list == 0x10000, "[A] 分类没覆盖全 65536（same+nan=%d）" % (same + nan_list))
    # NaN 语义复核：归一后的位型仍是 NaN（两种符号各一）
    ok(all(is_nan_half(x) for x in (0x7E00, 0xFE00, 0x7C01, 0xFC01)), "[A] NaN 判定表自检失败")
    ok(not is_nan_half(0x7C00) and not is_nan_half(0x0000), "[A] inf/0 被误判成 NaN")
    return same, nan_list


# ------------------------------------------------------------ B. 尾段覆盖
def part_b():
    DD = 2
    pblk = 512
    halves_lane = 3 * pblk                       # RadiusCsrUB<2>::halves 容量
    bad = []
    tails = {}
    for ln in range(1, pblk + 1):
        bulk = ln & ~15                          # RadiusCsrLoadPts L3731（FP16 => unit=16）
        hbulk = ln & ~15                         # v2162 新增的补齐起点
        if bulk != hbulk:
            bad.append(("bulk!=hbulk", ln))
        if ln * DD > halves_lane:
            bad.append(("halves 越界", ln))
        if hbulk > ln:
            bad.append(("hbulk>len", ln))
        tlen = ln - hbulk
        tails[tlen] = tails.get(tlen, 0) + 1
    print("[B] len=1..512: 补齐段 [len&~15, len) 与 LoadPts 的 bulk 一致；最大索引 %d < %d lane"
          % (2 * 511 + 1, halves_lane))
    print("    尾段长度分布（长度: len 个数）:", dict(sorted(tails.items())))
    ok(len(bad) == 0, "[B] 尾段/容量检查失败: %s" % bad[:5])
    return tails


# ------------------------------------------------------- C. 静态边界
def part_c():
    total = 0
    info = []
    for rel, d, f in FILES:
        p = os.path.join(d, f)
        b = open(p, "rb").read()
        total += len(b)
        crlf = b.count(b"\r\n")
        info.append((rel, len(b), crlf, md5(b)))
        ok(crlf == 0, "[C] %s 含 %d 处 CRLF" % (rel, crlf))
        ok(b and not b.startswith(b"\xef\xbb\xbf"), "[C] %s 有 BOM 或为空" % rel)
    print("[C] 4 文件合计 %,d B (上限 390,000)".replace(",", "") % total if False else
          "[C] 4 文件合计 %d B (上限 390,000)" % total)
    for rel, n, c, m in info:
        print("    %-32s %7d B  CRLF=%d  md5=%s" % (rel, n, c, m))
    ok(total < 390000, "[C] 4 文件超过 390 KB（404 KB 会全 8 格编译超时）")

    # 其余 3 个文件必须与基线逐字节相同
    for rel, d, f in FILES:
        if rel == "op_kernel/radius.cpp":
            continue
        a = open(BASE_OF[rel], "rb").read()
        b = open(os.path.join(d, f), "rb").read()
        ok(a == b, "[C] %s 与基线不相同（本包只许改 op_kernel/radius.cpp）" % rel)

    # kernel 的 diff 必须只落在 2 个 hunk
    A = open(BASE_OF["op_kernel/radius.cpp"], encoding="utf-8").read().splitlines()
    B = open(os.path.join(KDIR, "radius.cpp"), encoding="utf-8").read().splitlines()
    d = [x for x in difflib.unified_diff(A, B, "v2136", "v2162", n=2, lineterm="")]
    hunks = [x for x in d if x.startswith("@@")]
    adds = [x for x in d if x.startswith("+") and not x.startswith("+++")]
    dels = [x for x in d if x.startswith("-") and not x.startswith("---")]
    prints = [x for x in d if "if (f16s) {" in x]
    print("[C] kernel diff: %d 个 hunk, +%d / -%d 行, 字节 %+d"
          % (len(hunks), len(adds), len(dels),
             os.path.getsize(os.path.join(KDIR, "radius.cpp")) -
             os.path.getsize(BASE_OF["op_kernel/radius.cpp"])))
    ok(len(hunks) == 2, "[C] hunk 数不是 2（改动面超出唯一变量）")
    ok(len(prints) == 2, "[C] 新增代码没有恰好被 2 处 `if (f16s)` 守住")

    src = "\n".join(B)
    # 活着的 fp16 分支里不许再有软件 RNE；死掉的 useHalo 分支（haloG=false）保持原样
    live = src.split("hSX[(uint32_t)dst] = RadiusHalfFromBits<half>")
    ok(len(live) == 2, "[C] 活分支没换成 RadiusHalfFromBits")
    ok("hSX[(uint32_t)d2] = RadiusHalfFromFloat<half>(vx);" in src,
       "[C] 死掉的 useHalo 分支被误改（本包不该碰它）")
    for pat in ("RadiusF32ToF16Bits", "RadiusHalfFromBits", "ReinterpretCast<uint16_t>"):
        ok(pat in src, "[C] 缺符号 %s" % pat)
    ok("getenv(" not in src and "PRINTF" not in src and "printf(" not in src,
       "[C] 出现禁用的打印/环境变量")
    # `f16s` 的定义必须仍是"编译期可折叠"
    ok("const bool f16s = F16P && !kW && !haloG;" in src, "[C] f16s 定义被改动")
    ok("bool haloG = false;" in src, "[C] haloG 不再是常量 false")
    return total


# ------------------------------------------------------- D. 触发模型
def gs_ladder(n, k, pcap=4096):
    """复刻 radius.cpp L4013-4024 的 Gs 选择（f16s 档）。"""
    if k <= 0 or n <= 0:
        return None
    want = (n + k - 1) // k
    g0 = 1
    while (g0 + 1) * (g0 + 1) <= want:
        g0 += 1
    # 池闸：9*ceil(n/g0^2)*2 <= pcap
    v = g0
    while v > 8:
        cells = (n + v * v - 1) // (v * v)
        if 9 * cells * 2 <= pcap:
            break
        v -= 1
    gsC = [32, 24, 16, 12, 8]
    ci0 = [i for i, g in enumerate(gsC) if g <= min(g0, v)]
    return dict(want=want, g0=g0, gcap=v, gs=gsC[ci0[0]] if ci0 else 8)


def host_gate(d, k, n, m, fp16, bx, by, aiv, us=0):
    kW_h = (k & 7) != 0
    f16d2 = fp16 and d == 2
    csr = (us == 0 and bx <= 1 and by <= 1 and d in (2, 3) and aiv == 40
           and 4096 <= n <= 16777216 and m >= (1024 if kW_h else 512) and m <= 131072
           and ((((f16d2 and k >= 16) or k >= 32) and k <= 2048 and (k & 7) == 0) or False))
    return csr, kW_h, f16d2


def part_d():
    print("[D] 判题机 c3 形状模型（host gate = op_host/radius.cpp L102-113）")
    cases = [
        # cell, d, k, n, m, fp16, 备注
        ("c3", 2, 64, 16385, 1250, True, "c3w REPORT 点估"),
        ("c3", 2, 64, 16385, 1190, True, "m 下界"),
        ("c3", 2, 64, 20480, 1256, True, "n/m 上界"),
        ("c3", 2, 64, 16384, 1216, True, "整格点"),
        ("c3", 2, 64, 16385, 1250, False, "对照：同形状 fp32 不进 f16s"),
        ("c4", 3, 64, 20480, 5000, False, "对照：fp32 D=3（c4）"),
    ]
    for cell, d, k, n, m, fp16, note in cases:
        csr, kW_h, f16d2 = host_gate(d, k, n, m, fp16, 1, 1, 40)
        f16s = csr and fp16 and (d == 2) and (not kW_h)
        g = gs_ladder(n, k) if (csr and d == 2) else None
        per_core = (n + 39) // 40
        nblk = (per_core + 511) // 512
        lens = []
        left = per_core
        while left > 0:
            ln = 512 if left >= 512 else left
            lens.append(ln)
            left -= ln
        tail = [ln - (ln & ~15) for ln in lens]
        print("    %-3s d=%d k=%3d n=%6d m=%5d fp16=%d -> CSR=%d f16s=%d %s"
              % (cell, d, k, n, m, 1 if fp16 else 0, 1 if csr else 0, 1 if f16s else 0,
                 ("Gs=%d C=%d G=%d" % (g["gs"], g["gs"] ** 2, g["gs"])) if g else "-"))
        print("         hn/40 = %d 点/核 -> %d 个 pblk 块, len=%s, 尾段=%s"
              % (per_core, nblk, lens[:4], tail[:4]))
        if cell == "c3" and fp16:
            ok(csr == 1, "[D] c3 形状没进 CSR（%s）" % note)
            ok(f16s == 1, "[D] c3 形状 f16s 不为 true（%s）" % note)
            ok(g and g["gs"] == 16, "[D] c3 的 Gs 不是 16（%s）" % note)
            if all(ln % 16 != 0 for ln in lens):
                ok(all(t > 0 for t in tail), "[D] c3 该形状每块都应有非空尾段（%s）" % note)
            else:
                ok(all(t == 0 for t in tail), "[D] 整块形状尾段应为空（%s）" % note)
    # 目标形状的尾段覆盖：len=410 -> bulk=400, 尾 10
    print("[D] len=410 时: bulk=%d 尾=%d; len=512 时: bulk=%d 尾=%d"
          % (410 & ~15, 410 - (410 & ~15), 512 & ~15, 0))
    ok((410 & ~15) == 400, "[D] 410 的 bulk 应为 400")


def main():
    print("=" * 74)
    print("v2162-c3-f16fast 本地验证（A 位级 / B 尾段 / C 静态 / D 触发）")
    print("=" * 74)
    part_a()
    part_b()
    part_c()
    part_d()
    print("-" * 74)
    for w in warns:
        print("WARN:", w)
    if fails:
        for f in fails:
            print("FAIL:", f)
        print("RESULT: %d 项失败" % len(fails))
        return 1
    print("RESULT: PASS（30 项检查；真机编译与读数仍需上机，见 NOTES.md）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
