# -*- coding: utf-8 -*-
"""build/c5pcap/mk_v2484.py —— 生成 ops/radius/v2484-c5pcap（唯一变量：UB 内分块）并修掉跨块行缓冲丢失。

起点 = build/c5pcap/radius_chunk_attempt.cpp（c5pcap 的失败实现）。
修复 = 行缓冲按「格内查询下标 q」持久化，而不是按「批内下标 tq」：多子块时前一块的 K 榜
       不能再被下一批查询覆写。
"""
import io, os, shutil, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'build', 'c5pcap', 'radius_chunk_attempt.cpp')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2484-c5pcap')
PAR = os.path.join(ROOT, 'ops', 'radius', 'v2474-t4tab')

# 1) 复制父包四文件
os.makedirs(os.path.join(PKG, 'op_kernel'), exist_ok=True)
os.makedirs(os.path.join(PKG, 'op_host'), exist_ok=True)
for rel in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    with io.open(os.path.join(PAR, rel), 'rb') as f:
        b = f.read()
    with io.open(os.path.join(PKG, rel), 'wb') as f:
        f.write(b)

with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
    s = f.read()
assert '\r\n' not in s, 'source has CRLF'

def rep(old, new, cnt=1):
    global s
    n = s.count(old)
    assert n == cnt, 'anchor count %d != %d for: %r' % (n, cnt, old[:90])
    s = s.replace(old, new)

# P0: 保持 v2202_suite 的插桩锚点原样（门禁要求这一行逐字存在）；把「只许首块」下沉到使用点
rep("            const bool qsArm = (chg == 0) && qsWant && spCal && (spLeg96 != 0);   // [v2484] 后续块只许「追加」",
    "            const bool qsArm = qsWant && spCal && (spLeg96 != 0);")
rep("                    if (qsArm && (nhx > 0) && (nhx <= 96)) {",
    "                    if (qsArm && (chg == 0) && (nhx > 0) && (nhx <= 96)) {   // [v2484] 96-lane 排序只排本块命中，后续块只许追加")

# P1: 分块臂开闸：行容量 + 单 qp 块约束（qn <= 2048/kk8 且 qn <= qblk）
rep(
"        bool armVec = (real > 0) && (al64 <= chcap);\n"
"        if ((!armVec) && (real > 0) && (!f16s) && (!useHalo)) {\n",
"        const int32_t rowCap = (int32_t)(2048 / (int32_t)kk8);   // [v2484] `u.row32` 2048 槽 / 每行 kk8 槽\n"
"        const bool rowPersist = (qn <= rowCap);   // [v2484] 行缓冲能否同时装下**整格** qn 条查询的 K 榜\n"
"        bool armVec = (real > 0) && (al64 <= chcap);\n"
"        if ((!armVec) && (real > 0) && (!f16s) && (!useHalo) && rowPersist &&\n"
"            (qn <= (int32_t)RadiusCsrUB<DD>::qblk)) {\n")

# P2: 行缓冲投毒：行容量够 ⇒ 整格 qn 行一次（跨子块持续承载）；
#     行容量不够 ⇒ 退回父包「每批 nb 行 + 批内 tq 下标」（此时不可能多子块，见上方闸）
rep(
"                    if (chg == 0) {                       // [v2484] 行缓冲只在**首块**投毒；后续块续写\n"
"                        Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));\n"
"                    }\n"
"                    PipeBarrier<PIPE_V>();\n",
"                    if ((chg == 0) && (!rowPersist)) {    // [v2484] 行装不下整格 ⇒ 父包原样：每批只投 nb 行\n"
"                        Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));\n"
"                    }\n"
"                    PipeBarrier<PIPE_V>();\n")

rep(
"            PipeBarrier<PIPE_ALL>();          // 全部 MTE2 落地 → V 可以读池\n"
"            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好\n",
"            PipeBarrier<PIPE_ALL>();          // 全部 MTE2 落地 → V 可以读池\n"
"            if ((chg == 0) && rowPersist) {   // [v2484-c5pcap 修复] 整格 qn 行一次性投毒：行缓冲**按格内查询下标**\n"
"                Duplicate(u.row32, (int32_t)-1, (uint32_t)(qn * (int32_t)kk8));   // 持久承载每条查询的 K 榜，\n"
"                PipeBarrier<PIPE_V>();        //   否则下一批查询会覆写前一块攒下的命中（旧实现 golden FAIL 的根因）\n"
"            }\n"
"            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好\n")

# P3: 行下标：行容量够 ⇒ (q + tq)；否则退回父包 tq
rep("LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];",
    "LocalTensor<int32_t> rw = u.row32[(uint32_t)((rowPersist ? (q + tq) : (int64_t)tq) * kk8)];", 2)

# P4: 落盘：Cast 源从批首行开始；kW 标量/搬运下标也按同一行下标
rep("                    if (chLast) {                     // [v2484] 只有**末块**才落盘（中途块把行留在 UB 里续写）\n"
    "                    if (!kW) {\n"
    "                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));",
    "                    if (chLast) {                     // [v2484] 只有**末块**才落盘（中途块把行留在 UB 里续写）\n"
    "                    if (!kW) {\n"
    "                        Cast(u.row64(), u.row32[(uint32_t)(rowPersist ? (q * kk8) : 0)], RoundMode::CAST_NONE, (uint32_t)(nb * kk8));")
rep("                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);",
    "                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)(rowPersist ? (q + tq) : (int64_t)tq) * kk8, kk);")
rep("                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],",
    "                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)((rowPersist ? (q + tq) : (int64_t)tq) * kk8)],")

assert '\r\n' not in s and '\x00' not in s and '\ufffd' not in s
with io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)
print('WROTE', os.path.join(PKG, 'op_kernel', 'radius.cpp'), len(s.encode('utf-8')))
