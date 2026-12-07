# -*- coding: utf-8 -*-
"""v2274-c6-diro1：`kDir` 补丁（**全部按内容锚定**，不用行号；v2273/v2272 行号不同，行号不可移植）。"""
import io

P = r'ops\radius\v2274-c6-diro1\op_kernel\radius.cpp'
src = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in src
L = src.split('\n')
st = [x.strip() for x in L]

KBLOCK = [
'    // ===== [v2274 · DIRO1] `kDir`：k%4==0 且 o1 侧无活跃共享区 ⇒ Stage 5 直写 gO1，免 gST 往返 =====',
'    //   对齐账：`o1` 元素是 int64 ⇒ 行首字节 `qi*k*8`；32 B 落盘要求 `qi*k*8 % 32 == 0 ⇔ qi*k % 4 == 0`。',
'    //   `k % 4 == 0` 时对**任意 qi** 成立（qi 乱序、奇偶都无所谓）⇒ 行首天然对齐，无需中转。',
'    //   **绝不动 `kW` / `rst = ceil8(k)`**：`kW` 还管 8-lane 补位/掩码（父包记「P4 22 例 A==B 失败」），',
'    //   且 `nc8 = (cnt+7)&~7` 在 `rst == kk` 时会越行写脏下一条查询（静默 WA）。这里只把 **GM 侧**长度',
'    //   改成 `kk*8`（有效命中槽），`[kk, rst)` 的补位槽**不出 UB**，8-lane 机器原封不动。',
'    //   安全门：o1 平面里若还住着 H 组 / 计数 / 查询平面（`hInO1`/`cnInO1`/`q*InO1`），这些共享区要到',
'    //   `syncAll #5` 之后才算死；Stage 5 就写 o1 会让先跑完的核踩掉后跑完的核仍在读的数据 ⇒ 回退旧路。',
'    const bool kDir = ((a.k & 3) == 0) && (!hInO1) && (!cnInO1) && (!qxInO1) && (!qyInO1)',
'                      && (!qjInO1) && (!kScal);',
]

n_kdir = n_cast = n_tail = n_pcn = n_st6 = n_gst = 0
out = []
for i, line in enumerate(L):
    t = st[i]
    nx = st[i + 1] if i + 1 < len(st) else ''
    new, ins = line, None
    if t.startswith('const uint64_t cnOff = cnInO1'):
        ins = KBLOCK
    elif t == 'if (kW && (!kScal)) {':
        if ('SetValue' in nx and 'kk8 - 1' in nx) or nx.startswith('// [v2270] 空查询行'):
            new = line.replace('(kW && (!kScal))', '(kW && (!kScal) && (!kDir))', 1)
            n_tail += 1
    elif '!(kW && (!kScal))' in t:
        new = line.replace('!(kW && (!kScal))', '!(kW && (!kScal) && (!kDir))', 1)
        n_pcn += 1
    elif t == 'if (!kW) {' and nx.startswith('Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8))'):
        new = line.replace('if (!kW) {', 'if ((!kW) || kDir) {', 1)
        n_cast += 1
    elif t == '} else if (kW) {':
        if nx.startswith('rowB = (rowB / qa) * qa;'):
            new = line.replace('} else if (kW) {', '} else if (kW && (!kDir)) {', 1)
            n_st6 += 1
        elif nx.startswith('RPAD('):
            g = st[i + 2]
            assert g.startswith('DataCopyPad(gST['), 'gST 行不符 L%d: %r' % (i + 1, g)
            ind = line[:len(line) - len(line.lstrip())] + '    '
            if 'u.row32,' in g or 'u.row32)' in g or g.endswith('u.row32,'):
                ins = [
                    '} else if (kW && kDir) {'.rjust(len(line) - len(line.lstrip()) + 10).replace(' ', ' ', 0),
                ]
                ind0 = line[:len(line) - len(line.lstrip())]
                ins = [
                    ind0 + '} else if (kW && kDir) {',
                    ind + '// [v2274] 直写 gO1（逐查询腿）：本行 int64 缓冲现造',
                    ind + 'Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)kk8);',
                    ind + 'PipeBarrier<PIPE_V>();',
                    ind + 'SetFlag<HardEvent::V_MTE3>(0);',
                    ind + 'WaitFlag<HardEvent::V_MTE3>(0);',
                    ind + 'DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});',
                ]
            else:
                assert 'u.row32[' in g, 'gST 源无法识别 L%d: %r' % (i + 2, g)
                var = 'tq' if 'tq * kk8' in g else 't'
                ind0 = line[:len(line) - len(line.lstrip())]
                ins = [
                    ind0 + '} else if (kW && kDir) {',
                    ind + '// [v2274] 直写 gO1：长度 kk*8（32 B 倍数），源 = 本行 int64 缓冲（rst 槽步长）',
                    ind + 'DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(%s * kk8)],' % var,
                    ind + '            {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});',
                ]
            n_gst += 1
    if ins:
        out.extend(ins)
    out.append(new)

assert (n_tail, n_pcn, n_cast, n_st6, n_gst) == (4, 4, 2, 1, 3), (n_tail, n_pcn, n_cast, n_st6, n_gst)
s2 = '\n'.join(out)
assert s2.count('kDir') == 13, s2.count('kDir')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s2)
print('PATCH OK bytes=%d lines=%d kDir=%d tail=%d pcn=%d cast=%d st6=%d gst=%d'
      % (len(s2.encode('utf-8')), s2.count('\n'), s2.count('kDir'), n_tail, n_pcn, n_cast, n_st6, n_gst))
