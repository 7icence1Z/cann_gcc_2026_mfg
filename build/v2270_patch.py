# -*- coding: utf-8 -*-
# v2270-c6-batch = v2265-c5-postS-ign + 【v2270】① cnt 搭 gST 空尾槽 + ② gST 合并写
# 唯一变量组：kW 分支（kW = (k & 7) != 0；c4/c5 是 k%8==0 => !kW => 逐字节不变）
import io, sys

P = r'ops\radius\v2270-c6-batch\op_kernel\radius.cpp'
src = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in src, 'CRLF!'
L = src.split('\n')

def ln(i): return L[i - 1]
def chk(i, needle, tag=''):
    if needle not in ln(i):
        sys.exit('ANCHOR FAIL @%d %s: want %r got %r' % (i, tag, needle, ln(i)[:100]))

TAIL = 'u.row32.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt);'          # 单行臂
def tailb(off):                                                        # 批内第 off 行
    return 'u.row32.SetValue((uint32_t)((int32_t)%s * kk8 + (kk8 - 1)), (int32_t)cnt);' % off
G = '(kW && (!kScal))'

# ---------- 定位并校验 ----------
# 1) qsArm 96-lane 臂
chk(5273, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;', 'qs')
chk(5266, 'LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];', 'qs rw')
# 2) spOK 批量臂
chk(5379, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;', 'A')
# 3) useHalo 臂
chk(5444, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;', 'halo')
chk(5431, 'PipeBarrier<PIPE_ALL>();', 'halo bar')
chk(5436, 'DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32,', 'halo dma')
# 4) real>0 标量臂
chk(5492, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;', 'B')
chk(5484, 'DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32, {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});', 'B dma')
# 5) 空格臂
chk(5528, 'pCN[(uint32_t)qi] = 0.0f;', 'C')
chk(5516, 'for (int32_t t = 0; t < nb; ++t) {', 'C loop')
chk(5514, 'SetFlag<HardEvent::V_MTE3>(0);', 'C flag')
# 6) 阶段 5 批量写回
chk(5389, 'for (int32_t tq = 0; tq < nb; ++tq) {', 'A wloop')
chk(5399, '(uint32_t)(kk8 * 8), 0u, 0u, 0u});', 'A wr end')
chk(5400, '}', 'A wr close6')
chk(5401, '}', 'A wr close3')
# 7) 阶段 6
chk(5541, 'DataCopyPad(u.dd, gCN[(uint32_t)q0]', 'ddload')
chk(5571, 'DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)]', 'st read')
chk(5573, 'PipeBarrier<PIPE_ALL>();', 'st read bar')

# ---------- 编辑块 ----------
e_qs = [                                   # 5273
'                            if (kW && (!kScal)) {',
'                                rw.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt);   // [v2270] cnt 搭空尾槽',
'                            } else {',
'                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;',
'                            }',
]
e_iso = [                                  # 5444 之前（5431 屏障之前插入即受屏障保护）
]
e_halo_tail = [
'                    if (kW && (!kScal)) {',
'                        u.row32.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt);   // [v2270] cnt 搭空尾槽',
'                    }',
]
e_halo_pcn = [
'                    if (!(kW && (!kScal))) { pCN[(uint32_t)qi] = (float)(int32_t)cnt; }',
]
e_B_tail = [
'                        u.row32.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt);   // [v2270] cnt 搭空尾槽',
'                        PipeBarrier<PIPE_ALL>();                                // S 写 -> MTE3 读',
]
e_B_pcn = [
'                        if (!(kW && (!kScal))) { pCN[(uint32_t)qi] = (float)(int32_t)cnt; }',
]
e_C_pre = [
'                    if (kW && (!kScal)) {',
'                        // [v2270] 空查询行 cnt = 0 搭空尾槽：批前一次铺 + 单道屏障（避免逐行屏障）',
'                        for (int32_t t = 0; t < nb; ++t) {',
'                            u.row32.SetValue((uint32_t)((int32_t)t * kk8 + (kk8 - 1)), (int32_t)0);',
'                        }',
'                        PipeBarrier<PIPE_ALL>();',
'                    }',
]
e_C_pcn = [
'                        if (!(kW && (!kScal))) { pCN[(uint32_t)qi] = 0.0f; }',
]
e_A_pcn = [                                # 5379
'                    if (kW && (!kScal)) {',
'                        u.row32.SetValue((uint32_t)((int32_t)tq * kk8 + (kk8 - 1)), (int32_t)cnt);   // [v2270] 搭空尾槽',
'                    } else {',
'                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;',
'                    }',
]
e_A_wr = [                                 # 5389..5401
'                    if (kW && (!kScal)) {',
'                        // [v2270] gST 合并写：本核查询号连续（阶段 6 用 gST[(q0+tb)*rst] 连续读回、',
'                        //   与 gO1[(q0+tb)*kk] 逐行配对写，基线 8/8 Pass 已证 qi ≡ 本核行号）⇒',
'                        //   nb 行 u.row32（行距 kk8 ≡ rst）与 gST[qi0*rst] 逐字节同构，1 次 DMA 取代 nb 次。',
'                        const int64_t qi0 = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);',
'                        RPAD((int64_t)qi0 * (int64_t)rst * 4, (int64_t)nb * (int64_t)rst * 4);',
'                        DataCopyPad(gST[(uint32_t)(qi0 * rst)], u.row32,',
'                                    {1u, (uint32_t)(nb * rst * 4), 0u, 0u, 0u});',
'                    } else {',
'                    for (int32_t tq = 0; tq < nb; ++tq) {',
'                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));',
'                        if (kW && kScal) {',
'                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);',
'                        } else if (kW) {',
'                            RPAD((int64_t)qi * (int64_t)rst * 4, (int64_t)rst * 4);',
'                            DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],',
'                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});',
'                        } else {',
'                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],',
'                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});',
'                        }',
'                    }',
'                    }',
]
e_ddload = [
'    if (!(kW && (!kScal))) {',
'    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);',
'    }',
]
e_st = [
'            if (kW && (!kScal)) {',
'                // [v2270] cnt 取自 gST 行的空尾槽 `rst-1`（kW ⇒ rst >= kk+1，掩码 p%rst<kk 天然丢弃它）',
'                for (int32_t t = 0; t < nb; ++t) {',
'                    u.dd.SetValue((uint32_t)(tb + t),',
'                                  (float)(int32_t)u.row32.GetValue((uint32_t)(t * (int32_t)rst + (int32_t)rst - 1)));',
'                }',
'                PipeBarrier<PIPE_ALL>();',
'            }',
]

edits = [
  (5273, 1, e_qs),
  (5379, 1, e_A_pcn),
  (5389, 13, e_A_wr),
  (5431, 0, e_halo_tail),
  (5444, 1, e_halo_pcn),
  (5484, 0, e_B_tail),
  (5492, 1, e_B_pcn),
  (5514, 0, e_C_pre),
  (5528, 1, e_C_pcn),
  (5541, 1, e_ddload),
  (5574, 0, e_st),
]
edits.sort(key=lambda e: -e[0])
prev = 10 ** 9
for st, cnt, new in edits:
    if st + cnt - 1 >= prev:
        sys.exit('OVERLAP @%d' % st)
    prev = st
    L[st - 1:st - 1 + cnt] = new

out = '\n'.join(L)
assert '\r\n' not in out
assert out.count('pCN[') == 5 and out.count('if (!(kW && (!kScal)))') == 4, (
    out.count('pCN['), out.count('if (!(kW && (!kScal)))'))
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
print('PATCH OK  bytes=%d  lines=%d' % (len(out.encode('utf-8')), len(L)))
