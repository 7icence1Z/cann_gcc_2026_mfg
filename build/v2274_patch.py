# -*- coding: utf-8 -*-
"""v2274-c6-diro1：从 v2272 复制，落地 `kDir` 直写 gO1（3 处写分支 + 计数改道 + Stage6 跳过）。

设计要点（与 v2273 的回退形成对照）：
- **`kW` 与 `rst = ceil8(k)` 一律不动** —— 8-lane 补位/掩码机器保持原样（P4 的 22 例 A==B 失败就是动它）；
- 新增 `kDir`：`k%4==0` 且 **o1 侧没有任何活跃共享区**（`!hInO1 / !cnInO1 / !qxInO1 / !qyInO1 / !qjInO1`）
  ⇒ Stage 5 就可以直接写 `gO1[qi*kk]`（长度 `kk*8`），把 `gST` 往返与 Stage 6 的压实整段省掉；
- 计数从「gST 尾槽 + Stage6 读回」改道回 `pCN`（Stage 6 的 `u.dd` 块加载对 kDir 打开）。
"""
import io, os, shutil

SRC = r'ops\radius\v2272-csr-prefix-c6'
DST = r'ops\radius\v2273-c6-diro1' if False else r'ops\radius\v2274-c6-diro1'

if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)
    print('copied ->', DST)

P = os.path.join(DST, r'op_kernel\radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in s

# ---------- 1) kDir 定义（插在 *InO1 全部落定之后） ----------
A1 = '    const uint64_t qjOff = qjInO1 ? o1 : o; if (qjInO1) { o1 += qStep; } else { o += qStep; }\n'
assert s.count(A1) == 1, 'qjOff 锚点'
INS = (
'    // ===== [v2274 · DIRO1] `kDir`：k%4==0 且 o1 侧无活跃共享区 ⇒ Stage 5 直写 gO1，免 gST 往返 =====\n'
'    //   对齐账：`o1` 元素是 int64 ⇒ 行首字节 `qi*k*8`；32 B 落盘要求 `qi*k*8 % 32 == 0 ⇔ qi*k % 4 == 0`。\n'
'    //   `k % 4 == 0` 时对**任意 qi** 成立（qi 乱序、奇偶都无所谓）⇒ 行首天然对齐，无需中转。\n'
'    //   **绝不动 `kW` / `rst = ceil8(k)`**：`kW` 还管 8-lane 补位/掩码（父包记「P4 22 例 A==B 失败」），\n'
'    //   且 `nc8 = (cnt+7)&~7` 在 `rst == kk` 时会越行写脏下一条查询（静默 WA）。这里只把**GM 侧**\n'
'    //   长度改成 `kk*8`（有效命中槽），`[kk, rst)` 的补位槽**不出 UB**，8-lane 机器原封不动。\n'
'    //   安全门：o1 平面里若还住着 H 组 / 计数 / 查询平面（`hInO1`/`cnInO1`/`q*InO1`），这些共享区要到\n'
'    //   `syncAll #5` 之后才算死；Stage 5 就写 o1 会让先跑完的核踩掉后跑完的核仍在读的数据 ⇒ 一律回退旧路。\n'
'    const bool kDir = ((a.k & 3) == 0) && (!hInO1) && (!cnInO1) && (!qxInO1) && (!qyInO1)\n'
'                      && (!qjInO1) && (!kScal);\n')
s = s.replace(A1, A1 + INS)

# ---------- 2) 批级 Cast：kDir 也要 int64 行 ----------
A2 = ('if (!kW) {\n'
      '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));')
cnt2 = s.count(A2)
assert cnt2 == 2, 'Cast 锚点 %d' % cnt2
s = s.replace(A2, ('if ((!kW) || kDir) {\n'
                   '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));'))

# ---------- 3) 尾槽 / pCN 改道 ----------
A3 = 'if (kW && (!kScal)) {\n                            u.row32.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt);   // [v2270] 搭空尾槽'
assert s.count(A3) == 2, '尾槽(cmt) 锚点 %d' % s.count(A3)
s = s.replace(A3, 'if (kW && (!kScal) && (!kDir)) {\n                            u.row32.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt);   // [v2270] 搭空尾槽')

A4 = 'if (kW && (!kScal)) {\n                        // [v2270] 空查询行 cnt = 0 搭空尾槽'
assert s.count(A4) == 1, '尾槽(0) 锚点'
s = s.replace(A4, 'if (kW && (!kScal) && (!kDir)) {\n                        // [v2270] 空查询行 cnt = 0 搭空尾槽')

A5 = 'if (!(kW && (!kScal)))'
cnt5 = s.count(A5)
assert cnt5 == 4, 'pCN 锚点 %d' % cnt5
s = s.replace(A5, 'if (!(kW && (!kScal) && (!kDir)))')

# ---------- 4) 三处写分支：插入 kDir 直写 ----------
# 腿 1（批内 tq + row32 源）
A6 = ('} else if (kW) {\n'
      '                            RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);\n'
      '                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],')
assert s.count(A6) == 1, '腿1 锚点'
B6 = ('} else if (kW && kDir) {\n'
      '                            // [v2274] 直写 gO1：长度 kk*8（32 B 倍数），源 = 本行 int64 缓冲（rst 槽步长）\n'
      '                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],\n'
      '                                        {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});\n' + A6)
s = s.replace(A6, B6)

# 腿 2（useHalo 逐查询 + row32 源，需要自建 int64 行）
A7 = ('} else if (kW) {\n'
      '                        RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);\n'
      '                        DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32, {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});')
assert s.count(A7) == 1, '腿2 锚点'
B7 = ('} else if (kW && kDir) {\n'
      '                        // [v2274] 直写 gO1（逐查询腿）：本行 int64 缓冲现造\n'
      '                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)kk8);\n'
      '                        PipeBarrier<PIPE_V>();\n'
      '                        SetFlag<HardEvent::V_MTE3>(0);\n'
      '                        WaitFlag<HardEvent::V_MTE3>(0);\n'
      '                        DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});\n' + A7)
s = s.replace(A7, B7)

# 腿 3（空查询 `t` + row32 源）
A8 = ('} else if (kW) {\n'
      '                            RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);\n'
      '                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(t * kk8)],')
assert s.count(A8) == 1, '腿3 锚点'
B8 = ('} else if (kW && kDir) {\n'
      '                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(t * kk8)],\n'
      '                                        {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});\n' + A8)
s = s.replace(A8, B8)

# ---------- 5) Stage 6 的 gST 压实整段跳过（kDir 已在 Stage 5 写完 o1） ----------
A9 = '    } else if (kW) {\n        rowB = (rowB / qa) * qa; if (rowB < qa) { rowB = qa; }'
assert s.count(A9) == 1, 'Stage6 锚点'
s = s.replace(A9, '    } else if (kW && (!kDir)) {\n        rowB = (rowB / qa) * qa; if (rowB < qa) { rowB = qa; }')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('PATCH OK bytes=%d lines=%d kDir=%d' % (len(s.encode('utf-8')), s.count('\n'), s.count('kDir')))
