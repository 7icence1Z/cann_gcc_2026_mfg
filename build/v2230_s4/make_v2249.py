# -*- coding: utf-8 -*-
"""生成 ops/radius/v2249-c5-postsort-ins（血统 v2221-s4pack-c4dma）。

唯一变量：`qn <= 8` 的格跳过整池 `RadiusSortPoolG` 前排序，改为对每条查询压实出的
`nh` 个 `j` 做**纯标量**后排序（`nh<=1` 跳过 / `2..16` 插入 / `>16` 希尔）。
零新 API：只用 `LocalTensor::GetValue/SetValue`（热路径已用上千次）+ 一次 `S_V`。

类型核实：`u.dd` 是 `LocalTensor<float>`（L3813 `Muls(u.dd, u.ppj, …)` 反证），
`GatherMask` 把 `u.ppj` 的 4 B 字原样搬进去 ⇒ `u.dd` 里是**整数 j 的 float 值**。
`j <= n <= 65 536 < 2^24` ⇒ float 比较与整数比较**逐位等价**，无精度风险。
"""
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2249-c5-postsort-ins')

A1 = ('            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
      '   // [v2045] 任意长度整池排好')
A1N = '''            //   ===== [v2249 · POSTSORT-INS] `qn <= 8` 的格**不排整池** =====
            //   `probe10` 实测：c5（`qn = 3`）`al = 811` 的池只产出 `nh <= 8`（44.7% 的查询 `nh == 0`）；
            //   c4（`qn = 24`）`nh in [9,32]`。整池排序（c5 16 527 MrgSort）只为决定这几个数的顺序。
            //   池不排序时坐标面与 `j` 面都保持池序、逐点对齐 ⇒ 距离/掩码不受影响，
            //   只需在压实之后对每条查询的 `nh` 个 `j` 做后排序。`qn > 8`（c4）逐查询后排序不划算，保持原路。
            const bool postS = spOK && (!useHalo) && (qn <= 8);
            if (spOK && (!useHalo) && (!postS)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好'''

A2 = '''                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));'''
A2N = '''                        if (postS) {
                            //   ===== [v2249 · POSTSORT-INS] 只排这 `nh` 个命中（纯标量，零新 API）=====
                            //   `nh <= 1` 天然有序；`2..16` 插入排序；`>16` 希尔排序（步长 3h+1）。
                            //   `u.dd[tq*as + i]` 是整数 `j` 的 float 值（`j < 2^24` ⇒ 比较逐位等价于整数）。
                            for (int32_t tq = 0; tq < nb; ++tq) {
                                const int32_t hn = (int32_t)nhv[tq];
                                if (hn <= 1) { continue; }
                                LocalTensor<float> hv = u.dd[(uint32_t)(tq * as)];
                                int32_t hstep = 1;
                                while (hstep < hn / 3) { hstep = 3 * hstep + 1; }
                                for (; hstep >= 1; hstep /= 3) {
                                    for (int32_t ii = hstep; ii < hn; ++ii) {
                                        const float v = hv.GetValue((uint32_t)ii);
                                        int32_t jj = ii - hstep;
                                        while (jj >= 0 && hv.GetValue((uint32_t)jj) > v) {
                                            hv.SetValue((uint32_t)(jj + hstep),
                                                        hv.GetValue((uint32_t)jj));
                                            jj -= hstep;
                                        }
                                        hv.SetValue((uint32_t)(jj + hstep), v);
                                    }
                                }
                            }
                            SetFlag<HardEvent::S_V>(0);   // 标量写完 `u.dd` → 下游 `Cast` 读：整批一次
                            WaitFlag<HardEvent::S_V>(0);
                        }
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));'''

NOTES = '''# v2249-c5-postsort-ins

## 血统
父包 **`v2221-s4pack-c4dma`**（`op_kernel/radius.cpp` 338 009 B / 6 079 行，
md5 `3a9117f4cbec71b55c9dc38203abcd38`）。本包只改 `op_kernel/radius.cpp` 两处。

## 唯一变量
`qn <= 8` 的格取消整池前排序 `RadiusSortPoolG`，改为**纯标量命中后排序**。

1. **L5081 加门**：`postS = spOK && !useHalo && (qn <= 8)`；`postS` 为真时不调 `RadiusSortPoolG`。
2. **L5208 前插入**：对每条查询 `u.dd[tq*as .. +nh)` 的 `nh` 个 `j` 做希尔/插入排序，
   然后**整批一次** `SetFlag/WaitFlag<HardEvent::S_V>(0)`（不逐查询发 `PIPE_ALL`）。
   **不做任何向量写**（无 `Duplicate`、无非 32 B 对齐写 ⇒ 不触 `507035`）。

## 算法
- `nh <= 1`：跳过（c5 有 44.7% 的查询 `nh == 0`，白拿）；
- `2 <= nh <= 16`：插入排序（`hstep` 从 1 起，即纯插入）；
- `nh > 16`：希尔排序，步长 `1, 4, 13, 40, …`（`h = 3h + 1` 直到 `h >= nh/3`），`O(n^1.25)` 级。

## 类型核实（关键）
- `u.dd` = `LocalTensor<float>`（L3813 `Muls(u.dd, u.ppj, …)` 反证）。
- `GatherMask` 把 `u.ppj` 的 4 B 字**原样**搬进 `u.dd` ⇒ `u.dd` 里是**整数 `j` 的 float 值**。
- `j <= n <= 65 536 < 2^24` ⇒ float 比较与整数比较**逐位等价**，不存在精度/负数风险。
- `[nh, as)` 区间不动（里面是 `-1.0f` 毒值，`nc8 = (min(nh,kk)+7)&~7 <= kk <= 64` 保证 `Cast` 不读到）。

## 为什么与 `v2221` 逐字节等价
`RadiusSortPoolG` 的唯一作用 = 让 `GatherMask` 压出来的命中**已按 `j` 升序**，于是取前 `min(nh,k)`
就是题面要的扫描序前 K。后排序把同一批命中重新按 `j` 升序排列，再取前 `min(nh,k)`
⇒ **集合与顺序逐字节相同**。池内每点唯一（每格只被本查询的圈扫到一次）⇒ `j` 无重复。

## 预期（`[MODEL]`，价律 A）
- c5 每格 `RadiusSortPoolG ≈ 2 143 cycle`；后排序 `3 查询 × (nh=8 希尔的 2 趟 ≈ 237)` ≈ 900/格
  ⇒ **≈ −58% 排序开销 ≈ 全格 −15%**。
- c4 一字不动（`qn = 24` ⇒ 门不成立）。

## 预登记判据
c5 `194.153 → < 175` 算兑现。**反证**：c4 任何 >0.5% 抖动、或 34 用例任一非逐字节一致 ⇒ 作废。

## 状态
未提交平台。
'''


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    for a in (A1, A2):
        assert t.count(a) == 1, (t.count(a), a[:50])
    t = t.replace(A1, A1N, 1).replace(A2, A2N, 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
    print('[v2249] %d B / %d 行  CRLF=%d' % (len(t.encode('utf-8')), t.count('\n') + 1, t.count('\r\n')))


if __name__ == '__main__':
    main()
