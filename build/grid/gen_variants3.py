# -*- coding: utf-8 -*-
"""v34：ign 分支把 x 邻居下标写成**批内局部下标** `j - px[b]`（而不是全球下标 j）。

动机（19:52 真机事实的直接推论）：v22 = 0.56875，全空 = 0.54375 ⇒ 我只多对了 60 个元素。
如果窗口形状只是"差一点"，会有大量配对恰好对上；**几乎全错**更像"两个坐标系对不上"——
torch_cluster 的 radius 内核返回的是 `x[b]` 内的局部下标，而输出槽位 row0 用的是全局查询号。
本档把 row1 换成局部下标，其余（批内窗、first-K、-1 补空）与 v22 完全一致。
"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v22')
KREL = os.path.join('op_kernel', 'radius.cpp')

ANCHOR_RANGE = """// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
"""

FUNC = """// [v34] 与 RadiusScanQuery 同形，但 row1 写的是**批内局部下标** `j - jbase`（jbase = px[b]）。
//   其余完全一致：批内窗 [xb, xe)、first-K、槽位不够补 (-1,-1)。
template <int DD, bool FP16>
__aicore__ inline void RadiusScanLocal(int64_t i, int64_t xb, int64_t xe,
                                       __gm__ uint8_t *xbase,
                                       float y0, float y1, float y2,
                                       float r2, int64_t k, int64_t jbase,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = 0;
    if (r2 > 0.0f && xb < xe) {
        for (int64_t j = xb; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                o0[slot + cnt] = i;
                o1[slot + cnt] = j - jbase;      // [v34] 局部下标
                ++cnt;
                if (cnt == k) { break; }
            }
        }
    }
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}

"""

CALL = "        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);\n"

NEW_CALL = """        if (a.seg) {
            // [v34] ign 分支：row1 写批内局部下标
            RadiusScanLocal<DD, FP16>(i, xb, xe, a.x, y0, y1, y2, a.r2, a.k, xb, a.o0, a.o1);
        } else {
            RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
        }
"""

NOTES = """# v34 —— ign 分支把 x 邻居下标写成「批内局部下标」`j - px[b]`

> 本目录 = **v22 的完整拷贝**，只改了 `op_kernel/radius.cpp`。基线 v22 = 非 ign 全量窗 `[0,N)` +
> ign 批内窗 `[ptr_x[b], ptr_x[b+1])` + 不剔除 + `r*r` + first-K。
> **新语义只在 `a.seg`（= `ignore_same_index` 为真）下生效**。

## 0. 与 v22 的差异

窗口、first-K、`-1` 补空、自配对处理**全部不变**；只把 ign 分支写进 row1 的值从**全局下标 `j`**
换成**批内局部下标 `j - px[b]`**（新函数 `RadiusScanLocal`，`jbase = xb`）。

**代码落点**：`RadiusScanLocal<DD,FP16>` 定义在 `RadiusRunRange` 之前（CORE 段内）；
`RadiusRunRange` 里原来那句唯一的 `RadiusScanQuery(...)` 调用改成 `if (a.seg) RadiusScanLocal(...) else RadiusScanQuery(...)`。

### 为什么押这一注

真机事实（19:52）：用例 2 = `D=3`、fp32、`bx>1`、`by>1`、`bx != by`、`K=32`、`M=75`（E=2400），
golden 只填 1095/2400 槽 = 45.6%，而 v22 = 0.56875、全空 `(-1,-1)` = 0.54375。
**只多对了 60 个元素（60/2400 = 2.5%）**。若只是窗口端点差几个点，批内配对里会有相当比例"恰好对上"；
"几乎全错"更像**两个下标坐标系对不上**：torch_cluster 的 radius 内核在批内返回局部邻居下标，
而我们把全局 `j` 写了进去 ⇒ 除批 0（局部 == 全局）之外全错。
本档的预测很硬：**若假设成立，读数应跳到 ≈0.95~1.0**（只剩批 0 之外的自配对/端点小误差）。

## 1. 本地对拍读数

{LOCAL_BLOCK}

### 为什么这个读数不能当证据

本地驱动（`tools/radius_hostsim.py`）直接构造 `RadiusCoreArgs`、**不经过 `SetTiling`**，`a.seg` 恒为
默认 `false` ⇒ 本地永远走 `RadiusScanQuery` 老路径，**`RadiusScanLocal` 一行都执行不到**。
所以本地读数必须与 v22 的 64/519 完全相同；它只证明"CORE 段能编译、老路径没改坏、
哨兵没抓到越界写"（另做过一次强制 `a.seg = c.ign` 的私有副本运行，见 `build/grid/logs/seg_v34.log`）。

## 2. 预期

- **用例 1（ign=false）：Pass 1.0，逐位不变**（`seg` 门控，非 ign 路径一字未动）。
- **用例 2（ign=true）：两分叉**
  - **≈1.0（0.9 以上）** ⇒ 命中：golden 的邻居下标是**批内局部**下标。这是目前唯一能同时解释
    "只填 45.6% 槽"与"我几乎全错"的单一假设，若中，把 `j - px[b]` 推广到所有 ign 路径即可收工。
  - **≈0.54375（= 全空）** ⇒ 局部下标假设错，且说明我的窗口/剔除使得**连原本对的 60 个也丢了**，
    那 60 个恰是"局部==全局"的批 0 配对 ⇒ 下一步查批号对齐（v31/v33）。
  - **≈0.56875（纹丝不动）** ⇒ 可疑：检查真机是否把 `ignore_same_index` 读成 0（那样 `seg=false`，
    本档等于 v22）。**读数与 v22 完全一致时，先怀疑门控没进**，而不是"假设被否"。
  - **低于 0.54375** ⇒ 有槽位写出去了但写错（比如把 `-1` 也减了 `xb`），查 `RadiusScanLocal` 的补空段。

## 3. 读法

1. 先看用例 1 是否 Pass（唯一回归门）。
2. 用例 2 只与 **v22 = 0.56875** 和 **全空 = 0.54375** 两个锚点比：
   - 跳到 0.9+ ⇒ 立刻按"局部下标"改所有 ign 相关路径（v22 + 局部下标就是最终形态）；
   - 落在 0.54375 ⇒ 立刻否掉局部下标，转 v32（紧凑拼接）/ v33（右端开）；
   - 落在 0.56875 ⇒ **先查门控**（是不是 `ignore_same_index` 没进 ign 分支），再谈假设。
3. 若读数在 0.60~0.90：说明部分批对上了 ⇒ 批号对齐方式依批次而变，
   下一步应打印每批的起始下标做对齐（这是 `v31` 想测但被 strict break 掩盖的东西）。

## 4. 风险与备注

- `RadiusScanLocal` 是标量循环（无 4 点展开），用例 2 的 M=75、N 不大，时间影响可忽略；
  但**如果**日后推广到全部 ign 用例，需要补展开（v22 的 `RadiusScanQuery` 有展开版可抄）。
- 局部下标若在 golden 里其实是"批内 x 的下标"且 `bx != by` 时 **y 与 x 的批不对齐**，
  那么局部下标还要配对的基准（`py[b]` vs `px[b]`）也可能不同；本档固定用 `px[b]`。
- 本档不改窗口形状，因此**与 v27/v28/v33 的结论正交**：局部下标若成立，应与其中胜者叠加。

## 5. 提交记录

| 时间 | SID | 总分 | 用例 1 | 用例 2 precision | 备注 |
|---|---|---|---|---|---|
| | | | | | |
"""


def main():
    dst = os.path.join(ROOT, 'ops', 'radius', 'v34')
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
    kpath = os.path.join(dst, KREL)
    src = open(kpath, encoding='utf-8').read()
    assert src.count(ANCHOR_RANGE) == 1
    assert src.count(CALL) == 1
    out = src.replace(ANCHOR_RANGE, FUNC + ANCHOR_RANGE, 1).replace(CALL, NEW_CALL, 1)
    open(kpath, 'w', encoding='utf-8', newline='\n').write(out)
    open(os.path.join(dst, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
    print('v34: kernel %d -> %d 字符' % (len(src), len(out)))


if __name__ == '__main__':
    main()
