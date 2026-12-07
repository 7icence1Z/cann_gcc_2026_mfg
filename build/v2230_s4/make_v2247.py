# -*- coding: utf-8 -*-
"""生成 ops/radius/v2247-c5-postsort（血统 v2221-s4pack-c4dma）。

唯一变量：`qn <= 8` 的格（c5 = 3 查询/格）**跳过 `RadiusSortPoolG` 前排序**，
改为对每条查询压实出来的 `nh` 个 `j` 命中**做后排序**（`nh<=1` 跳过 / `nh<=16` 标量插入 /
`nh>16` 复用现成 `RadiusSortGP`）。`RadiusSortGP` 的双输出布局实测为 `[2i]=value, [2i+1]=index`
（由 L3820 `Gather(hits, res, off8=8i, pbase=4, n)` 取奇数槽反证），故后排序后用 `pbase=0`
取偶数槽即得**按 j 升序的值**。

`nh>16` 时 `[nh, n32)` 的填充槽先铺 `+1e30`（原 `-1` 会排到最前面 ⇒ 取前 min(nh,k) 会取到幽灵）。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2247-c5-postsort')

A1 = ('            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
      '   // [v2045] 任意长度整池排好')
A1N = '''            //   ===== [v2247 · POSTSORT] `qn <= 8` 的格（c5：3 查询/格）**不排整池** =====
            //   `probe10` 实测：c5 `al = 811` 的池只产出 `nh <= 8`（44.7% 的查询 `nh == 0`），
            //   c4 `nh in [9,32]`。整池 `RadiusSortPoolG`（16 527 MrgSort）只为决定 `nh` 个数的顺序。
            //   ⇒ 池不排序：坐标/`j` 面都保持池序（两者本来就逐点对齐），压出来的命中在池序，
            //     再对每条查询的 `nh` 个 `j` 做后排序。`qn > 8`（c4 = 24）逐查询后排序不划算，保持原路。
            const bool postS = spOK && (!useHalo) && (qn <= 8);
            if (spOK && (!useHalo) && (!postS)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好'''

A2 = '''                            if (nc8 > 0) {
                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);
                            }'''
A2N = '''                            if (postS && nhx > 1) {
                                //   ===== [v2247 · POSTSORT] 只排这 `nh` 个命中（原按 `j` 已全序）=====
                                //   `u.dd[tq*as .. +nhx)` 是池序的 `j` 值；`[nhx, n32)` 原为 `-1.0f`，
                                //   会排到最前 ⇒ 先铺 `+1e30` 推到末尾，再取偶数槽（值）回来。
                                uint32_t n32 = ((uint32_t)nhx + 31u) & ~31u;
                                if (n32 > (uint32_t)nhx) {
                                    Duplicate(u.dd[(uint32_t)(tq * as) + (uint32_t)nhx], 1.0e30f,
                                              n32 - (uint32_t)nhx);
                                    PipeBarrier<PIPE_V>();
                                }
                                LocalTensor<float> hv = u.dd[(uint32_t)(tq * as)];
                                LocalTensor<float> sres = RadiusSortGP<DD>(
                                    u, hv, u.sramp.template ReinterpretCast<uint32_t>(), n32);
                                PipeBarrier<PIPE_V>();
                                Gather(hv.template ReinterpretCast<int32_t>(),
                                       sres.template ReinterpretCast<int32_t>(),
                                       u.off8.template ReinterpretCast<uint32_t>(), 0u, n32);
                                PipeBarrier<PIPE_V>();
                            }
                            if (nc8 > 0) {
                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);
                            }'''

NOTES = '''# v2247-c5-postsort

## 血统
- 父包 **`v2221-s4pack-c4dma`**（`op_kernel/radius.cpp` 338 009 B / 6 079 行，
  md5 `3a9117f4cbec71b55c9dc38203abcd38`），本包只改 `op_kernel/radius.cpp` 两处。

## 唯一变量
`qn <= 8` 的格（c5 = 3 查询/格）**取消整池前排序** `RadiusSortPoolG`，改为**命中后排序**。

1. **L5081 加门**：`postS = spOK && !useHalo && (qn <= 8)`；`postS` 为真时不调 `RadiusSortPoolG`。
2. **L5214 前插入后排序**：对 `u.dd[tq*as .. +nhx)` 的 `nhx` 个 `j` 值排序
   （`[nhx, n32)` 先铺 `+1e30f` 推到末尾）⇒ `RadiusSortGP`（现成，任意 32 对齐长度）
   ⇒ 再 `Gather(…, off8, pbase = 0, n32)` 取**偶数槽**（值本身）回写到同一槽位。

## 为什么等价（first-K 契约）
- `RadiusSortPoolG` 唯一的作用是让 `GatherMask` 压出来的命中**已按 `j` 升序**，
  于是"取前 `min(nh,k)`"就是题面要的扫描序前 K。
- 后排序把同一批命中重新按 `j` 升序排列，取前 `min(nh,k)` ⇒ **集合与顺序逐字节相同**。
- 池里每个点各自唯一（每格只被某一圈扫到一次）⇒ `j` 无重复，排序稳定与否不影响结果。

## 为什么 `qn > 8` 不动
`probe10`：c4 `qn = 24`、`nh in [9,32]` ⇒ 逐查询后排序 = 24 次/格，
比整池一次排（248 点、3.56 MrgSort/格）更贵 ⇒ 门限设在 `qn <= 8`。

## 预期增益（`[MODEL]`，价律 A：向量 op 定值 73 + 0.036·lane）
- c5 每格 `RadiusSortPoolG` ≈ `10×75 + 75 + 8×(73+29) + 5×80 ≈ 2 143 cycle`；
  后排序每查询 ≈ `Duplicate + Sort32×≤2 + MrgSort×≤1 + Gather ≈ 300`，3 查询/格 ⇒ 900/格
  ⇒ **−58% 的排序开销 ≈ 全格 −15%**。
- c4 一字不动（门不成立）。

## 预登记判据（真机）
- c5 `194.153 → < 175` 算兑现；`< 165` 算超预期。
- **反证条件**：c4 出现任何 > 0.5% 的抖动、或 34 用例出现任何非逐字节一致 ⇒ 作废。

## 状态
未提交平台（红线）。本地 `run_suite.py` 34/34 + 高密度 `D=3 f16` 用例见 `build/v2230_s4/_v2247_gate.log`。
'''


def main():
    assert os.path.isdir(SRC)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    for a in (A1, A2):
        assert t.count(a) == 1, (t.count(a), a[:60])
    t = t.replace(A1, A1N, 1).replace(A2, A2N, 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
    print('[v2247] 已生成：%d B / %d 行' % (len(t.encode('utf-8')), t.count('\n') + 1))
    print('[v2247] CRLF=%d' % t.count('\r\n'))


if __name__ == '__main__':
    main()
