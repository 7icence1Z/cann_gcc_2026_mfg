# -*- coding: utf-8 -*-
# v1830-one：两趟（数桶 + 落位）→ **一趟**（定长段 cap + 溢出闸 20）
#
# 为什么：两趟建表 = 2 × NB1 × 块数 × 2 op ⇒ n=4400/NB1=64/9 块 ⇒ 23 731 cycle/核 = 1.58× F5′(15 000) ⇒ 判负。
#   单遍 ⇒ 11 866 = 0.79× F5′（与 lead 的 64×9×2×10.3 逐格同）。
#
# 定长段的三个前提（缺一条就会越界或写错）：
#   ① 桶 b 的槽 = [b·cap, b·cap + fill[b]) ⇒ 起点是纯算术 `cap*b`，**查询侧 0 次基址表读**；
#   ② `cap` 必须盖住最挤的那个桶：均值 n/NB1、二项 √(n/NB1) ⇒ 1.5·n/NB1 + 16 留 ~5σ；
#   ③ 万一还溢出：**跳过该桶的写**（绝不越界）+ 闸 20 + `return false` 退回父包。
#   桶内"没填满的尾巴"（[fill[b], cap)）由 `Duplicate(Sid, 4n, nmem)` 的毒值覆盖 ⇒ 白扫但不命中。
#
# 另：bbox 采样 16 lane ⇒ 4 lane（128 样本），把"点在 bbox 外被钳到端桶"的尾巴从 p90=464 压下来。
import io

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'
s = io.open(SRC, encoding='utf-8', newline='').read()

# ---------- 1) nmem → 定长段 cap / tot / nmem ----------
old = (
    '    // 点平面 + 三张排序数组的总长：`n + 8·NB1`（桶间对齐缝上界，见闸 17）+ 64（64 对齐读的松弛），\n'
    '    //   再上取整到 64 的倍数 ⇒ `off + al2 ≤ last + 63 ≤ nmem` 成立（命题 3 的边界）。\n'
    '    //   ⚠️ 随 `NB1` 增长必须重算：NB1=24 ⇒ +256；NB1=64 ⇒ +576。\n'
    '    const int64_t nmem = ((n + 8 * (int64_t)NB1 + 64 + 63) / 64) * 64;')
new = (
    '    // ---- 定长段（单遍建表的前提）----\n'
    '    //   `cap` = 每桶固定槽数。均值 n/NB1、二项标准差 √(n/NB1) ⇒ 取 1.5·n/NB1 + 16 留 ~5σ。\n'
    '    //   `tot` = 定长段总槽 = NB1·cap；`nmem` = tot + 64 再上取整到 64（`off + al2 ≤ last+63 ≤ nmem`）。\n'
    '    //   ⚠️ 三处一起改：`cap` 变 ⇒ `tot`、`nmem`、闸 16 的 UB 预算全变（n=4400/NB1=64 ⇒ cap 120、tot 7680、nmem 7744）。\n'
    '    //   ⚠️ 定长段只在桶分布大致均匀时成立；本包用"全 512 lane 里每 4 lane 采一个"的 bbox（128 样本，期望覆盖 98.4% 量程）\n'
    '    //      把钳位质量压到 ~0.8%/侧 ⇒ 最挤那桶 ≈ 均值 + 5σ 之内。真的溢出由闸 20 兜（不越界，退回父包）。\n'
    '    const int32_t cap  = (int32_t)((((int64_t)n * 3 / 2) / (int64_t)NB1 + 16 + 7) / 8 * 8);\n'
    '    const int64_t tot  = (int64_t)NB1 * (int64_t)cap;\n'
    '    const int64_t nmem = ((tot + 64 + 63) / 64) * 64;')
assert s.count(old) == 1
s = s.replace(old, new, 1)

# ---------- 2) bbox 采样 16 lane ⇒ 4 lane ----------
old_s = '            for (int32_t t = 0; t < (int32_t)QCH; t += 16) {'
new_s = '            for (int32_t t = 0; t < (int32_t)QCH; t += 4) {   // 128 样本（原 32）：期望覆盖 98.4% 量程'
assert s.count(old_s) == 1
s = s.replace(old_s, new_s, 1)

# 采样密了 4 倍 ⇒ 外扩从 1.10 收到 1.04（bbox 越紧，桶分布越均匀、端桶钳位质量越小）
old_wd = (
    '    {   // 32 点采样必然低估真实范围：以样本中点为心外扩到 1.10 倍（界外点由两侧同一个 Maxs/Mins 夹紧）\n'
    '        const float c0s = 0.5f * (xminS + xmaxS);\n'
    '        const float w0s = xmaxS - xminS;\n'
    '        if (w0s > 0.0f) {\n'
    '            xminS = c0s - 0.55f * w0s;\n'
    '            xmaxS = c0s + 0.55f * w0s;\n'
    '        }\n'
    '    }')
new_wd = (
    '    {   // 128 点采样仍会略低估真实范围：以样本中点为心外扩到 1.04 倍（界外点由两侧同一个 Maxs/Mins 夹紧）\n'
    '        //   ⚠️ 外扩倍数直接定"被钳到端桶的质量"：1.10 倍（32 样本）时实测 `win` p90 到 464（端桶夹住一大坨）；\n'
    '        //      bbox 被两侧同步夹紧 ⇒ **语义与倍数无关**，倍数只影响桶分布均匀度与定长段的 `cap` 余量。\n'
    '        const float c0s = 0.5f * (xminS + xmaxS);\n'
    '        const float w0s = xmaxS - xminS;\n'
    '        if (w0s > 0.0f) {\n'
    '            xminS = c0s - 0.52f * w0s;\n'
    '            xmaxS = c0s + 0.52f * w0s;\n'
    '        }\n'
    '    }')
assert s.count(old_wd) == 1
s = s.replace(old_wd, new_wd, 1)

# ---------- 3) 删掉整段数桶循环 ----------
i0 = s.index('    // ===== 循环 2：数桶（每桶多少个点；只要计数，不看落位）=====')
i1 = s.index('    // ===== 循环 3：落位')
dead = s[i0:i1]
assert dead.count('CompareScalar') == 1 and len(dead) < 1400, (len(dead), dead.count('CompareScalar'))
s = s[:i0] + s[i1:]

# ---------- 4) 基址块 → 定长段头 ----------
old_b = (
    '    // ===== 循环 3：落位（一趟压实；每桶起点按 8 对齐算出来，桶间接 8 对齐的缝由毒值填）=====\n'
    '    int32_t basv[NB1 + 1];\n'
    '    int32_t tot = 0;\n'
    '    for (int32_t b = 0; b < (int32_t)NB1; ++b) {\n'
    '        basv[b] = tot;\n'
    '        tot = tot + ((cntb[b] + 7) / 8) * 8;      // 桶容量取 8 的倍数 ⇒ 32 B 写粒度不踩隔壁桶（命题 2）\n'
    '        cntb[b] = 0;                              // 复用成"桶内运行指针"（起点 8 对齐 ⇒ 一直 8 对齐）\n'
    '    }\n'
    '    basv[NB1] = tot;\n'
    '    // 上界：每桶最多补 7 个对齐缝 ⇒ tot ≤ n + 8·NB1；配合 nmem ≥ n+384 必有 tot+64 ≤ nmem。\n'
    '    //   （v1830 首跑就靠这道闸抓到过一次：写成 tot > n 会把所有非 8 整数桶的用例全判负。）\n'
    '    if ((int64_t)tot > n + (int64_t)(8 * NB1)) { V1830_GATE(17); RadiusSpin(a.o0, 17); return false; }\n'
    '    if ((int64_t)tot + 64 > nmem) { V1830_GATE(17); RadiusSpin(a.o0, 17); return false; }\n'
    '    for (int32_t b = 0; b <= (int32_t)NB1; ++b) { bas.SetValue((uint32_t)b, (int32_t)basv[b]); }\n'
    '    Duplicate(Sid, (int32_t)(4 * n), (uint32_t)nmem);   // 未落位槽 = 4·n（字节偏移）⇒ 物化出 Ax[n] = 毒值\n'
    '    PipeBarrier<PIPE_V>();\n')
new_b = (
    '    // ===== 循环 2：**一趟**落位（定长段：桶 b 的槽 = [b·cap, b·cap + fill[b])；不数桶、不算基址）=====\n'
    '    if (tot < n) { V1830_GATE(17); RadiusSpin(a.o0, 17); return false; }   // 容量自检：定长段总槽必须 ≥ 点数\n'
    '    if (tot + 64 > nmem) { V1830_GATE(17); RadiusSpin(a.o0, 17); return false; }  // 由构造恒真，留作自诊断\n'
    '    Duplicate(Sid, (int32_t)(4 * n), (uint32_t)nmem);   // 未落位槽 = 4·n（字节偏移）⇒ 物化出 Ax[n] = 毒值\n'
    '    PipeBarrier<PIPE_V>();\n'
    '    int32_t ovf = 0;                                   // 有任何桶装不下 ⇒ 收尾闸 20 退回父包\n')
assert s.count(old_b) == 1
s = s.replace(old_b, new_b, 1)

# ---------- 5) 压实循环：定长段落点 + 溢出跳过 ----------
old_l = (
    '        for (int32_t b = 0; b < (int32_t)NB1; ++b) {\n'
    '            CompareScalar(mkq, kf, (float)(int32_t)b, CMPMODE::EQ, (uint32_t)al);\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            uint64_t sv = 0;\n'
    '            GatherMask(Sid[basv[b] + cntb[b]], idc, mkq.ReinterpretCast<uint32_t>(), true,\n'
    '                       (uint32_t)al, {1, 1, 0, 0}, sv);\n'
    '            // 运行指针**精确**前进（与数桶趟逐字同）⇒ 末位 = 精确总数 ≤ 容量 round_up8(总数)。\n'
    '            //   千万不能在这里上取整：多 chunk 时每 chunk 都上取整会把末位推到容量之外（v1830 第二按 bug）。\n'
    '            cntb[b] = (int32_t)(cntb[b] + (int32_t)sv);\n'
    '        }')
new_l = (
    '        for (int32_t b = 0; b < (int32_t)NB1; ++b) {\n'
    '            // 定长段装不下就先放弃这个桶（**绝不越界写**）；收尾闸 20 统一退回父包。\n'
    '            //   判据用 `cntb[b] + al` 而不是 `cntb[b] + sv`：`GatherMask` 按 32 B 落盘、\n'
    '            //   会踩到 `round_up8(cnt+sv)`（≤ cnt+al），按 al 判才真的不踩隔壁桶。\n'
    '            if ((int64_t)cntb[b] + (int64_t)al > (int64_t)cap) { ovf = 1; continue; }\n'
    '            CompareScalar(mkq, kf, (float)(int32_t)b, CMPMODE::EQ, (uint32_t)al);\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            uint64_t sv = 0;\n'
    '            GatherMask(Sid[cap * b + cntb[b]], idc, mkq.ReinterpretCast<uint32_t>(), true,\n'
    '                       (uint32_t)al, {1, 1, 0, 0}, sv);\n'
    '            cntb[b] = (int32_t)(cntb[b] + (int32_t)sv);   // 精确前进（落点基址可以非 8 对齐：v735 L1758 判题 8/8 先例）\n'
    '        }')
assert s.count(old_l) == 1
s = s.replace(old_l, new_l, 1)

# ---------- 6) 尾：闸 20 + fill 表 ----------
old_t = '    // ===== 循环 4：物化 Sx0 / Sx1'
new_t = (
    '    // 闸 20：有桶装不下 ⇒ 本核整段退回父包（**不写 GM**，语义由父包保证）。\n'
    '    //   桶分布不均时（bbox 采样偏窄 ⇒ 端点钳位质量）这是唯一会触发本闸的路径；\n'
    '    //   `bn=40` 下的实际溢出次数必须报（见 NOTES.md 与 v1830_ab.py 的 OVF 行）。\n'
    '    if (ovf != 0) { V1830_GATE(20); RadiusSpin(a.o0, 20); return false; }\n'
    '    for (int32_t b = 0; b < (int32_t)NB1; ++b) { bas.SetValue((uint32_t)b, (int32_t)cntb[b]); }  // fill[b]\n'
    '    PipeBarrier<PIPE_V>();\n'
    '\n'
    '    // ===== 循环 4：物化 Sx0 / Sx1')
assert s.count(old_t) == 1
s = s.replace(old_t, new_t, 1)

# ---------- 7) 查询窗口：0 次基址表读 + 1 次 fill 读 ----------
old_w = (
    '            const int64_t first = (int64_t)bas.GetValue((uint32_t)bLo);\n'
    '            const int64_t last  = (int64_t)bas.GetValue((uint32_t)(bHi + 1));')
new_w = (
    '            // 定长段 ⇒ 起点是**纯算术**（0 次标量读），终点 = bHi·cap + fill[bHi]（1 次标量读）。\n'
    '            //   `RadiusBinSlotX` 对输入单调不减且两侧同形 ⇒ `bHi ≥ bLo`、`last ≥ first` 恒成立。\n'
    '            const int64_t first = (int64_t)cap * (int64_t)bLo;\n'
    '            const int64_t last  = (int64_t)cap * (int64_t)bHi + (int64_t)bas.GetValue((uint32_t)bHi);')
assert s.count(old_w) == 1
s = s.replace(old_w, new_w, 1)

io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
print('one-pass 已应用：%d B' % len(s))
