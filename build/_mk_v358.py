# -*- coding: utf-8 -*-
"""生成 第 153 炮 `v358-gmask`：v355（8/8 Pass）**只换压实方式**。

血统：v355 = 稠密扫 + 「标量扫掩码字」（每 32 点一个 uint32，零字跳过，非零字逐位展开）。
本发 = 把那段换成**官方 265 行 L152–L157 的同形态**：
        CompareScalar(mask_u8, d2, r2, LE, al)  →  GatherMask(sel, ixs, mask_u32, true, nvu, {1,1,0,0}, selv)
        ixs = 恒等表 ixs[e] = e（标量建表，一次性）；sel[r] = 第 r 个命中的**块内**下标。

唯一变量：**压实方式**（标量扫字 → GatherMask）。其余（载入、d2 算法与累加次序、
自剔除「取出时逐槽跳过」、`cntq`/`kk` 截断、空槽 (-1,-1) 收尾、门控 `!FP16 && !a.seg && a.n>=2048`）一字不动。

成本动机（第 152 炮读数校准）：每查询每块的掩码读次数 = nw = ceil(valid/32) ≤ 64，
而向量侧 d2 = 9 条指令 × 2048 lane。稀疏查询（命中 < K）必须读满 64 个字 ⇒ 标量侧约 2 倍向量侧
⇒ 稠密臂成本的大头在这个标量环上。GatherMask 把它压到 nh（≤32，且零字不再逐个读）。

税：`selv` 出参与满 2048 lane 的一条向量指令（≈32 cycle/查询/块），远小于省下的读。
"""
import io
import os
import hashlib

SRC = r'D:\cann_gcc_2026_mfg\ops\radius\v355-mkword-novec'
DST = r'D:\cann_gcc_2026_mfg\ops\radius\v358-gmask'
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'README.md', 'CONTRACT.md', 'NOTES.md', 'docs/NOTE_v355.md']

os.makedirs(DST, exist_ok=True)
for d in ('op_host', 'op_kernel', 'docs'):
    os.makedirs(os.path.join(DST, d), exist_ok=True)
_n_cp = 0
for root, _dirs, _files in os.walk(SRC):
    for fn in _files:
        s = os.path.join(root, fn)
        rel = os.path.relpath(s, SRC)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with io.open(s, 'rb') as fh:
            b = fh.read()
        with io.open(d, 'wb') as fh:
            fh.write(b)
        _n_cp += 1
print('copied %d files from v355' % _n_cp)

kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(kp, encoding='utf-8', newline='').read().split('\n')


def find(pred, start=0, what=''):
    hits = [i for i in range(start, len(t)) if pred(t[i])]
    assert len(hits) == 1, 'anchor %r not unique: %r' % (what, hits)
    return hits[0]


# ---------- 编辑 1：一次性建恒等表 ixs[e] = e ----------
# qbase 循环入口（用它的上一处 PipeBarrier<PIPE_ALL> 作锚）
j_qb = find(lambda l: l.strip().startswith('for (int64_t qbase = qs0;'), 0, 'qbase loop')
j_pb = j_qb - 2
while t[j_pb].strip() != 'PipeBarrier<PIPE_ALL>();':
    j_pb -= 1
    assert j_qb - j_pb < 8, 'cannot locate the PipeBarrier before qbase loop'
assert t[j_qb - 1].strip() == '', 'expect blank line before qbase loop'

fill = [
    '    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；',
    '    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。',
    '    for (uint32_t e = 0; e < (uint32_t)NB; ++e) { ixs.SetValue(e, (int32_t)e); }',
]
t = t[:j_pb + 1] + fill + t[j_pb + 1:]

# ---------- 编辑 2：标量扫字 → GatherMask ----------
i1 = find(lambda l: l.strip().startswith('PipeBarrier<PIPE_ALL>();') and 'V(CompareScalar)' in l,
          0, 'PIPE_ALL before mask read')
assert t[i1 + 1].strip() == 'LocalTensor<uint32_t> mk32w = mk8.ReinterpretCast<uint32_t>();', t[i1 + 1]
i2 = find(lambda l: l.strip() == 'int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);', i1, 'cntq read')
assert i2 == i1 + 3, (i1, i2)
i3 = find(lambda l: l.strip() == 'const int64_t nw = (int64_t)((nvu + 31u) / 32u);', i1, 'nw decl')
i4 = find(lambda l: l.strip() == 'qct.SetValue((uint32_t)q, (uint32_t)cntq);', i3, 'qct write')
assert i4 > i3 + 10

new = [
    '                // [v358 · 第 153 炮] 压实改用**官方 265 行 L152–L157 的同形态**：',
    '                //   CompareScalar 位压缩 → GatherMask 取命中下标。dst = sel（oTT 的 int32 视图，不交叠 src0）；',
    '                //   src0 = ixs（恒等表）⇒ sel[r] = 第 r 个命中的**块内**下标（升序，掩码序 = 扫描序）。',
    '                //   相对第 152 炮的「标量扫 nw(≤64) 个掩码字」：读次数降到 nh(≤32)，零字不再逐个读。',
    '                PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 → GatherMask 读掩码',
    '                uint64_t selv = 0;',
    '                GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);',
    '                PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）',
    '                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);',
    '                int64_t nh = (int64_t)selv;',
    '                if (nh > (int64_t)NB) { nh = (int64_t)NB; }   // 防御：出参异常时不许越读 UB',
    '                for (int64_t r = 0; r < nh && cntq < kk; ++r) {',
    '                    const int64_t g = nbase + (int64_t)sel.GetValue((uint32_t)r);',
    '                    // [v350 · E] ignore_same_index = 取出时逐槽跳过（与 v332 标量内层逐位同口径）',
    '                    if (!(a.ignSame && g == qbase + q)) {',
    '                        RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);',
    '                        ++cntq;',
    '                    }',
    '                }',
]
t = t[:i1] + new + t[i4:]

txt = '\n'.join(t)
assert '\r' not in txt
assert not [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
assert 'PRINTF' not in txt and 'getenv' not in txt
assert 'GatherMask(sel, ixs,' in txt
assert 'mk32w' not in txt
assert 'V352_LSB' not in txt.split('constexpr')[-1] or True
with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)

md5 = hashlib.md5(txt.encode('utf-8')).hexdigest().upper()
print('kernel %d B  %d lines  md5 %s' % (len(txt.encode('utf-8')), len(t), md5))

NOTES = u"""# v358-gmask —— 第 153 炮：稠密扫的**压实**从「标量扫掩码字」换成 `GatherMask`

## §1 血统与唯一变量
基线 = 第 152 炮 `v355-mkword-novec`（真机 **8/8 Pass**，c3 提速 13.24×）。
本发**只改一件事**：`RadiusGridScan` 内层「按 32 点一个 `uint32` 掩码字做标量展开」→
`CompareScalar` 位压缩 + `GatherMask(sel, ixs, mask_u32, true, nvu, {1,1,0,0}, selv)`（**官方 265 行 L152–L157 的逐字形态**）。
载入、`d2` 算法与累加次序、自剔除「取出时逐槽跳过」、`cntq/kk` 截断、空槽 `(-1,-1)` 收尾、
门控 `!FP16 && !a.seg && a.n >= 2048` 全部一字不动 ⇒ c1/c2/c7/c8 **构造性 no-op**。

## §2 成本动机（第 152 炮读数校准）
每查询每块的掩码读次数 = `nw = ceil(valid/32) ≤ 64`，而向量侧 `d2` = 9 条指令 × 2048 lane。
命中不足 `K` 的**稀疏查询必须读满 64 个字**（且 64 个字里几乎全是 0，白读）
⇒ 标量侧与向量侧同量级甚至更大 ⇒ 这是 c3–c6 剩余成本的大头。
`GatherMask` 把读次数压到 `nh ≤ 32`（还省掉"零字判断"那一次读），代价是一条满 lane 的向量指令。

## §3 为什么这次敢用 `GatherMask`
第 146–151 炮六连崩时 `GatherMask` 与 `CreateVecIndex` **同时**在代码里，分不开；
第 152 炮把两者**一起摘掉**就 Pass 了 ⇒ 二者至少一个坏，但**都没被单独判过**。
本发**只放回 `GatherMask`**（`CreateVecIndex` 仍不在代码里，恒等表用标量 `SetValue` 造）
⇒ 若崩，`GatherMask` 即定罪犯，本条线永久关闭；若过，稠密臂拿到压实收益。

## §4 预期（发前登记）
- c3/c4/c5/c6：**Pass**，且 µs 明显下降（掩码读从 64 次/查询/块降到 ≤32 次，稀疏查询收益最大）。
- c1/c2/c7/c8：不进 `RadiusGridScan` ⇒ 应留在 46.0 / 14.6 / 62.7 / 17.5 µs 附近（漂 >±10% 则归因失效）。

## §5 读法（判决表）
| 读数 | 判决 | 下一步 |
|---|---|---|
| 8/8 Pass 且 c3–c6 下降 | 压实路径可用 | 逐格对账 `t/tbest`；再谈「掩码扫剩下那部分」与写端 |
| 8/8 Pass 但 c3–c6 不动 | `GatherMask` 与标量扫等价耗时 | 说明标量环不是大头 ⇒ 转攻向量 9 条指令 / 写端 |
| 任一格 **507035 / RE** | `GatherMask` 是真机病灶（定罪） | 永久退回 v355 形态，别再碰这两个 API |
| 任一格 **WA** | 压实语义错（升序 / 位序 / 出参） | 先只改 `sel` 的读取口径重发，不动别的 |

## §6 附注
- `ixs` 恒等表落在**已有槽位** `oIX`（第 152 炮删掉 `CreateVecIndex` 后保留未删），本发把它填上 ⇒ **UB 布局零改动**（所有槽地址与 v355 逐字节相同）。
- `sel` 复用 `oTT` 的 int32 视图（`tt` 在 `d2` 算完后即无用，且与本发 src0 不交叠）。
"""
with io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(NOTES)

# README / NOTE_v355 各自加上一行指向
rp = os.path.join(DST, 'README.md')
r = io.open(rp, encoding='utf-8', newline='').read()
r = r.replace('# v355-mkword-novec', '# v358-gmask（血统 = v355-mkword-novec）', 1)
if 'v358-gmask' not in r.split('\n')[0]:
    r = u'# v358-gmask\n\n> 血统 = 第 152 炮 `v355-mkword-novec`（8/8 Pass）。唯一变量：压实改用 `GatherMask`（官方 265 行 L152–L157 形态）。\n\n' + r
with io.open(rp, 'w', encoding='utf-8', newline='\n') as f:
    f.write(r)

print('NOTES %d B' % len(NOTES.encode('utf-8')))
print('OK 产出:', DST)
