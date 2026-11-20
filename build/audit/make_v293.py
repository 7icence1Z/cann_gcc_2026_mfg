# -*- coding: utf-8 -*-
# [v293] 第 106 炮：填充批布局（tiled block layout）判决炮
#   从 v292-batchbase 复制，删掉 v292 的探针块，把「块号」变成循环变量：
#     golden 的块号 beta ⇒ 批 b = beta/Qp、查询 q = py[b] + (beta - b*Qp)
#   空档块（golden 没写到）两行都写 (-1, -1)。
#   门控关闭（用例 1）时 pad=false ⇒ q ≡ beta、blkid ≡ i ⇒ 逐位等于 v292。
import io
import os
import sys
import shutil
import hashlib

SRC = os.path.join('ops', 'radius', 'v292-batchbase')
DST = os.path.join('ops', 'radius', 'v293-probepad')
KSRC = os.path.join(SRC, 'op_kernel', 'radius.cpp')
KDST = os.path.join(DST, 'op_kernel', 'radius.cpp')

def log(s):
    sys.stdout.write(s + '\n')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

txt = io.open(KDST, encoding='utf-8', newline='').read()

def sub1(old, new, tag):
    global txt
    n = txt.count(old)
    assert n == 1, '%s: 期望 1 处，实到 %d 处' % (tag, n)
    txt = txt.replace(old, new, 1)
    log('[ok] %s' % tag)

# ---- R1：删掉 v292 的探针块（会把 row0 覆盖掉，本炮不能留） ----
R1 = (
    u"    // [v292] 批基址检验（第 105 炮）：o0 = i + yb，row1 保持真实 j。\n"
    u"    //   yb = 本查询所属 y-批的 py[b]（单批时恒 0）。与 v288（真实输出，row0 = i）只差 o0 的值。\n"
    u"    //   预登记：p >= 0.85 ⇒ golden 的 row0 = i + py[b]（批 0 退化成 i，故用例 1 构造性安全）；\n"
    u"    //          p <= 0.45 ⇒ 该支否掉 ⇒ 下一发换 i + xb（px[b] 复制粘贴错）。\n"
    u"    if (probe) {\n"
    u"        for (int64_t c = 0; c < k; ++c) {\n"
    u"            o0[slot + c] = i + yb;\n"
    u"        }\n"
    u"    }\n"
)
sub1(R1, u'', 'R1 删除 v292 探针块')

# ---- R2：RadiusScanQuery 增加块号形参 ----
sub1(u"                     int64_t m, int64_t bb,\n",
     u"                     int64_t m, int64_t bb, int64_t blkid,\n",
     'R2 形参加 blkid')

# ---- R3：槽位改由块号算 ----
sub1(u"    const int64_t slot = i * k;\n",
     u"    // [v293] 槽位由**块号**算，不再由查询号算（填充批布局的核心一行）。\n"
     u"    const int64_t slot = blkid * k;\n",
     'R3 slot = blkid * k')

# ---- R4：循环头：块号当循环变量 + 填充布局反查 ----
R4_OLD = (
    u"    for (int64_t i = a.q0; i < a.q1; ++i) {\n"
    u"        // 批边界只前进：i 单调 ⇒ b 单调\n"
    u"        while ((b + 1) < a.by && a.py[b + 1] <= i) {\n"
    u"            ++b;\n"
    u"        }\n"
)
R4_NEW = (
    u"    // [v293] 填充批布局（第 106 炮）：golden 的块号 = b*Qp + (查询号 - py[b])，Qp = m/by。\n"
    u"    //   探测门控打开时 **块号是循环变量**，查询号由 b = beta/Qp 反查；\n"
    u"    //   golden 没写到的块（批间空档 / 末批溢出被 numpy 空切片静默丢弃的那一格）两行都写 (-1,-1)。\n"
    u"    //   门控关掉时 pad = false ⇒ q ≡ beta、blkid ≡ i，逐位等于 v292。\n"
    u"    const bool pad = (a.probe && a.by > 1 && a.m > 0);\n"
    u"    const int64_t qp = pad ? (a.m / a.by) : 0;\n"
    u"    for (int64_t beta = a.q0; beta < a.q1; ++beta) {\n"
    u"        int64_t i = beta;\n"
    u"        if (pad) {\n"
    u"            b = (qp > 0) ? (beta / qp) : 0;\n"
    u"            if (b >= a.by) { b = a.by - 1; }\n"
    u"            const int64_t lo = a.py[b];\n"
    u"            const int64_t hi = a.py[b + 1];\n"
    u"            const int64_t cand = lo + (beta - b * qp);\n"
    u"            if (cand < lo || cand >= hi || cand >= a.m) {\n"
    u"                const int64_t eslot = beta * a.k;\n"
    u"                for (int64_t c = 0; c < a.k; ++c) {\n"
    u"                    a.o0[eslot + c] = -1;\n"
    u"                    a.o1[eslot + c] = -1;\n"
    u"                }\n"
    u"                continue;\n"
    u"            }\n"
    u"            i = cand;\n"
    u"        } else {\n"
    u"            // 批边界只前进：i 单调 ⇒ b 单调\n"
    u"            while ((b + 1) < a.by && a.py[b + 1] <= i) {\n"
    u"                ++b;\n"
    u"            }\n"
    u"        }\n"
)
sub1(R4_OLD, R4_NEW, 'R4 循环头换成块号反查')

# ---- R5：调用点传块号 ----
sub1(u"        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.m, b, a.x, y0, y1, y2, a.r2, a.k, a.ignSame,\n"
     u"                                  a.probe, a.o0, a.o1);\n",
     u"        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.m, b, beta, a.x, y0, y1, y2, a.r2, a.k,\n"
     u"                                  a.ignSame, a.probe, a.o0, a.o1);\n",
     'R5 调用点传 beta')

# ---- 写回：强制 LF ----
data = txt.encode('utf-8')
assert b'\r' not in data, 'R6: 出现 CR'
io.open(KDST, 'wb').write(data)

log('')
log('[v293] kernel bytes = %d' % len(data))
log('[v293] kernel md5   = %s' % hashlib.md5(data).hexdigest())
log('[v293] CR 个数      = %d' % data.count(b'\r'))

# ---- 自检：关键字出现次数 ----
for kw, want in [
    (u'blkid', 3),          # 形参 + slot 注释行 + slot 表达式 + 调用点 = 至少 3
    (u'const bool pad', 1),
    (u'beta / qp', 1),
    (u'a.py[b + 1]', 2),    # 反查 + 原 while 各一次
]:
    got = txt.count(kw)
    log('[chk] %-16s 出现 %d 次（期望 >= %d）' % (kw, got, want))
    assert got >= want, kw

assert u'[v292] 批基址检验' not in txt, 'v292 探针块没删干净'
assert u'i + yb' not in txt, 'v292 的探针值还在'
log('[v293] 生成完成')
