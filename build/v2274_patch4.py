# -*- coding: utf-8 -*-
"""v2274-c6-diro1：`kDir` 补丁（**内容锚定**，5 类编辑，零插入分支）。

关键结构事实（v2272）：三条写回腿（批内 / `real>0` 非 halo / 空查询）都是同一形状
`if (kW && kScal) {ROWSCAL} else if (kW) {gST} else {直写 gO1}`，Stage 6 另有 `if (kW && kScal) {} else if (kW) {压实}`。
⇒ kDir 只需**落进既有的 `else` 直写支**：把 `else if (kW)` 收成 `else if (kW && !kDir)`，
并把直写长度 `kk8*8` 改成 `kk*8`（`!kW` 时 `kk8 == kk` ⇒ 逐字节等价，零行为变化）。
"""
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

n_cast = n_tail = n_pcn = n_else = n_len = 0
out = []
for i, line in enumerate(L):
    t = st[i]
    nx = st[i + 1] if i + 1 < len(st) else ''
    new, ins = line, None
    if t.startswith('const uint64_t cnOff = cnInO1'):
        ins = KBLOCK
    elif t == 'if (!kW) {' and nx.startswith('Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8))'):
        new = line.replace('if (!kW) {', 'if ((!kW) || kDir) {', 1); n_cast += 1
    elif t == 'if (kW && (!kScal)) {' and (('SetValue' in nx and 'kk8 - 1' in nx) or nx.startswith('// [v2270] 空查询行')):
        new = line.replace('(kW && (!kScal))', '(kW && (!kScal) && (!kDir))', 1); n_tail += 1
    elif '!(kW && (!kScal))' in t:
        new = line.replace('!(kW && (!kScal))', '!(kW && (!kScal) && (!kDir))', 1); n_pcn += 1
    elif t == '} else if (kW) {':
        new = line.replace('} else if (kW) {', '} else if (kW && (!kDir)) {', 1); n_else += 1
    elif t.startswith('DataCopyPad(gO1[') and 'kk8 * 8' in line:
        new = line.replace('(uint32_t)(kk8 * 8)', '(uint32_t)(kk * 8)', 1); n_len += 1
    if ins:
        out.extend(ins)
    out.append(new)

assert (n_cast, n_tail, n_pcn, n_else, n_len) == (2, 3, 4, 4, 3), (n_cast, n_tail, n_pcn, n_else, n_len)
s2 = '\n'.join(out)
assert s2.count('kDir') == 14, s2.count('kDir')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s2)
print('PATCH OK bytes=%d lines=%d kDir=%d cast=%d tail=%d pcn=%d else=%d len=%d'
      % (len(s2.encode('utf-8')), s2.count('\n'), s2.count('kDir'), n_cast, n_tail, n_pcn, n_else, n_len))
