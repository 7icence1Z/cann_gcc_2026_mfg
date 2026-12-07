# -*- coding: utf-8 -*-
"""建 `ops/radius/v2467-nb4k-c3/`：c3 档把 UB lane 预算重新分配（**两个容量常量，一条预算方程**）。

动机（lead 的 181 号判据 c3 ≤ 52 µs）：c3 的单价 819 ns/(查询×块) 是四格最贵，
因为它每核只有 8.7 条查询 ⇒ **每块的固定价（DMA+解交错+屏障）只被 8.7 条查询摊**，
而块数 = ceil(16540/2048) = 9。把 c3 档的块宽翻倍 ⇒ 块数 9→5 ⇒ 固定价摊薄约一半。

UB 预算（`build/uslean2/_ub2466.py` 逐行复算 L830-854）：
    NB=2048 WSLOT=4096 ⇒ ubEnd 82 368 / wEnd 147 904      （现行）
    NB=4096 WSLOT=4096 ⇒ ubEnd 156 352 / wEnd 221 888  ✗（>188 KB ⇒ `bs` 关 ⇒ 动落盘）
    NB=4096 WSLOT=2048 ⇒ ubEnd 156 352 / wEnd 189 184  ✓（两门都过，`bs` 保留）
c3 的 `nslot = nq*kk = 9*32 = 288 ≤ 2048` ⇒ 缩 WSLOT **不改走哪条落盘路**，只改缓冲容量。
"""
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma', 'op_kernel', 'radius.cpp')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2467-nb4k-c3', 'op_kernel', 'radius.cpp')

s = io.open(SRC, encoding='utf-8').read()

# ① c3 档判定 + NB 派发
old1 = """    const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                           : (int64_t)GrdChunk<DD>::NB;"""
new1 = """    // ===== [v2467 · 本炮唯一机制变量] c3 档（`FP16 && DD==2 && !seg`）的 UB lane 预算重排 =====
    // 预算方程（两条 UB 门同时成立，见 build/uslean2/_ub2466.py）：
    //   ubEnd(QM=512, NB) + WSLOT*8*2 <= 188 KB
    //   NB=2048, WSLOT=4096 ⇒ 147 904 B（现行）
    //   NB=4096, WSLOT=4096 ⇒ 221 888 B ✗（`wOK` 假 ⇒ 攒批落盘被关，属于碰落盘，本炮禁止）
    //   NB=4096, WSLOT=2048 ⇒ 189 184 B ✓（两门都过；c3 的 nslot = nq*kk = 288 <= 2048 ⇒ `bs` 保留）
    const bool c3wide = ((FP16) && (DD == 2) && (!a.seg));
    const int64_t NB  = c3wide ? (int64_t)4096
                              : (((DD == 2) && (!FP16) && (a.k < 64)) ? (int64_t)512
                                                                     : (int64_t)GrdChunk<DD>::NB);"""
assert s.count(old1) == 1
s = s.replace(old1, new1)

# ② 缩攒批槽容量（保持 `bs` 判据与写入路径不变）
old2 = """    enum { WSLOT = 4096 };                              // 每行攒批槽数（int64）
    enum { WCHUNK = 4096 };                             // 单次 DataCopyPad 的槽数上限（=WSLOT ⇒ 恒一次）"""
new2 = """    enum { WSLOT = 4096 };                              // 每行攒批槽数（int64）
    enum { WCHUNK = 4096 };                             // 单次 DataCopyPad 的槽数上限（=WSLOT ⇒ 恒一次）
    // [v2467] c3 档把攒批槽容量让 32 KB 给块宽（nslot = nq*kk = 288 ⇒ 2048 仍恒一次写完）
    const int64_t WLOT = c3wide ? (int64_t)2048 : (int64_t)WSLOT;"""
assert s.count(old2) == 1
s = s.replace(old2, new2)

# ③ 函数体内所有 WSLOT/WCHUNK 使用点换成 WLOT（只在本函数内，逐点断言唯一）
uses = [
    ("    const uint32_t oW1 = oW0 + (uint32_t)(WSLOT * 8);",
     "    const uint32_t oW1 = oW0 + (uint32_t)(WLOT * 8);"),
    ("    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);",
     "    const uint32_t wEnd = oW1 + (uint32_t)(WLOT * 8);"),
    ("(nslot <= (int64_t)WSLOT)", "(nslot <= WLOT)"),
    ("sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);",
     "sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WLOT);"),
    ("sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)WSLOT);",
     "sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)WLOT);"),
    ("for (int64_t f = 0; f < nslot; f += (int64_t)WCHUNK) {",
     "for (int64_t f = 0; f < nslot; f += WLOT) {"),
    ("const int64_t len = (rem < (int64_t)WCHUNK) ? rem : (int64_t)WCHUNK;",
     "const int64_t len = (rem < WLOT) ? rem : WLOT;"),
]
for o, n in uses:
    assert s.count(o) == 1, (o, s.count(o))
    s = s.replace(o, n)

os.makedirs(os.path.dirname(DST), exist_ok=True)
io.open(DST, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote', DST, len(s.encode('utf-8')), 'B  md5', hashlib.md5(s.encode('utf-8')).hexdigest())
print('CRLF', s.count('\r'))
