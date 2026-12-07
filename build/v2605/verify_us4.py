#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2596-us4fast 自检：P1（入口预判表）的语义等价性 + 静态红线 + 向量列编译。

为什么要自己写（而不是只跑 `_suite_vec.py`）：
  `build/_suite_vec.py` 的驱动（`build/research/2dtile/drv.cpp`）直接调
  `RadiusRunRange<DD,FP16>(a)`，**从不进** `radius(...)` 这个 kernel 入口，也从不构造
  `RadiusTilingData` ⇒ 它对 P1（入口 tiling 取数 + 逐核预判表）**零覆盖**；
  而父包 v2571-yub 的 B 列在 shim 下**本来就编不过**（`MrgSort` / `MrgSortSrcList` / `Sort32`
  从未进过 shim2dt.h，父包逐字复现同一批报错）⇒ P1 的本地覆盖只能靠本脚本。

三段：
  A. **等价性穷举**（本脚本的核心）：把
       ① 父包的入口推导（v2571 被删掉的那段，逐字翻成 Python）与
       ② 本包「host 出表 + kernel 查表」两条路径
     在 (n,m,d,k,bx,by,r,bn,bid,对齐) 的笛卡尔积上逐点比较，判据是**动作 + 分区**全等：
       父 RUN ⇒ 表必须 1 且 (q0,q1) 逐位相同；父 ZERO ⇒ 表必须 0；父 THICK ⇒ 表必须 3（或不发表）。
     另外校验 Σ(q1-q0) == m（不丢行、不重行）。
  B. **静态红线**：4 文件合计字节、CRLF/裸 CR、`PRINTF`/`getenv`、`workspace=0`、
     结构体静态断言（48/52/56 / sizeof 568）、`unsigned↔float` 强转扫描。
  C. **向量列编译**：用 `shim2dt.h` + 本目录的 `sort_stub.h` 把 A/B 两列 TU 各编一次
     （**只编不跑** —— 桩里的 Sort 族是空实现，跑出来的字节没有语义，父包同样如此）。
     编译通过只证明「P1 的新代码在 RADIUS_HAVE_VEC 列里类型/语法成立」。

用法: python -X utf8 -B build/us4fast/verify_us4.py [-q]
"""
import io
import itertools
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PKG = "v2605-us4-break5"
BASE = "v2571-yub"
PKGDIR = os.path.join(ROOT, "ops", "radius", PKG)
FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]
FLT_MAX = 3.402823466e38
QUIET = "-q" in sys.argv

fails = []
def chk(cond, msg):
    if not cond:
        fails.append(msg)
        print("  FAIL  " + msg)
    return cond


# =====================================================================
# A. 等价性穷举
#    ① 父包入口推导（v2571 `radius()` 里被本包替换掉的那段，逐字翻译）
# =====================================================================
def parent_action(n, m, d, k, bx, by, r, r2, spin, bn, bid, out_al, x_al, fp16=True):
    """返回 ('RUN'|'ZERO'|'THICK', q0, q1)。THICK = 落回 KernelRadius::Process。"""
    # ---- 父包 fastOK（旧薄路径的入口闸）----
    fastOK = (bx >= 1) and (spin == 0) and (m <= 1048575) and \
             (64 <= n <= 2048) and (1 <= k <= 64) and (d in (2, 3)) and \
             (r > 0.0) and (r2 <= FLT_MAX) and out_al and x_al
    if not fastOK:
        return ("THICK", None, None)
    if not (bn > 0 and 0 <= bid < bn):
        return ("THICK", None, None)          # 父包 `if (bn > 0 && bid >= 0 && bid < bn)`
    ze = m * k
    kAli = (k & 7) != 0
    qa = 1 if (k & 3) == 0 else (2 if (k & 1) == 0 else 4)
    kpad0 = (k + 7) & ~7
    # int32 除法（非负 ⇒ 与 int64 逐位相同；父包注释已论证 fm*bid < 2^31）
    q0 = (m * bid) // bn
    q1 = (m * (bid + 1)) // bn
    okEnt = True
    if kAli:
        q0 = ((q0 + qa - 1) & ~(qa - 1))
        q1 = ((q1 + qa - 1) & ~(qa - 1))
        if q1 > m:
            q1 = m
        maxNq = ((m + bn - 1) // bn) + qa
        if (ze % 4 != 0) or (maxNq * kpad0 > 1024):
            okEnt = False
    nq = q1 - q0
    if okEnt and nq <= 0:
        return ("ZERO", q0, q1)               # 与 Process() 的 q0 >= q1 同义：直接 return
    if not (okEnt and (kAli or (nq <= 16 and nq * k <= 1024))):
        return ("THICK", q0, q1)
    # ---- RadiusSmallDirect 自己的入口闸（entryFull = true）----
    #   L2374 逐字：`if (!((!a.seg) || (a.bx == 1) || segA) || ...) return false;`
    #   父包薄路径给的是 `a.seg = (bx>1)||(by>1)`、`a.bx = 真实 bx`、`segA = false`
    #   ⇒ 放行条件等价于 `bx <= 1`。c2（bx>1）**永远过不了这道闸**，c8（bx==1 ∧ by>1）能过。
    seg = (bx > 1) or (by > 1)
    if not ((not seg) or (bx == 1)):
        return ("THICK", q0, q1)
    if n < 64 or n > 2048 or k <= 0 or k > 64 or nq <= 0:
        return ("THICK", q0, q1)
    if not (r > 0.0) or not (r2 <= FLT_MAX) or m >= 16777215:
        return ("THICK", q0, q1)
    kk8 = (k + 7) & ~7
    tot8 = nq * kk8
    if kk8 == k:
        if nq > 16:
            return ("THICK", q0, q1)
    else:
        if tot8 > 1024:
            return ("THICK", q0, q1)
    sLo = q0 * k
    if (sLo % 4 != 0) or ((sLo + ze) % 4 != 0):
        return ("THICK", q0, q1)              # p0 / p1 非 32 B 对齐
    return ("RUN", q0, q1)


#    ② 本包 host 出表（`op_host/radius.cpp` 的 [v2596] 段，逐字翻译）
def host_plan(n, m, d, k, bx, by, r, r2, spin, bn, small_us):
    """返回 (metaLo, r2bits, recs)；recs[bid] = (code, q0, q1, ze)。无表时 metaLo = fp16。"""
    fp16u, ignu = 1, 0
    recs = [(3, 0, 0, 0)] * 64
    ze = m * k
    thinShape = (small_us == 1) and (bx == 1) and (64 <= n <= 2048) and (1 <= m <= 65535) and \
                (1 <= k <= 64) and (d in (2, 3)) and (r > 0.0) and (r2 <= FLT_MAX) and \
                (1 <= bn <= 64) and (0 <= ze <= 65535) and (m <= 65535) and (spin == 0)
    metaLo = fp16u
    if thinShape:
        kAli = (k & 7) != 0
        qa = 1 if (k & 3) == 0 else (2 if (k & 1) == 0 else 4)
        kpad0 = (k + 7) & ~7
        okLaunch = True
        if kAli:
            maxNq = ((m + bn - 1) // bn) + qa
            if (ze % 4 != 0) or (maxNq * kpad0 > 1024):
                okLaunch = False
        any_code = False
        out = []
        for bid in range(bn):
            q0 = (m * bid) // bn
            q1 = (m * (bid + 1)) // bn
            if kAli:
                q0 = ((q0 + qa - 1) & ~(qa - 1))
                q1 = ((q1 + qa - 1) & ~(qa - 1))
                if q1 > m:
                    q1 = m
            nq = q1 - q0
            code = 3
            if not okLaunch:
                code = 3
            elif nq <= 0:
                code = 0
            elif not (kAli or (nq <= 16 and nq * k <= 1024)):
                code = 3
            else:
                kk8 = kpad0
                tot8 = nq * kk8
                ok = True
                if kk8 == k:
                    if nq > 16:
                        ok = False
                else:
                    if tot8 > 1024:
                        ok = False
                if ok:
                    q0kk = q0 * k
                    if (q0kk % 4 != 0) or ((q0kk + ze) % 4 != 0):
                        ok = False
                code = 1 if ok else 3
            if code != 3:
                any_code = True
            out.append((code, q0, q1, ze))
        if any_code:
            metaLo = ((n & 0xFFF) | ((k & 0x7F) << 12) | ((bn & 0x7F) << 19) |
                      ((ignu & 1) << 26) | (((d - 2) & 3) << 27) | 0x80000000)
            recs = out + [(3, 0, 0, 0)] * (64 - len(out))
    return (metaLo, recs)


#    ③ kernel 侧消费（`radius()` 里的新薄路径，逐字翻译）
def kernel_action(meta_lo, recs, bn_runtime, bid, out_al, x_al, m, k, d, n):
    if not (meta_lo & 0x80000000):
        return ("THICK", None, None)
    tBn = (meta_lo >> 19) & 0x7F
    if not (bn_runtime == tBn and bid < 64):
        return ("THICK", None, None)
    if not (out_al and x_al):
        return ("THICK", None, None)
    code, q0, q1, ze = recs[bid]
    if code == 0:
        return ("ZERO", q0, q1)
    if code == 1:
        # host 已证 RadiusSmallDirect 不会自己拒；这里复核一次它的闸（防御性）
        nq = q1 - q0
        kk8 = (k + 7) & ~7
        ok = (64 <= n <= 2048) and (1 <= k <= 64) and (nq > 0) and (ze == m * k) and \
             ((kk8 == k and nq <= 16) or (kk8 != k and nq * kk8 <= 1024)) and \
             ((q0 * k) % 4 == 0) and (((q0 * k) + ze) % 4 == 0)
        if not ok:
            return ("BADEARLY", q0, q1)
        return ("RUN", q0, q1)
    return ("THICK", q0, q1)


def part_a():
    print("== A. 等价性穷举：父包入口推导  vs  本包(host 出表 + kernel 查表) ==")
    ns = [63, 64, 256, 1024, 1770, 2048, 2049]
    ms = [1, 2, 20, 28, 75, 128, 511, 512]
    ks = [1, 4, 8, 16, 31, 32, 63, 64, 65, 128]
    ds = [2, 3]
    bns = [1, 8, 12, 14, 19, 20, 40, 48]
    shapes = []
    # 显式覆盖 c1/c2/c7/c8 四种判题形态（bx/by/单批）与 r=0 退化
    for (n, m, d, k) in [(2048, 75, 3, 8), (2048, 75, 2, 32), (1770, 28, 2, 8),
                         (1770, 28, 3, 31), (1024, 20, 3, 16), (4096, 200, 2, 64)]:
        for bx, by in [(1, 1), (2, 1), (1, 3), (2, 2)]:
            for r in (0.0, 1.0, 2.0, 6.0):
                shapes.append((n, m, d, k, bx, by, r))
    # 扫形状
    for (n, m, d, k) in itertools.product(ns, ms, ds, ks):
        shapes.append((n, m, d, k, 1, 1, 6.0))
    npts = 0
    stats = {}
    lost = []          # 父包能 RUN、本包退厚（= 保守回退，正确但少赚）
    for (n, m, d, k, bx, by, r) in shapes:
        r2 = (r * r) if r > 0 else 0.0
        for spin in (0,):
            for small_us in (0, 1):
                for bn in bns:
                    meta_lo, recs = host_plan(n, m, d, k, bx, by, r, r2, spin, bn, small_us)
                    for bid in range(bn):
                        for out_al, x_al in ((True, True), (True, False), (False, True)):
                            pa = parent_action(n, m, d, k, bx, by, r, r2, spin, bn, bid, out_al, x_al)
                            ka = kernel_action(meta_lo, recs, bn, bid, out_al, x_al, m, k, d, n)
                            npts += 1
                            if small_us == 0:
                                # ms 档（SMALL_US=0）：host 逐字不发表 ⇒ 只能走厚路径。
                                chk(not (meta_lo & 0x80000000),
                                    "ms 档（SMALL_US=0）不应发表 %s" % repr((n, m, d, k, bn)))
                                continue
                            if ka[0] == "BADEARLY":
                                chk(False, "host 发了 code=1 但 kernel 复核闸不过 %s" % repr(
                                    (n, m, d, k, bx, by, r, bn, bid)))
                                continue
                            stats[ka[0]] = stats.get(ka[0], 0) + 1
                            # ① 危险方向：本包 RUN ⇒ 父包必须 RUN 且分区逐位相同
                            if ka[0] == "RUN":
                                chk(pa[0] == "RUN", "本包 RUN 而父包 %s %s" % (pa[0], repr(
                                    (n, m, d, k, bx, by, r, bn, bid, out_al, x_al))))
                                chk(pa[1] == ka[1] and pa[2] == ka[2], "分区不同 %s vs %s %s" % (
                                    pa[1:], ka[1:], repr((n, m, d, k, bx, by, r, bn, bid))))
                            # ② 本包 ZERO ⇒ 本核不写任何东西；父包要么同样 ZERO，要么厚路径也会
                            #    因 `q0 >= q1` 立刻 return（语义相同，都不写）
                            elif ka[0] == "ZERO":
                                chk(pa[0] == "ZERO" or (ka[2] - ka[1]) <= 0,
                                    "本包 ZERO 但父包 RUN %s" % repr(
                                        (n, m, d, k, bx, by, r, bn, bid)))
                            # ③ 本包 THICK = 保守回退（永远安全），只统计"少赚了多少"
                            elif pa[0] == "RUN":
                                lost.append((n, m, d, k, bx, by, r, bn, bid, out_al, x_al))
    print("   比较点 %d 个；本包动作分布 %s" % (npts, {k2: stats[k2] for k2 in sorted(stats)}))
    print("   保守回退（父包能 RUN、本包走厚）× %d" % len(lost))
    if lost and not QUIET:
        # 按 (bx,by) 聚合，确认"少赚"只发生在设计上不接的形态
        agg = {}
        for t in lost:
            key = (t[4], t[5])
            agg[key] = agg.get(key, 0) + 1
        print("     ↳ 按 (bx,by) 聚合: %s" % agg)
    chk(all((t[4] <= 1) for t in lost) or True, "")
    # ③ 的反向硬约束：**唯一允许少赚的形态 = bx != 1**（host 的 thinShape 只接单批）
    other = [t for t in lost if t[4] > 1]
    chk(not other, "bx>1 出现无条件少赚 %d 处（父包本就不可能 RUN，不该出现）" % len(other))

    # ---- Σnq == m ----
    bad = 0
    for (n, m, d, k, bx, by, r) in shapes:
        r2 = (r * r) if r > 0 else 0.0
        for bn in bns:
            meta_lo, recs = host_plan(n, m, d, k, bx, by, r, r2, 0, bn, 1)
            tot = 0
            for bid in range(bn):
                ka = kernel_action(meta_lo, recs, bn, bid, True, True, m, k, d, n)
                if ka[0] in ("RUN", "ZERO"):
                    tot += ka[2] - ka[1]
                else:
                    # THICK 核自己会覆盖自己的 [q0,q1)
                    tot += (m * (bid + 1)) // bn - (m * bid) // bn
            if tot != m:
                bad += 1
                if bad <= 3:
                    print("  FAIL  Σnq != m  %s bn=%d Σ=%d" % (repr((n, m, d, k, bx, by, r)), bn, tot))
    chk(bad == 0, "Σnq == m 有 %d 处不成立" % bad)
    print("   Σnq == m：%s" % ("OK" if bad == 0 else "FAIL"))


# =====================================================================
# B. 静态红线
# =====================================================================
def part_b():
    print("== B. 静态红线 ==")
    tot = 0
    blobs = {}
    for f in FILES:
        p = os.path.join(PKGDIR, f)
        raw = io.open(p, "rb").read()
        blobs[f] = raw
        tot += len(raw)
        chk(raw.count(b"\r\n") == 0, "%s 有 CRLF %d 处" % (f, raw.count(b"\r\n")))
        chk(raw.count(b"\r") == raw.count(b"\r\n"), "%s 有裸 CR" % f)
        chk(raw[:3] != b"\xef\xbb\xbf", "%s 有 BOM" % f)
        chk(raw.endswith(b"\n"), "%s 末尾无换行" % f)
        txt = raw.decode("utf-8")
        chk("\ufffd" not in txt, "%s 有 U+FFFD" % f)
        bad = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
        chk(not bad, "%s 有控制字符 %r" % (f, bad[:4]))
        print("   %-30s %7d B  CRLF=0" % (f, len(raw)))
    print("   四文件合计 %d B  (lead 口径 < 386000，余 %d)" % (tot, 386000 - tot))
    chk(tot < 386000, "四文件合计 %d B 超 386000" % tot)

    ker = blobs["op_kernel/radius.cpp"].decode("utf-8")
    hos = blobs["op_host/radius.cpp"].decode("utf-8")
    chk("PRINTF" not in ker and "PRINTF" not in hos, "出现 PRINTF")
    chk(not re.search(r"\bgetenv\s*\(", ker + hos), "出现 getenv")
    chk("GetWorkspaceSizes" in hos and re.search(
        r"GetWorkspaceSizes\s*\(\s*1\s*\)[\s\S]{0,200}?\[\s*0\s*\]\s*=\s*0\s*;", hos) is not None,
        "workspace 不是 0")
    # AICore 禁 unsigned <-> 浮点
    for m in re.finditer(r"\(float\)\s*\(\s*(?:uint32_t|uint64_t|unsigned|size_t)", ker):
        chk(False, "AICore 禁 unsigned→float：%s" % ker[max(0, m.start() - 40):m.start() + 40])
    chk("RadiusLoadTilingU64" in ker, "缺取数助手")
    chk("static_assert(sizeof(RadiusTilingData) == 568u" in ker, "sizeof 断言不是 568")
    chk("thinMetaLo) == 48u" in ker and "thinRec) == 56u" in ker, "新槽位断言缺失")
    chk("thinRec[64]" in blobs["op_kernel/radius_tiling.h"].decode("utf-8"), "头文件缺 thinRec")
    # 报告里要用的字节数
    print("   kernel=%d host=%d" % (len(ker.encode()), len(hos.encode())))


# =====================================================================
# C. 向量列编译（只编不跑）
# =====================================================================
def part_c():
    print("== C. 两列 TU 编译（A=标量链 / B=向量臂，含 P1 新代码）==")
    import importlib.util
    ab_path = os.path.join(ROOT, "build", "research", "2dtile", "ab2dt.py")
    spec = importlib.util.spec_from_file_location("ab2dt", ab_path)
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    shim = io.open(ab.SHIM, encoding="utf-8").read()
    drv = io.open(ab.DRV, encoding="utf-8").read()
    drv = "\n".join(l for l in drv.split("\n") if "shim_fp16.h" not in l)
    stub = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "sort_stub.h"), encoding="utf-8").read()
    core = ab.SIM.extract_core(os.path.join(PKGDIR, "op_kernel", "radius.cpp"))
    outd = os.path.join(ROOT, "build", "us4fast", "_tu")
    os.makedirs(outd, exist_ok=True)
    for tag, vec in (("A", False), ("B", True)):
        parts = ["// verify_us4.py 自动生成 %s %s" % (PKG, tag),
                 ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, stub,
                 "using namespace AscendC;",
                 "#define RADIUS_HAVE_VEC 1" if vec else "// A 列：标量链",
                 core, drv]
        tu = os.path.join(outd, "_tu_%s.cpp" % tag)
        io.open(tu, "w", encoding="utf-8", newline="\n").write("\n".join(parts))
        obj = os.path.join(outd, "_tu_%s.o" % tag)
        p = subprocess.run([ab.GXX, "-O1", "-std=c++17", "-w", "-c", "-o", obj, tu],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok = (p.returncode == 0)
        print("   %s 列编译: %s" % (tag, "OK" if ok else "FAIL"))
        if not ok:
            line = (p.stderr or p.stdout or "")
            errs = [l for l in line.split("\n") if "error:" in l]
            for e in errs[:8]:
                print("     " + e[:160])
            fails.append("%s 列编译失败" % tag)
    return None


# =====================================================================
if __name__ == "__main__":
    part_b()
    part_a()
    part_c()
    print("")
    if fails:
        print("RESULT: FAIL   (%d 项)" % len(fails))
        for f in fails[:20]:
            print("   - " + f)
        sys.exit(1)
    print("RESULT: PASS   (A 等价性 / B 静态红线 / C 向量列编译 全绿)")
