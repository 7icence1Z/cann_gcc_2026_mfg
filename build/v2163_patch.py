# -*- coding: utf-8 -*-
"""v2163-us4-clean 生成器：从 v2136-c2-thin-unlock 复制，只加"零副作用三刀"。

刀 1 彻底不做（零 `Or<uint16_t>`、零 int32 尾链、`ixf/tmpf/cS/qvi` 全保持 v2136 原样）。
本脚本一次性执行；所有替换都有锚点断言，锚点不中就报错退出、不落盘。
"""
import io, os, shutil, hashlib, sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "ops", "radius", "v2136-c2-thin-unlock")
DST = os.path.join(ROOT, "ops", "radius", "v2163-us4-clean")
BASE_MD5 = "f1c4236dce5f6642a1446dedff3938a3"
K = "op_kernel/radius.cpp"

# ---------- 1. 复制整包 ----------
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
src_k = os.path.join(SRC, K)
md5 = hashlib.md5(io.open(src_k, "rb").read()).hexdigest()
assert md5 == BASE_MD5, "父包 md5 不符：%s" % md5
print("[copy] v2136 -> v2163-us4-clean  OK  (父包 md5 %s)" % md5)

raw = io.open(os.path.join(DST, K), "rb").read()
assert b"\r\n" not in raw
L = raw.decode("utf-8").split("\n")


def ln(n):
    """1-based 行文本"""
    return L[n - 1]


# ---------- 2. 编辑表（先断言锚点，再自下而上落盘）----------
# (起行, 止行(含), 新行列表, 锚点断言列表)
E = []

# --- E1 [刀 3b] `mkp` 掩码表整段初始化提到 `MTE2_V` 之前，并整段跳过 `kk%8==0` ---
E.append((2489, 2488, [                                   # 纯插入：止行 = 起行-1
    '    //   ===== [v2163 · 刀 3b] `mkp` 掩码表的整段初始化提前到 `MTE2_V` 之前 ⇒ 与在飞的 x/y DMA 重叠 =====',
    '    //   原来它落在「整批收紧之后」的关键路径上，白排干 V→S 与 S→V 各一次；提前后这四次排干藏在 DMA 影子里。',
    '    //   并且 `kk % 8 == 0 ⇒ kk8 == kk` ⇒ 走上方的早退快路、掩码表一次都不用 ⇒ 这一支整段跳过（c1/c7/c2 全免）。',
    '    const uint32_t prow  = (uint32_t)(kk8 >> 3);                 // 每行掩码字节数 = kk8/8',
    '    const uint8_t  lastb = (uint8_t)((1u << ((uint32_t)kk & 7u)) - 1u);',
    '    if ((kk & 7) != 0) {',
    '        Duplicate(mkpi, (int32_t)-1, 32u);',
    '        SetFlag<HardEvent::V_S>(0);        // [v2098] V(掩码初值) → S(逐行改写末字节)',
    '        WaitFlag<HardEvent::V_S>(0);',
    '        for (uint32_t r = 0; r < (uint32_t)nq; ++r) {',
    '            mkp.SetValue(r * prow + prow - 1u, lastb);',
    '        }',
    '        SetFlag<HardEvent::S_V>(0);        // [v2098] S(掩码) → V(`GatherMask` 读掩码)',
    '        WaitFlag<HardEvent::S_V>(0);',
    '    }',
], ["SetFlag<HardEvent::MTE2_V>(0);"]))

# --- E2 [刀 3b 尾] 删掉原位置的同一段（prow/lastb 声明随之上移）---
E.append((2825, 2834, [
    '    //   ===== [v2163 · 刀 3b] `mkp`（含 `prow`/`lastb`）已整段上移到 `MTE2_V` 之前，此处不再重复 =====',
], ["const uint32_t prow  = (uint32_t)(kk8 >> 3);", "WaitFlag<HardEvent::S_V>(0);"]))

# --- E3 [刀 2c] `px/py` GM 标量读按窗号缓存：新增三个缓存变量 ---
E.append((2570, 2570, [
    '    int64_t scB = 0;',
    '    //   [v2163 · 刀 2c] `px/py` 是 GM 标量读（≈73 cycle/次）：按窗号 `scB` 缓存，同窗多个查询只读一次',
    '    int64_t scBc = -1;                    // 缓存键 = 窗号；-1 = 未缓存',
    '    int64_t xbc  = 0;                     // 缓存的 `px[scB]`',
    '    int64_t xbec = 0;                     // 缓存的 `px[scB + 1]`',
], ["int64_t scB = 0;"]))

# --- E4 [刀 2c] 初始窗号赋值处同步失效缓存 ---
E.append((2578, 2578, [
    '        scB = lo2;',
    '        scBc = -1;                        // [v2163 · 刀 2c] 窗号被重定位 ⇒ 缓存失效',
], ["scB = lo2;"]))

# --- E5 [刀 2a] `segA` 预填合并成整批一次（父包每查询一次）---
E.append((2650, 2649, [
    '        if (segA) {',
    '            //   [v2163 · 刀 2a] 整批一次预填（父包是每查询一次，共 `rem` 次）：',
    '            //   起址 `q0*kk8`、长度 `rem*kk8i` 都是 8 的倍数 ⇒ 32 B 写粒度结构性对齐（float 8 lane = 32 B）。',
    '            Duplicate(cS[(uint32_t)(q0 * kk8)], -1.0f, (uint32_t)(rem * kk8i));',
    '        }',
], ["for (int32_t t = 0; t < rem; ++t) {"]))

# --- E6 [刀 2a] 删掉 `segA` 支里的逐查询预填（已合并到上面）---
E.append((2656, 2661, [
    '            if (!segA) {',
    '                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）',
    '            }',
], ["if (!segA) {", "Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);"]))

# --- E7 [刀 4] 尾部 WAR 屏障条件化：只有还有下一批时才要 ---
E.append((2677, 2677, [
    '        if (q0 + (int64_t)Tb < qseg) {',
    '            PipeBarrier<PIPE_V>();                   // [v2163 · 刀 4] 只有还有下一批时才要这道 WAR 屏障',
    '        }',
], ["PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）"]))

# --- E8 [刀 2c] 窗号定位改为走缓存 ---
E.append((2709, 2721, [
    '        for (int32_t t = 0; t < rem; ++t) {',
    '            const int64_t qi = qs0 + q0 + (int64_t)t;',
    '            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }   // 与标量支 L3263 同式',
    '            if (scB >= a.bx) { scB = a.bx - 1; }   // 与标量支 L3276 同式（host 已保证 bx >= 1）',
    '            if (scB != scBc) { scBc = scB; xbc = a.px[scB]; xbec = a.px[scB + 1]; }',
    '            const int64_t xb  = xbc;',
    '            const int64_t xbe = xbec;',
], ["const int64_t qi = qs0 + q0 + (int64_t)t;", "xbe = a.px[scB + 1];"]))

# --- E9 [刀 2b] 发布行：`alOK` 门 + 三段向量 `Adds`（float 纯拷贝），否则退回父包标量链 ---
E.append((2745, 2766, [
    '            const int64_t cW = (xbe > xb) ? (nAC - nA) : 0;   // 窗内命中数',
    '            const int64_t ch = (cW < kk) ? cW : kk;',
    '            const int64_t s0 = (xbe > xb) ? nAC : nA;',
    '            int64_t nb = (H > s0) ? (H - s0) : 0;',
    '            if (nb > kk - ch) { nb = kk - ch; }',
    '            int64_t nc = ((nA > 0) && (kk - ch - nb > 0)) ? nA : 0;',
    '            if (nc > kk - ch - nb) { nc = kk - ch - nb; }',
    '            //   [v2163 · 刀 2b] 32 B 结构性对齐门：三段（head / 第二段 / tail）的**起址与长度**都是 8 的倍数时，',
    '            //   一条 `Adds`（纯拷贝，float）逐段等价替换父包的逐槽 `SetValue`；否则整段退回父包标量链。',
    '            //   `alOK` 成立时每段的 32 B 落盘粒度与段边界逐个重合 ⇒ 零溢出，不需要任何兜底擦洗。',
    '            const bool alOK = ((ch & 7) == 0) && ((nb & 7) == 0) && ((nc & 7) == 0) &&',
    '                              ((s0 & 7) == 0) && ((rowOff & 7u) == 0u);',
    '            if (alOK) {',
    '                if (ch > 0) { Adds(cS[rowOff], d2[base], 0.0f, (int32_t)ch); }',
    '                if (nb > 0) { Adds(cS[rowOff + (uint32_t)ch], d2[base + (uint32_t)s0], 0.0f, (int32_t)nb); }',
    '                if (nc > 0) { Adds(cS[rowOff + (uint32_t)(ch + nb)], d2[base], 0.0f, (int32_t)nc); }',
    '            } else {',
    '                int64_t nSl = 0;',
    '                int64_t s = 0;',
    '                for (s = 0; s < ch; ++s) { cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s)); ++nSl; }',
    '                s = s0;',
    '                while (s < H && nSl < kk) { cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s)); ++s; ++nSl; }',
    '                s = 0;',
    '                while (s < nA && nSl < kk) { cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s)); ++s; ++nSl; }',
    '            }',
], ["int64_t nSl = 0;", "while (s < nA && nSl < kk) {"]))

# ---------- 3. 断言 + 自下而上落盘 ----------
for (a, b, new, anchors) in E:
    if b >= a:
        block = [L[i - 1] for i in range(a, b + 1)]
    else:
        block = [L[a - 1]]          # 纯插入：锚点取落点那一行
    if not anchors:
        raise SystemExit("锚点缺失 @%d" % a)
    for an in anchors:
        if not any(an in x for x in block):
            raise SystemExit("锚点不中 @L%d-%d：%r\n实际块：\n%s" % (a, b, an, "\n".join(block[:4])))
for (a, b, new, anchors) in sorted(E, key=lambda e: -e[0]):
    if b >= a:
        L[a - 1:b] = new
    else:
        L[a - 1:a - 1] = new

out_k = os.path.join(DST, K)
txt = "\n".join(L)
txt = txt.replace("\r\n", "\n")
io.open(out_k, "w", encoding="utf-8", newline="\n").write(txt)
print("[write] %s  %d B  %d 行" % (K, len(txt.encode("utf-8")), len(L)))

# ---------- 4. 自检 ----------
raw2 = io.open(out_k, "rb").read()
assert b"\r\n" not in raw2, "CRLF 未清零"
s = raw2.decode("utf-8")
for bad, why in (("Or(", "刀 1 残留"), ("qvi", "刀 1 残留"), ("fti", "刀 1 残留"),
                 ("o0i.template ReinterpretCast<uint16_t>", "刀 1 残留"),
                 ("Adds(o1i", "刀 1 残留"), ("tmpi[", "刀 1 残留")):
    assert bad not in s, "自检失败：%s（%s）" % (bad, why)
for must in ("alOK", "xbc", "scBc", "刀 3b", "刀 4", "刀 2b", "刀 2a", "刀 2c"):
    assert must in s, "缺少 %s" % must
print("[self] 零 Or/uint16、零 qvi/fti、CRLF=0  OK")

tot = 0
for root, _, fs in os.walk(DST):
    for f in fs:
        p = os.path.join(root, f)
        r = io.open(p, "rb").read()
        assert b"\r\n" not in r, "CRLF: " + p
        tot += len(r)
        print("   %-42s %9d B  %s" % (os.path.relpath(p, DST), len(r), hashlib.md5(r).hexdigest()[:8]))
print("[size] 4 上传文件合计 ≠ 本值（含 NOTES.md）；上传 3 头/宿主 + kernel 见上")
