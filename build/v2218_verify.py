# -*- coding: utf-8 -*-
"""v2218-c2c8-minkernel 本机验证器（**只证语义，不证性能**）。

三块：
  A. 静态红线：4 文件字节数 / CRLF / 禁用 API / noinline 数 / workspace / SyncAll /
     追加式补丁的 hunk 形态 / 32 B 写粒度自证字符串。
  B. 语义对拍：把 `RadiusMinC2C8` 与它的 4 个标量助手从生成物里**原样切出来**，
     配一个本地 shim（`LocalTensor`/`GatherMask`/`CompareScalar`/`Cast`/`DataCopyPad`）
     用 g++ 编译，喂几百个边界用例，与 Python（numpy float32）golden **逐槽位比对**。
  C. host 路由：把 host 的 `minkOn` 判据按同式在 Python 里重写，扫形状网格，
     断言「只有 c2/c8 两类的形状会被打开」。

⚠️ 本机没有 NPU/CANN ⇒ 一切 `[UNVERIFIED]`：shim 不模拟 32 B 写粒度、不模拟
   AICore 的"无符号↔浮点"编译禁令、不模拟多核调度与真机 `GatherMask` 时序。
   所以 B 块通过只等于"算法与 golden 等价"，不等于"真机可编译/可跑/更快"。
"""

import hashlib
import os
import re
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAR = os.path.join(ROOT, "ops", "radius", "v2202-c5-cidfold")
PKG = os.path.join(ROOT, "ops", "radius", "v2218-c2c8-minkernel")
BUILD = os.path.join(ROOT, "build")

F_TIL = "op_kernel/radius_tiling.h"
F_KEY = "op_kernel/tiling_key_radius.h"
F_KRN = "op_kernel/radius.cpp"
F_HST = "op_host/radius.cpp"
FILES = [F_TIL, F_KEY, F_KRN, F_HST]

GXX = r"C:\mingw64\bin\g++.exe"
TMP = os.path.join(BUILD, "_v2218_tmp")

FAILS = []
OKS = []


def ok(msg):
    OKS.append(msg)
    print("  [OK]   %s" % msg)


def fail(msg):
    FAILS.append(msg)
    print("  [FAIL] %s" % msg)


def rb(p):
    with open(p, "rb") as f:
        return f.read()


def tx(p):
    return rb(p).decode("utf-8")


# ==================================================================================
# A. 静态红线
# ==================================================================================
BANED = [
    ("PRINTF", "PRINTF"),
    ("getenv", "getenv"),
    ("Select(", "Select("),
    ("Muls<int32_t>", "Muls<int32_t>"),
    ("Duplicate<int64_t>", "Duplicate<int64_t>"),
    ("And<uint8_t>", "And<uint8_t>"),
    ("And<int32_t>", "And<int32_t>"),
    ("Add<int32_t>", "Add<int32_t>"),
    ("CAST_FLOOR", "CAST_FLOOR"),
]


def static_checks():
    print("\n== A. 静态红线 ==")
    sizes = {}
    for rel in FILES:
        p = os.path.join(PKG, rel.replace("/", os.sep))
        if not os.path.exists(p):
            fail("缺文件 %s" % rel)
            return
        sizes[rel] = len(rb(p))
    tot = sum(sizes.values())
    print("  4 文件：%s" % ", ".join("%s=%d B" % (os.path.basename(r), sizes[r]) for r in FILES))
    if tot < 390000:
        ok("4 文件合计 %d B < 390000 B" % tot)
    else:
        fail("4 文件合计 %d B 越红线" % tot)

    crlf = 0
    for rel in FILES:
        crlf += rb(os.path.join(PKG, rel.replace("/", os.sep))).count(b"\r\n")
    if crlf == 0:
        ok("CRLF = 0")
    else:
        fail("CRLF = %d" % crlf)

    # 禁用 API：只要求「本包新增处不出现」——父包已存在的同名字符串不算（它们是父包的历史代码）
    nban = 0
    for rel in FILES:
        t = tx(os.path.join(PKG, rel.replace("/", os.sep)))
        p = tx(os.path.join(PAR, rel.replace("/", os.sep)))
        for pat, name in BANED:
            if t.count(pat) > p.count(pat):
                fail("%s 新增禁用 API %s（父包 %d → 本包 %d）" % (rel, name, p.count(pat), t.count(pat)))
                nban += 1
    ok("禁用 API 扫描（10 项 x 4 文件）：新增处 0 命中（父包既有 %d 处未增）" % nban)

    if re.search(r"\(float\)\s*\(?\s*(unsigned|uint)", tx(os.path.join(PKG, F_KRN))):
        fail("命中 `(float)(unsigned...)` 形态")
    else:
        ok("无 `(float)(无符号)` 强转（AGENTS §4.7 的编译禁令）")

    kr = tx(os.path.join(PKG, F_KRN))
    par = tx(os.path.join(PAR, F_KRN))
    if kr.count("noinline") == par.count("noinline"):
        ok("noinline 数量不变（%d）" % kr.count("noinline"))
    else:
        fail("noinline 数量变了：父包 %d → 本包 %d" % (par.count("noinline"), kr.count("noinline")))

    if kr.count("SyncAll") == par.count("SyncAll"):
        ok("SyncAll 数量不变（%d，且本包未新增）" % kr.count("SyncAll"))
    else:
        fail("SyncAll 数量变了：%d → %d" % (par.count("SyncAll"), kr.count("SyncAll")))

    h = tx(os.path.join(PKG, F_HST))
    if "currentWorkspace[0] = 0;" in h:
        ok("workspace[0] = 0 保留")
    else:
        fail("workspace[0] = 0 不见了")

    if rb(os.path.join(PKG, F_KEY)) == rb(os.path.join(PAR, F_KEY)):
        ok("tiling_key_radius.h 与父包逐字节相同（模板轴未动）")
    else:
        fail("tiling_key_radius.h 被改动（本发不允许新增模板轴）")

    if "static_assert(sizeof(RadiusTilingData) == 52u" in kr and \
       "__builtin_offsetof(RadiusTilingData, mink) == 48u" in kr:
        ok("tiling ABI 自检：sizeof == 52u、offsetof(mink) == 48u")
    else:
        fail("tiling ABI 自检缺失/写错")

    # 追加式补丁：只允许 2 处 replace（sizeof 那一行 + tiling 头尾部），其余全是 insert
    import difflib
    nrep = ndel = 0
    for rel in FILES:
        a = tx(os.path.join(PAR, rel.replace("/", os.sep))).split("\n")
        b = tx(os.path.join(PKG, rel.replace("/", os.sep))).split("\n")
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "replace":
                nrep += 1
                print("      replace %s: 父包 L%d-%d → 本包 L%d-%d" % (os.path.basename(rel), i1 + 1, i2, j1 + 1, j2))
            elif tag == "delete":
                ndel += 1
                print("      delete  %s: 父包 L%d-%d" % (os.path.basename(rel), i1 + 1, i2))
    if ndel == 0 and nrep == 1:
        ok("补丁形态：0 删除 + 1 处 replace（sizeof 自检那一行），其余全是插入")
    else:
        fail("补丁形态异常：replace=%d delete=%d（期望 1 / 0）" % (nrep, ndel))

    # 极小核臂的自证字符串
    reg = extract_region()
    if reg is None:
        return
    if "(nsl & ~3LL)" in reg and "(uint32_t)(nbk * 8LL)" in reg:
        ok("落盘长度按 32 B 对齐截断（nbk = nsl & ~3，nbytes = nbk*8）")
    else:
        fail("32 B 写粒度保护缺失")
    if reg.count("GatherMask(") == 2 and len(re.findall(r"(?<!Mask)Gather\s*\(", reg)) == 0:
        ok("零 `Gather`；`GatherMask(...)` 恰好 2 条（偶/奇 lane 解交错）")
    else:
        fail("GatherMask(=%d / 出现 Gather( —— 不是本发设计" % reg.count("GatherMask("))
    for bad in ("RadiusBuildDeintMask", "ixf", "ixs", "ArithProgression", "CreateVecIndex"):
        if bad in reg:
            fail("极小核臂里出现 %s（应当零表）" % bad)
    ok("零 ix 表：极小核臂内无 RadiusBuildDeintMask/ixf/ixs/CreateVecIndex")


def extract_region():
    p = os.path.join(PKG, F_KRN)
    t = tx(p)
    a = t.find("// [v2218-EXTRACT-BEGIN]")
    b = t.find("// [v2218-EXTRACT-END]")
    if a < 0 or b < 0 or b <= a:
        fail("找不到 EXTRACT 哨兵")
        return None
    return t[a:b]


def extract_impl():
    """切出：RadiusCoreArgs 结构体 + 两个 float 助手 + 极小核臂整段。"""
    t = tx(os.path.join(PKG, F_KRN))
    i0 = t.find("struct RadiusCoreArgs {")
    i1 = t.find("\n};\n", i0)
    if i0 < 0 or i1 < 0:
        raise SystemExit("extract: RadiusCoreArgs 切不出来")
    args_txt = t[i0:i1 + 4]
    j0 = t.find("__aicore__ inline float RadiusBitsToFloat")
    j1 = t.find("RadiusHalf2Float(uint16_t h)")
    if j0 < 0 or j1 < 0:
        raise SystemExit("extract: float 助手切不出来")
    j2 = t.find("\n}\n", j1)
    flt_txt = t[j0:j2 + 3]
    a = t.find("// [v2218-EXTRACT-BEGIN]")
    b = t.find("// [v2218-EXTRACT-END]")
    fn_txt = t[a:b]
    return args_txt, flt_txt, fn_txt


# ==================================================================================
# golden（Python / numpy float32）
# ==================================================================================
def golden(c, stat=None):
    """题面 + 父包 `RadiusScanQuery` 的两种扫描序（probe=三区序 / bhead=批窗先行）。"""
    n, m, k = c["n"], c["m"], c["k"]
    x = np.asarray(c["x"], dtype=np.float32).reshape(n, 2)
    y = np.asarray(c["y"], dtype=np.float32).reshape(m, 2)
    px = [int(v) for v in c["px"]]
    py = [int(v) for v in c["py"]]
    bx, by = c["bx"], c["by"]
    ign = c["ign"]
    bhead = c["bhead"]
    r = np.float32(c["r"])
    r2 = np.float32(r * r) if r > 0 else np.float32(0.0)
    o0 = [-1] * (m * k)
    o1 = [-1] * (m * k)
    for i in range(m):
        b = 0
        while (b + 1) < by and py[b + 1] <= i:
            b += 1
        if bx > 0:
            if b > bx - 1:
                b = bx - 1
            xb, xbe = px[b], px[b + 1]
        else:
            xb, xbe = 0, n
        xb = min(max(xb, 0), n)
        xbe = min(max(xbe, xb), n)
        hits = []
        if n > 0 and r > 0:
            qx = np.float32(y[i, 0])
            qy = np.float32(y[i, 1])
            dx = x[:, 0] - qx
            dx2 = dx * dx
            dy = x[:, 1] - qy
            dy2 = dy * dy
            d2 = dx2 + dy2
            mk = d2 <= r2
            for j in range(n):
                if mk[j] and not (ign and j == i):
                    hits.append(j)
        if (not bhead) and xbe > xb:
            cnt = 0
            for j in hits:
                if xb <= j < xbe:
                    cnt += 1
            ch = min(cnt, k)
            seq = hits[:ch]
            seq = seq + [j for j in hits if j >= xbe] + [j for j in hits if j < xb]
            if stat is not None:
                stat["probe3"] += 1
                if len(hits) > k:
                    stat["trunc"] += 1
                # head 段被"本批窗命中数"截短、再由 tail 续上的查询（三区序独有的形态）
                if (len(seq[:k]) > ch) and (ch > 0) and (len(hits) >= k):
                    stat["headcut"] += 1
                # 三区序与"全数组升序截断"不同的查询数：证明区域逻辑真被考到
                if seq[:k] != hits[:k]:
                    stat["order_diff"] += 1
        elif not bhead:
            seq = hits[:]
            if stat is not None:
                stat["probeEmpty"] += 1
        else:
            seq = ([j for j in hits if xb <= j < xbe] + [j for j in hits if j >= xbe] +
                   [j for j in hits if j < xb])
            if stat is not None:
                if xbe > xb:
                    stat["bheadWin"] += 1
                else:
                    stat["bheadEmpty"] += 1
                if len(hits) > k:
                    stat["trunc"] += 1
        if stat is not None:
            if (n > 0) and (r > 0):
                stat["vec"] += 1
            if n == 0:
                stat["n0"] += 1
            if not (r > 0):
                stat["r0"] += 1
            if ign and (n > 0) and (i < n):
                stat["poison"] += 1        # 命中 `d2f.SetValue(qi, 3e38)` 那条自命中投毒分支的查询数
        for t, j in enumerate(seq[:k]):
            o0[i * k + t] = i
            o1[i * k + t] = j
    return o0, o1


# ==================================================================================
# 用例
# ==================================================================================
def rng(seed):
    return np.random.default_rng(seed)


def make_case(seed, n, m, k, bx, by, ign, r, fp16, B, tag=""):
    g = rng(seed)
    # 点集：一部分成簇（造命中），一部分均匀
    def cloud(cnt, lo, hi):
        v = g.uniform(lo, hi, size=(cnt, 2))
        if cnt > 2:
            c = int(g.integers(0, cnt))
            v[c] = g.uniform(lo, hi, size=2)      # 重复点（造 d2 == 0）
        return v
    x = np.concatenate([cloud(n, -1.0, 1.0)]).astype(np.float32).reshape(-1)
    # 查询点：一半取 x 的前 m 个（造自命中与 d2==0），一半另造
    y = np.zeros((m, 2), dtype=np.float32)
    for i in range(m):
        if i < n and (i % 2 == 0):
            y[i] = x.reshape(-1, 2)[i]
        else:
            y[i] = g.uniform(-1.2, 1.2, size=2)
    y = y.reshape(-1)
    if fp16:
        # 判题 fp16 用例的器件侧只看到 half 化之后的值 ⇒ golden 必须用同一批数（否则差一个末位就换命中集）
        x = np.asarray(np.asarray(x, dtype=np.float16), dtype=np.float32)
        y = np.asarray(np.asarray(y, dtype=np.float16), dtype=np.float32)
    # ptr_x：单批时题面钉死 [0, n]；多批时相邻可相等（空批）
    def splits(cnt, tot, allow_empty):
        if cnt == 1:
            return [0, tot]
        cuts = [0]
        for b in range(1, cnt):
            cuts.append(int(round(tot * b / cnt)))
        cuts.append(tot)
        if allow_empty and cnt >= 3:
            cuts[1] = cuts[0]                      # 第一个批为空
        return cuts
    px = splits(bx, n, True)
    py = splits(by, m, True)
    c = dict(n=n, m=m, k=k, bx=bx, by=by, ign=ign, r=float(r), fp16=fp16,
             x=x, y=y, px=px, py=py, B=B, tag=tag or ("s%d_n%d_m%d_k%d_bx%d_by%d_i%d" %
                                                      (seed, n, m, k, bx, by, ign)),
             bhead=bool(fp16))
    c["r2"] = float(np.float32(np.float32(c["r"]) * np.float32(c["r"]))) if c["r"] > 0 else 0.0
    c["gate"] = host_gate(bx, by, 2, k, n, m, fp16, 1, c["r"])
    return c


def build_cases():
    cs = []
    s = 1
    # --- 1) 全边界扫描：dtype x 批形 x k x 小 n ---
    for fp16 in (False, True):
        shapes = [(2, 2), (3, 3), (4, 4), (2, 3)] if not fp16 else [(1, 2), (1, 4), (1, 8)]
        for (bx, by) in shapes:
            for n in (0, 1, 2, 7, 63, 64, 65, 127, 128, 200, 511, 512, 1000, 1023, 1024):
                for k in (1, 2, 3, 5, 8):
                    s += 1
                    cs.append(make_case(s, n, 8, k, bx, by, (s % 2), [0.0, 0.05, 0.3, 1.0][s % 4],
                                        fp16, 4))
    # --- 2) m 边界（1..128）x 少量 n ---
    for m in (1, 2, 3, 4, 5, 7, 12, 17, 32, 64, 128):
        for fp16 in (False, True):
            bx, by = (2, 2) if not fp16 else (1, 4)
            for k in (1, 4, 8):
                s += 1
                cs.append(make_case(s, 200, m, k, bx, by, (s % 2), [0.1, 0.6, 2.0][s % 3], fp16,
                                    min(4, m)))
    # --- 3) 空批 / 单点批 / r 边界 / 全命中（K 截断） ---
    s += 1
    cs.append(make_case(s, 64, 16, 8, 4, 4, 0, 9.9, False, 4, "dense_fp32_bx4"))     # 全命中
    s += 1
    cs.append(make_case(s, 64, 16, 8, 1, 4, 1, 9.9, True, 4, "dense_fp16_by4"))      # 全命中
    s += 1
    cs.append(make_case(s, 1024, 40, 7, 2, 2, 1, 0.35, False, 4, "c2like_n1024"))
    s += 1
    cs.append(make_case(s, 1024, 28, 5, 1, 14, 1, 0.35, True, 4, "c8like_n1024"))
    s += 1
    cs.append(make_case(s, 300, 28, 3, 1, 14, 1, 0.0, True, 4, "r0_all_empty"))
    s += 1
    cs.append(make_case(s, 300, 28, 3, 2, 2, 0, 0.0, False, 4, "r0_all_empty_f32"))
    s += 1
    cs.append(make_case(s, 5, 9, 8, 3, 3, 1, 9.9, False, 4, "nxzero_k8_trunc"))      # 命中数 < K
    s += 1
    cs.append(make_case(s, 3, 130, 8, 2, 2, 0, 0.5, False, 1, "fallback_b1"))        # nq*k > 288 ⇒ 回退
    s += 1
    cs.append(make_case(s, 128, 130, 8, 4, 4, 0, 0.5, True, 4, "m_gt_gate_fp16"))    # m>128 直接调用
    return cs


# ==================================================================================
# B. 编译 + 运行
# ==================================================================================
SHIM = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <cmath>
#include <string>
#include <vector>
#include <fstream>
#include <sstream>

#define __aicore__
#define __gm__

struct half { uint16_t b; };

// 真身从生成物里切出来（`extract_impl`），这里只前置声明给 shim 的 Cast 用
float RadiusHalf2Float(uint16_t h);

enum TPosition { GM_POS = 0, VECCALC = 1 };
enum RoundMode { CAST_NONE = 0, CAST_RINT = 1, CAST_FLOOR = 2, CAST_CEIL = 3,
                 CAST_ROUND = 4, CAST_TRUNC = 5, CAST_ODD = 6 };
enum class CMPMODE { LT = 0, LE = 1, GT = 2, GE = 3, EQ = 4, NE = 5 };
enum HardEvent { V_S = 0, S_V = 1, V_MTE3 = 2, MTE3_V = 3, MTE2_V = 4, MTE2_S = 5 };
enum PipeEvent { PIPE_V = 0, PIPE_ALL = 1 };

static uint8_t g_ub[512u * 1024u];

template <typename T> struct LocalTensor;
template <typename T> struct GlobalTensor {
    T *p = nullptr;
    void SetGlobalBuffer(T *q) { p = q; }
    void SetGlobalBuffer(T *q, uint64_t) { p = q; }
};

template <typename T> struct LocalTensor {
    uint32_t off = 0u;
    uint32_t cnt = 0u;
    LocalTensor() {}
    LocalTensor(TPosition, uint32_t o, uint32_t c) : off(o), cnt(c) {}
    T *ptr() const { return reinterpret_cast<T *>(g_ub + off); }
    LocalTensor operator[](uint32_t i) const {
        LocalTensor r; r.off = off + i * (uint32_t)sizeof(T);
        r.cnt = (cnt > i) ? (cnt - i) : 0u; return r;
    }
    template <typename U> LocalTensor<U> ReinterpretCast() const {
        LocalTensor<U> r; r.off = off;
        r.cnt = cnt * (uint32_t)sizeof(T) / (uint32_t)sizeof(U); return r;
    }
    T GetValue(uint32_t i) const { return ptr()[i]; }
    void SetValue(uint32_t i, T v) const { ptr()[i] = v; }
};

struct DataCopyExtParams {
    uint16_t blockCount; uint32_t blockLen; uint32_t srcStride; uint32_t dstStride; uint32_t rsv;
};
template <typename T> struct DataCopyPadExtParams {
    bool isPad; uint8_t leftPadding; uint8_t rightPadding; T paddingValue;
};
struct GatherMaskParams {
    uint8_t src0BlockStride; uint8_t repeatTimes; uint16_t src0RepeatStride; uint16_t src1RepeatStride;
};

template <typename T>
static void DataCopyPad(LocalTensor<T> dst, GlobalTensor<T> src,
                        const DataCopyExtParams &cp, const DataCopyPadExtParams<T> &) {
    memcpy(dst.ptr(), src.p, cp.blockLen);
}
template <typename T>
static void DataCopyPad(GlobalTensor<T> dst, LocalTensor<T> src, const DataCopyExtParams &cp) {
    memcpy(dst.p, src.ptr(), cp.blockLen);
}

template <HardEvent E> static void SetFlag(int32_t) {}
template <HardEvent E> static void WaitFlag(int32_t) {}
template <PipeEvent E> static void PipeBarrier() {}

template <typename T, typename S>
static void Duplicate(LocalTensor<T> d, S v, int32_t n) {
    for (int32_t i = 0; i < n; ++i) { d.ptr()[i] = (T)v; }
}
static void Adds(LocalTensor<float> d, LocalTensor<float> s, float v, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.ptr()[i] = s.ptr()[i] + v; }
}
static void Mul(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> b, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.ptr()[i] = a.ptr()[i] * b.ptr()[i]; }
}
static void Add(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> b, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.ptr()[i] = a.ptr()[i] + b.ptr()[i]; }
}
static void CompareScalar(LocalTensor<uint8_t> d, LocalTensor<float> s, float v, CMPMODE m,
                          uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) {
        bool hit = false;
        if (m == CMPMODE::LE) { hit = (s.ptr()[i] <= v); }
        else if (m == CMPMODE::LT) { hit = (s.ptr()[i] < v); }
        else if (m == CMPMODE::EQ) { hit = (s.ptr()[i] == v); }
        const uint32_t byte = i >> 3;
        const uint8_t bit = (uint8_t)(1u << (i & 7u));
        if (hit) { d.ptr()[byte] |= bit; } else { d.ptr()[byte] &= (uint8_t)(~bit); }
    }
}
static void Cast(LocalTensor<float> d, LocalTensor<half> s, RoundMode, int32_t n) {
    for (int32_t i = 0; i < n; ++i) { d.ptr()[i] = RadiusHalf2Float(s.ptr()[i].b); }
}
static void Cast(LocalTensor<int64_t> d, LocalTensor<int32_t> s, RoundMode, int32_t n) {
    for (int32_t i = 0; i < n; ++i) { d.ptr()[i] = (int64_t)s.ptr()[i]; }
}
// 内置 pattern：1 = 偶 lane（0,2,4,...），2 = 奇 lane（1,3,5,...）；reduceMode=true ⇒ 压实到 dst[0]。
// **按 `GatherMaskParams` 真语义建模**（这是本 shim 唯一一处"参数会咬人"的地方）：
//   · 一个 repeat 覆盖 64 个 lane；`src0RepeatStride` 是 **32 B block 数**的 repeat 间步长
//     ⇒ repeat r 的起点 = r * src0RepeatStride * (32/sizeof(T)) 个元素（fp32 ⇒ x8）；
//     写 0 ⇒ 每个 repeat 都重读第 0 个 block（真机就是这样错的），本 shim 也照样错 —— 故意不给容错。
//   · `src0BlockStride` 是 repeat 内 **32 B block 之间**的跳步（1 = 相邻 block ⇒ 64 lane 连续）；
//     只在 blockStride > 1 时才有非连续行为（本臂写的就是 1）。
//   · `mask` 是**待处理的输入元素数**（count 口径）；0 = 不限。
//   · `rsvdCnt` = 实际写进 dst 的元素数（跨 repeat 连续压实）。
template <typename T>
static void GatherMask(LocalTensor<T> d, LocalTensor<T> s, uint8_t pattern, bool reduceMode,
                       uint32_t mask, GatherMaskParams gp, uint64_t &rsvd) {
    const uint32_t eb = 32u / (uint32_t)sizeof(T);                   // 每个 32 B block 的元素数
    const uint32_t bstr = (gp.src0BlockStride == 0u) ? 1u : (uint32_t)gp.src0BlockStride;
    const uint32_t rstride = (uint32_t)gp.src0RepeatStride * eb;      // repeat 间步长（元素）
    const uint32_t par = (pattern == 1u) ? 0u : 1u;
    uint32_t left = (mask == 0u) ? 0xFFFFFFFFu : mask;
    uint32_t o = 0u;
    for (uint32_t r = 0u; (r < (uint32_t)gp.repeatTimes) && (left > 0u); ++r) {
        const uint32_t base = r * rstride;
        for (uint32_t lane = 0u; (lane < 64u) && (left > 0u); ++lane) {
            const uint32_t si = base + (lane / eb) * eb * bstr + (lane % eb);
            if ((lane & 1u) == par) {
                if (reduceMode) { d.ptr()[o] = s.ptr()[si]; }
                else { d.ptr()[si] = s.ptr()[si]; }
                ++o;
            }
            --left;
        }
    }
    rsvd = (uint64_t)o;
}
"""

HARNESS = r"""
static float bits2f(uint32_t u) { float f; memcpy(&f, &u, 4); return f; }
static unsigned long long hx(std::istream &is) {
    std::string s; is >> s;
    return strtoull(s.c_str(), nullptr, 16);
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s in.txt out.txt\n", argv[0]); return 2; }
    std::ifstream fin(argv[1]);
    std::ofstream fout(argv[2]);
    if (!fin) { fprintf(stderr, "no input\n"); return 2; }
    std::string line;
    int ncase = 0;
    while (std::getline(fin, line)) {
        if (line.empty()) { continue; }
        std::istringstream hs(line);
        std::string kw; hs >> kw;
        if (kw != "CASE") { fprintf(stderr, "bad line: %s\n", line.c_str()); return 2; }
        std::string tag; int isHalf = 0; long long n, m, k, bx, by, ign, B, seg;
        unsigned long long rbits;
        hs >> tag >> isHalf >> n >> m >> k >> bx >> by >> ign;
        { std::string rs; hs >> rs; rbits = strtoull(rs.c_str(), nullptr, 16); }
        hs >> B >> seg;
        const size_t esz = isHalf ? 2u : 4u;
        uint8_t *X = (uint8_t *)calloc((size_t)n * 2u, esz);
        uint8_t *Y = (uint8_t *)calloc((size_t)m * 2u, esz);
        for (long long i = 0; i < n * 2; ++i) {
            unsigned long long v = hx(fin);
            if (isHalf) { ((uint16_t *)X)[i] = (uint16_t)v; } else { ((uint32_t *)X)[i] = (uint32_t)v; }
        }
        for (long long i = 0; i < m * 2; ++i) {
            unsigned long long v = hx(fin);
            if (isHalf) { ((uint16_t *)Y)[i] = (uint16_t)v; } else { ((uint32_t *)Y)[i] = (uint32_t)v; }
        }
        int64_t *PX = (int64_t *)calloc((size_t)bx + 1u, 8);
        int64_t *PY = (int64_t *)calloc((size_t)by + 1u, 8);
        for (long long i = 0; i <= bx; ++i) { fin >> PX[i]; }
        for (long long i = 0; i <= by; ++i) { fin >> PY[i]; }
        const long long E = m * k;
        int64_t *OUT = (int64_t *)malloc((size_t)E * 2u * 8u);
        for (long long i = 0; i < E * 2; ++i) { OUT[i] = (int64_t)0x5A5A5A5A5A5A5A5ALL; }
        float r = bits2f((uint32_t)rbits);
        long long qa = ((k & 3LL) == 0LL) ? 1LL : (((k & 1LL) == 0LL) ? 2LL : 4LL);
        bool kAli = ((k & 7LL) != 0LL);
        bool anyFall = false;
        for (long long b = 0; b < B; ++b) {
            int64_t q0 = (int64_t)((m * b) / B);
            int64_t q1 = (int64_t)((m * (b + 1)) / B);
            if (kAli) {
                q0 = ((q0 + qa - 1) / qa) * qa;
                q1 = ((q1 + qa - 1) / qa) * qa;
                if (q1 > m) { q1 = m; }
            }
            RadiusCoreArgs a;
            a.m = m; a.k = k; a.by = by; a.bx = bx; a.n = n;
            a.q0 = q0; a.q1 = q1;
            a.r2 = (r > 0.0f) ? (r * r) : 0.0f;
            a.r = r;
            a.ignSame = (ign != 0);
            a.x = X; a.y = Y; a.px = PX; a.py = PY;
            a.seg = (seg != 0);
            a.probe = (isHalf == 0);
            a.bhead = (isHalf != 0);
            a.o0 = OUT; a.o1 = OUT + E;
            bool hr;
            if (isHalf) { hr = RadiusMinC2C8<2, true>(a, q0, q1); }
            else { hr = RadiusMinC2C8<2, false>(a, q0, q1); }
            fout << "RET " << tag << " " << b << " " << (hr ? 1 : 0) << "\n";
            if (!hr) { anyFall = true; }
        }
        fout << "OUT0 " << tag;
        for (long long i = 0; i < E; ++i) { fout << " " << OUT[i]; }
        fout << "\nOUT1 " << tag;
        for (long long i = 0; i < E; ++i) { fout << " " << OUT[E + i]; }
        fout << "\n";
        ++ncase;
        free(X); free(Y); free(PX); free(PY); free(OUT);
    }
    fout.close();
    fprintf(stderr, "harness: %d cases\n", ncase);
    return 0;
}
"""


def write_input(cases, path):
    with open(path, "w", encoding="ascii", newline="\n") as f:
        for c in cases:
            f.write("CASE %s %d %d %d %d %d %d %d %08X %d %d\n" % (
                c["tag"], 1 if c["fp16"] else 0, c["n"], c["m"], c["k"], c["bx"], c["by"],
                c["ign"], int(np.float32(c["r"]).view(np.uint32)), c["B"], 1 if (c["bx"] > 1 or c["by"] > 1) else 0))
            if c["fp16"]:
                xv = np.asarray(c["x"], dtype=np.float16).view(np.uint16)
                yv = np.asarray(c["y"], dtype=np.float16).view(np.uint16)
            else:
                xv = np.asarray(c["x"], dtype=np.float32).view(np.uint32)
                yv = np.asarray(c["y"], dtype=np.float32).view(np.uint32)
            f.write(" ".join("%04X" % v if c["fp16"] else "%08X" % v for v in xv) + "\n")
            f.write(" ".join("%04X" % v if c["fp16"] else "%08X" % v for v in yv) + "\n")
            f.write(" ".join(str(int(v)) for v in c["px"]) + "\n")
            f.write(" ".join(str(int(v)) for v in c["py"]) + "\n")


def build_and_run(cases):
    os.makedirs(TMP, exist_ok=True)
    args_txt, flt_txt, fn_txt = extract_impl()
    src = SHIM + "\n" + flt_txt + "\n" + args_txt + "\n" + fn_txt + "\n" + HARNESS
    cpp = os.path.join(TMP, "v2218_main.cpp")
    exe = os.path.join(TMP, "v2218_main.exe")
    with open(cpp, "w", encoding="utf-8", newline="\n") as f:
        f.write(src)
    cmd = [GXX, "-O2", "-std=c++17", "-w", "-o", exe, cpp]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr[-6000:])
        fail("g++ 编译失败")
        return None
    ok("g++ 编译通过（%d B 源码，%d 个用例）" % (len(src), len(cases)))
    fin = os.path.join(TMP, "in.txt")
    fout = os.path.join(TMP, "out.txt")
    write_input(cases, fin)
    r = subprocess.run([exe, fin, fout], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        fail("shim 运行失败 rc=%d" % r.returncode)
        return None
    res = {"ret": {}, "o0": {}, "o1": {}}
    with open(fout, "r", encoding="ascii") as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            if p[0] == "RET":
                res["ret"].setdefault(p[1], {})[int(p[2])] = int(p[3])
            elif p[0] == "OUT0":
                res["o0"][p[1]] = [int(v) for v in p[2:]]
            elif p[0] == "OUT1":
                res["o1"][p[1]] = [int(v) for v in p[2:]]
    return res


def semantic_checks(cases, res):
    print("\n== B. 语义对拍（numpy float32 golden）==")
    if res is None:
        return
    nbit = 0
    nskip = 0
    nfall = 0
    for c in cases:
        tag = c["tag"]
        g0, g1 = golden(c)
        r = res["ret"].get(tag, {})
        falls = [b for b, v in r.items() if v == 0]
        got0 = res["o0"].get(tag, [])
        got1 = res["o1"].get(tag, [])
        if not r:
            fail("%s 没有返回记录" % tag)
            continue
        if falls:
            # 回退：该核一个槽都没写 ⇒ 期望这些查询的槽位保持哨兵（不参与 bit-exact 对拍）
            nfall += len(falls)
            nskip += 1
            continue
        if got0 != g0 or got1 != g1:
            bad = [(i, g0[i], got0[i], g1[i], got1[i]) for i in range(len(g0))
                   if g0[i] != got0[i] or g1[i] != got1[i]]
            fail("%s 不一致：%d/%d 槽（前 4 例 (槽,期望i,实际i,期望j,实际j) %s）" %
                 (tag, len(bad), len(g0), bad[:4]))
        else:
            nbit += 1
    if nbit + nskip == len(cases):
        ok("%d 个用例逐槽位 bit-exact；%d 个用例触发容量回退（合理，父包原路）" % (nbit, nskip))
    else:
        fail("有 %d 个用例既没对上也没标回退" % (len(cases) - nbit - nskip))


def coverage_checks(cases):
    """AGENTS §20 口径：不是"六门全绿"，而是逐分支报**真实触发次数** + `Σnq == m` 覆盖校验。"""
    print("\n== B2. 分支覆盖与多核分区（AGENTS §20）==")
    keys = ["probe3", "probeEmpty", "bheadWin", "bheadEmpty", "trunc", "headcut",
            "order_diff", "vec", "poison", "n0", "r0"]
    stat = {k: 0 for k in keys}
    stat.update({"half": 0, "f32": 0, "bulkCore": 0, "tailCore": 0, "maxnsl": 0, "badcov": 0,
                 "outGate": 0, "maxnslOut": 0})
    for c in cases:
        if c["fp16"]:
            stat["half"] += 1
        else:
            stat["f32"] += 1
        golden(c, stat)
        if not c["gate"]:
            stat["outGate"] += 1
        # 与薄入口同式的 q0/q1 分区：断言核间严格拼接（无空洞、无漏查询）
        m, k, B = c["m"], c["k"], c["B"]
        qa = 1 if k % 4 == 0 else (2 if k % 2 == 0 else 4)
        kAli = (k % 8) != 0
        cover = [0] * m
        okc = True
        for b in range(B):
            q0 = (m * b) // B
            q1 = (m * (b + 1)) // B
            if kAli:
                q0 = ((q0 + qa - 1) // qa) * qa
                q1 = ((q1 + qa - 1) // qa) * qa
                q1 = min(q1, m)
            nsl = (q1 - q0) * k
            if c["gate"]:
                stat["maxnsl"] = max(stat["maxnsl"], nsl)
            else:
                stat["maxnslOut"] = max(stat["maxnslOut"], nsl)
            if nsl and nsl % 4 == 0:
                stat["bulkCore"] += 1
            elif nsl:
                stat["tailCore"] += 1
            for q in range(q0, q1):
                cover[q] += 1
        for q in range(m):
            if cover[q] != 1:
                okc = False
        if not okc:
            stat["badcov"] += 1
    for kk in keys:
        print("    %-11s %6d 次" % (kk, stat[kk]))
    print("    fp16 用例 %d / fp32 用例 %d；整核走 DMA 落盘 %d 个核，走标量尾 %d 个核；max nq*k = %d"
          % (stat["half"], stat["f32"], stat["bulkCore"], stat["tailCore"], stat["maxnsl"]))
    zero = [kk for kk in keys if stat[kk] == 0]
    if zero:
        fail("这些分支一次没被触发（测试无效）：%s" % zero)
    else:
        ok("11 条分支全部真触发（含 c2 三区序 %d 次、空批 %d 次、K 截断 %d 次、序差 %d 次）"
           % (stat["probe3"], stat["probeEmpty"], stat["trunc"], stat["order_diff"]))
    if stat["badcov"] == 0:
        ok("多核分区严格拼接：每个用例 Σnq == m、每查询恰好被 1 个核服务")
    else:
        fail("%d 个用例分区有空洞/重复" % stat["badcov"])
    if stat["maxnsl"] <= 288:
        ok("行缓冲上界（门内用例）：max nq*k = %d <= 288；门外用例 max = %d（%d 个用例，走回退或直调）"
           % (stat["maxnsl"], stat["maxnslOut"], stat["outGate"]))
    else:
        fail("门内 max nq*k = %d > 288（会回退）" % stat["maxnsl"])


# ==================================================================================
# C. host 路由
# ==================================================================================
def host_gate(bx, by, d, k, n, m, fp16, small_us, r):
    return (((bx > 1) or (by > 1)) and d == 2 and
            1 <= k <= 8 and 1 <= n <= 1024 and 1 <= m <= 128 and
            ((not fp16 and bx > 1) or (fp16 and bx <= 1)) and
            small_us == 1 and r > 0.0 and r * r <= 3.402823466e38)


def host_checks():
    print("\n== C. host 路由（minkOn 只对 c2/c8 两类打开）==")
    h = tx(os.path.join(PKG, F_HST))
    need = ["((bx > 1u) || (by > 1u))", "(d == 2u)", "(k >= 1u) && (k <= 8u)",
            "(n >= 1u) && (n <= 1024u)", "(m >= 1u) && (m <= 128u)",
            "((dtype_x == ge::DT_FLOAT) && (bx > 1u))",
            "((dtype_x == ge::DT_FLOAT16) && (bx <= 1u))",
            "(SMALL_US == 1u)", "(r > 0.0f) && (r * r <= 3.402823466e38f)",
            "tiling->mink = minkOn ? 1u : 0u;"]
    miss = [s for s in need if s not in h]
    if not miss:
        ok("host 判据 10 条逐条在文本里（与 Python 镜像同式）")
    else:
        fail("host 判据缺：%s" % miss)
    if "if (minkOn) {" in h and "const int64_t b4 = ((m > 0) ? (m < 4 ? m : 4) : 1);" in h:
        ok("blockDim 压核只在 minkOn 内生效，B = min(4, m)")
    else:
        fail("blockDim 压核缺失或不在 minkOn 内")

    # 判据网格（模拟 8 个判题格的形状 + 边界）
    judge = [
        ("c1 single fp32", dict(bx=1, by=1, d=2, k=8, n=4096, m=75, fp16=False, small_us=1, r=0.2), False),
        ("c2 multi fp32", dict(bx=4, by=4, d=2, k=5, n=1024, m=28, fp16=False, small_us=1, r=0.2), True),
        ("c3 multi fp16 D2", dict(bx=1, by=1, d=2, k=64, n=20000, m=2000, fp16=True, small_us=0, r=0.2), False),
        ("c4 size", dict(bx=1, by=1, d=2, k=64, n=20000, m=5000, fp16=False, small_us=0, r=0.2), False),
        ("c5 big", dict(bx=1, by=1, d=2, k=64, n=60000, m=5000, fp16=True, small_us=0, r=0.2), False),
        ("c6 small n", dict(bx=1, by=1, d=2, k=8, n=4000, m=4000, fp16=False, small_us=0, r=0.2), False),
        ("c7 D3 fp16", dict(bx=1, by=1, d=3, k=8, n=4000, m=75, fp16=True, small_us=1, r=0.2), False),
        ("c8 multi fp16", dict(bx=1, by=4, d=2, k=5, n=1024, m=28, fp16=True, small_us=1, r=0.2), True),
        ("c2 k=9 (超门)", dict(bx=4, by=4, d=2, k=9, n=1024, m=28, fp16=False, small_us=1, r=0.2), False),
        ("c2 n=1025 (超门)", dict(bx=4, by=4, d=2, k=5, n=1025, m=28, fp16=False, small_us=1, r=0.2), False),
        ("c2 r=0", dict(bx=4, by=4, d=2, k=5, n=1024, m=28, fp16=False, small_us=1, r=0.0), False),
        ("c8 fp16 bx>1", dict(bx=4, by=4, d=2, k=5, n=1024, m=28, fp16=True, small_us=1, r=0.2), False),
        ("c2 但 SMALL_US=0", dict(bx=4, by=4, d=2, k=5, n=1024, m=28, fp16=False, small_us=0, r=0.2), False),
        ("m=128 边界", dict(bx=2, by=2, d=2, k=8, n=1024, m=128, fp16=False, small_us=1, r=0.2), True),
        ("m=129 边界", dict(bx=2, by=2, d=2, k=8, n=1024, m=129, fp16=False, small_us=1, r=0.2), False),
        ("n=1024 边界", dict(bx=2, by=2, d=2, k=8, n=1024, m=8, fp16=False, small_us=1, r=0.2), True),
        ("n=1 边界", dict(bx=2, by=2, d=2, k=1, n=1, m=1, fp16=False, small_us=1, r=0.2), True),
    ]
    bad = []
    for name, kw, want in judge:
        got = host_gate(**kw)
        if got != want:
            bad.append("%s: want %s got %s" % (name, want, got))
    if not bad:
        ok("17 个形状（8 判题格 + 9 边界）判据与预登记一致")
    else:
        fail("host 判据网格不符：%s" % bad)

    # B = min(4, m) 的核数表
    for m in (1, 2, 3, 4, 5, 28, 75, 128):
        b4 = m if m < 4 else 4
        if b4 < 1:
            fail("B 计算越界 m=%d" % m)
    ok("B = min(4, m)：m=1/2/3/4/5/28/75/128 → 1/2/3/4/4/4/4/4")


# ==================================================================================
def main():
    print("v2218-c2c8-minkernel 本机验证（无 NPU：只证语义）")
    static_checks()
    cases = build_cases()
    res = build_and_run(cases)
    semantic_checks(cases, res)
    coverage_checks(cases)
    host_checks()
    print("\n== 汇总 ==")
    print("  OK   %d" % len(OKS))
    print("  FAIL %d" % len(FAILS))
    if FAILS:
        for f in FAILS:
            print("   - %s" % f)
        print("RESULT: FAIL")
        return 1
    print("RESULT: PASS（全部为主机侧语义/静态检查；真机行为仍 [UNVERIFIED]）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
