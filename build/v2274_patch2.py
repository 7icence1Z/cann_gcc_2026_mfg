# -*- coding: utf-8 -*-
"""v2274-c6-diro1：按**行号**打 `kDir` 补丁（v2272 原始行号，一次性重排）。

行号锚点全部来自对 v2272 源文件的枚举（grep 输出），每条都断言 stripped 内容后才改。
"""
import io, os

P = r'ops\radius\v2274-c6-diro1\op_kernel\radius.cpp'
src = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in src
L = src.split('\n')

def chk(i, want):
    got = L[i - 1].strip()
    assert got == want, 'L%d 期望 %r 实得 %r' % (i, want, got)

KBLOCK = [
'    // ===== [v2274 · DIRO1] `kDir`：k%4==0 且 o1 侧无活跃共享区 ⇒ Stage 5 直写 gO1，免 gST 往返 =====',
'    //   对齐账：`o1` 元素是 int64 ⇒ 行首字节 `qi*k*8`；32 B 落盘要求 `qi*k*8 % 32 == 0 ⇔ qi*k % 4 == 0`。',
'    //   `k % 4 == 0` 时对**任意 qi** 成立（qi 乱序、奇偶都无所谓）⇒ 行首天然对齐，无需中转。',
'    //   **绝不动 `kW` / `rst = ceil8(k)`**：`kW` 还管 8-lane 补位/掩码（父包记「P4 22 例 A==B 失败」），',
'    //   且 `nc8 = (cnt+7)&~7` 在 `rst == kk` 时会越行写脏下一条查询（静默 WA）。这里只把**GM 侧**长度',
'    //   改成 `kk*8`（有效命中槽），`[kk, rst)` 的补位槽**不出 UB**，8-lane 机器原封不动。',
'    //   安全门：o1 平面里若还住着 H 组 / 计数 / 查询平面（`hInO1`/`cnInO1`/`q*InO1`），这些共享区要到',
'    //   `syncAll #5` 之后才算死；Stage 5 就写 o1 会让先跑完的核踩掉后跑完的核仍在读的数据 ⇒ 一律回退旧路。',
'    const bool kDir = ((a.k & 3) == 0) && (!hInO1) && (!cnInO1) && (!qxInO1) && (!qyInO1)',
'                      && (!qjInO1) && (!kScal);',
]

# ---- 断言原始锚点 ----
chk(4363, 'const uint64_t qjOff = qjInO1 ? o1 : o; if (qjInO1) { o1 += qStep; } else { o += qStep; }')
chk(5273, 'if (kW && (!kScal)) {')
chk(5383, 'if (kW && (!kScal)) {')
chk(5391, 'if (!kW) {')
chk(5439, 'if (kW && (!kScal)) {')
chk(5455, 'if (!(kW && (!kScal))) { pCN[(uint32_t)qi] = (float)(int32_t)cnt; }')
chk(5505, 'if (!(kW && (!kScal))) { pCN[(uint32_t)qi] = (float)(int32_t)cnt; }')
chk(5523, 'if (!kW) {')
chk(5527, 'if (kW && (!kScal)) {')
chk(5548, 'if (!(kW && (!kScal))) { pCN[(uint32_t)qi] = 0.0f; }')
chk(5561, 'if (!(kW && (!kScal))) {')
chk(5572, '} else if (kW) {')
# 三条 gST 写支路的 `} else if (kW) {`
for ln in (5401, 5445, 5540):
    chk(ln, '} else if (kW) {')
    nxt = L[ln].strip()
    assert nxt.startswith('RPAD('), 'L%d 下一行不是 RPAD: %r' % (ln, nxt)
    g = L[ln + 1].strip()
    assert g.startswith('DataCopyPad(gST['), 'L%d+2 不是 gST: %r' % (ln + 1, g)

out = []
for idx, line in enumerate(L, start=1):
    st = line.strip()
    ins_before = None
    new = line
    if idx == 4363:
        new, ins_before = line, KBLOCK
    elif idx in (5391, 5523):
        new = line.replace('if (!kW) {', 'if ((!kW) || kDir) {', 1)
    elif idx in (5273, 5383, 5439, 5527):
        new = line.replace('(kW && (!kScal))', '(kW && (!kScal) && (!kDir))', 1)
    elif idx in (5455, 5505, 5548, 5561):
        new = line.replace('!(kW && (!kScal))', '!(kW && (!kScal) && (!kDir))', 1)
    elif idx == 5572:
        new = line.replace('} else if (kW) {', '} else if (kW && (!kDir)) {', 1)
    elif idx in (5401, 5540):
        # 批内腿 / 空查询腿：源是 row64 里的本行 int64 缓冲
        blk = st.replace('} else if (kW) {', '} else if (kW && kDir) {')
        ind = line[:len(line) - len(line.lstrip())] + '    '
        var = 'tq' if idx == 5401 else 't'
        ins_before = [
            blk,
            ind + '// [v2274] 直写 gO1：长度 kk*8（32 B 倍数），源 = 本行 int64 缓冲（rst 槽步长）',
            ind + 'DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(%s * kk8)],' % var,
            ind + '            {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});',
        ]
    elif idx == 5445:
        # useHalo 逐查询腿：源是裸 row32，需现造 int64 行
        blk = st.replace('} else if (kW) {', '} else if (kW && kDir) {')
        ind = line[:len(line) - len(line.lstrip())] + '    '
        ins_before = [
            blk,
            ind + '// [v2274] 直写 gO1（逐查询腿）：本行 int64 缓冲现造',
            ind + 'Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)kk8);',
            ind + 'PipeBarrier<PIPE_V>();',
            ind + 'SetFlag<HardEvent::V_MTE3>(0);',
            ind + 'WaitFlag<HardEvent::V_MTE3>(0);',
            ind + 'DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});',
        ]
    assert new != line or ins_before is not None or idx not in (4363,), 'L%d 未改动' % idx
    if ins_before is not None:
        out.extend(ins_before)
    out.append(new)

s2 = '\n'.join(out)
assert s2.count('kDir') >= 10, s2.count('kDir')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s2)
print('PATCH OK bytes=%d lines=%d kDir=%d' % (len(s2.encode('utf-8')), s2.count('\n'), s2.count('kDir')))
