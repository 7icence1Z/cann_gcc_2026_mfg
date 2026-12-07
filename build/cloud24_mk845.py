# -*- coding: utf-8 -*-
"""v845-yscache：把「每格查询点」从 GM 裸读改成复用分类段已经解交错好的 UB 平面。

机制（唯一变量，跨两个函数但同一件事）：
  1. `RadiusCellRows`（分类段）里，查询点在做掩码之前就已经被 `RadiusCellLoad` DMA 进
     `u.plane(d)`（解交错形态）。原来只取出「下标」写进 `u.rows`，坐标被丢掉，随后
     `RadiusCellGroup` 又对每条查询用 `RadiusLoadPoint` **从 GM 逐条裸读**一遍。
     本包在取下标的同时，把**前 512 条**的坐标顺手写进 `u.ys`（它就是精确复核用的那 6 KiB 缓冲，
     `3×512` float，而 c4 每格 325 条、c5 每格 128 条 ⇒ 通常整格都装得下）。
  2. `RadiusCellGroup` 的前导：若 `first+nq <= 512`（缓存覆盖本批）则从 `u.ys` 取坐标（UB 读），
     否则**原样回退** `RadiusLoadPoint` 的 GM 裸读（fail-closed）。

为什么逐位等价：
  · 缓存里的值就是 `u.plane(d)` 里同一 lane 的同一个 float32 —— 与 `RadiusLoadPoint` 从 GM 读出的
    是同一份数据的同一次解交错结果（fp16 走 `u.halves → Cast → u.raw → Gather`，与裸读 `RadiusHalf2Float`
    的取值相同；fp32 就是同一个 float）⇒ 逐位同值。
  · `u.ys` 的写是幂等的：`RadiusCellGroup` 原本就会写同一个值。
  · 别名安全：本批读的下标是 `first+q`、写的下标是 `q`，且 `first+q >= q`；被写掉的 `q` 之后不会再被读
    （后面要读的是更大的 `first+q'`）⇒ 无自覆盖。`first==0` 时读写同址、同值 ⇒ 幂等。
  · UB 末端一字节不增（`u.ys` 本来就是 3×512）⇒ 不碰 UB 预算，理论上也不碰非 cells 臂的格。

代价：分类段每条存活查询多 DD 次 UB 标量读（~2.5 cycle）。收益：省掉每核 c4 650 次 / c5 128 次
**标量 GM 读**。价格待 v844 的实测决定（若 GM 裸读便宜，本包应当读成「中性」而不是「更快」）。
"""
import hashlib
import pathlib
import shutil

NAME = "v845-yscache"
SRC = "v810-rowdma2-nof2"

OLD1 = """        uint64_t count = 0;
        GatherMask(u.hits, u.stride.ReinterpretCast<int32_t>(), words, true, (uint32_t)len, {1,1,0,0}, count);
        PipeBarrier<PIPE_ALL>();
        for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }"""

NEW1 = """        uint64_t count = 0;
        GatherMask(u.hits, u.stride.ReinterpretCast<int32_t>(), words, true, (uint32_t)len, {1,1,0,0}, count);
        PipeBarrier<PIPE_ALL>();
        for (int j=0; j<(int)count; ++j) {
            int lane = (int)(u.hits.GetValue(j)/(4*DD));
            int qi = found++;
            u.rows.SetValue(qi, st + lane);
            // ===== [v845 · 机制] 前 512 条查询的坐标顺手落进 u.ys =====
            //   此刻 u.plane(d) 正是本 slab 的解交错结果 ⇒ 同一份数据的同一次解交错，
            //   与 RadiusLoadPoint 从 GM 裸读的取值逐位相同。found>512 时只缓存前 512 条，
            //   调用方按 first+nq<=512 判定命中，否则回退 GM 裸读（fail-closed）。
            if (qi < 512) {
                for (int d=0; d<DD; ++d) { u.ys.SetValue(d*512+qi, u.plane(d).GetValue((uint32_t)lane)); }
            }
        }"""

OLD2 = """    float lo[3]={}, hi[3]={};
    for (int q=0; q<nq; ++q) {
        float p[3];
        RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);
        for (int d=0; d<DD; ++d) {"""

NEW2 = """    float lo[3]={}, hi[3]={};
    // ===== [v845 · 机制] 本批查询的坐标若已被分类段缓存进 u.ys（前 512 条），就不再去 GM 裸读 =====
    //   别名安全：本批读下标 first+q、写下标 q，且 first+q >= q；被写掉的 q 之后不会再被读。
    const bool ycached = (first + nq) <= 512;
    for (int q=0; q<nq; ++q) {
        float p[3];
        if (ycached) {
            for (int d=0; d<DD; ++d) { p[d] = u.ys.GetValue(d*512+first+q); }
            if (DD < 3) { p[2] = 0.0f; }
        } else {
            RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);
        }
        for (int d=0; d<DD; ++d) {"""


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    assert text.count(OLD1) == 1, f"anchor1 {text.count(OLD1)}"
    assert text.count(OLD2) == 1, f"anchor2 {text.count(OLD2)}"
    out = text.replace(OLD1, NEW1, 1).replace(OLD2, NEW2, 1).encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**把「每格查询点」的 GM 裸读换成复用分类段已解交错好的 UB 平面。未发炮。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk845.py`

## 唯一变量（一处机制，两个落点）

1. `RadiusCellRows` 末段（原 L1512–1515）：取查询下标的同时，把**前 512 条**的坐标写进 `u.ys`
   （`u.ys` 就是精确复核本来要用的 `3×512` float 缓冲，**UB 末端一字节不增**）。
2. `RadiusCellGroup` 前导（原 L1600–1611）：`first+nq <= 512` 时从 `u.ys` 取坐标，否则**原样回退**
   `RadiusLoadPoint` 的 GM 裸读（fail-closed，覆盖 `found>512` 的那些格）。

## 为什么不是已封方向

- 已封的「写回族」（v835/v838/v378/…）动的是**输出侧**的 GM 标量存与 DMA；本包动的是**输入侧**
  「每格查询点」的 GM 标量读，且**不新增任何 API**（只用 `LocalTensor::GetValue/SetValue`，v658 已证真机可用）。
- 与 v839（建候选向量算术）不重叠：那在建候选，这在查询前导。

## 等价性论证（逐条）

1. **同值**：缓存值 = `u.plane(d)` 同一 lane 的 float32，就是本次 `RadiusCellLoad` 解交错的结果；
   `RadiusLoadPoint` 从 GM 读的是同一份源码数据。fp32 同一个 float；fp16 都是
   `half → float`（`Cast(CAST_NONE)` 与 `RadiusHalf2Float` 取值一致）⇒ 逐位同值。
2. **幂等**：`RadiusCellGroup` 原本就对 `u.ys[d*512+q]` 写同一个值。
3. **别名**：读下标 `first+q`、写下标 `q`，`first+q >= q`，被写掉的 `q` 之后不会被读（后续读更大下标）；
   `first==0` 时读写同址同值 ⇒ 幂等。
4. **失效回退**：`found > 512` ⇒ 只有前 512 条被缓存，`first+nq > 512` 的批走原 GM 路径
   ⇒ 任何形状都正确，只是收益打折。

## 预期与预登记判据（全部 `[UNVERIFIED]`）

- 收益上限 = v844 量出的「一次全量标量 GM 读」的价（c4 650 次/核、c5 128 次/核）；
  实现后应拿到其中的大部分，减去分类段新增的 DD×2.5 cycle/条（c4 ≈ 3 µs 量级）。
- **兑现**：`c4 ≤ v810 − 30 µs` ∧ `c5 ≤ v810 − 8 µs` ∧ 8/8 Pass ∧ precision 全 1 ∧ 五个非 cells 格 ±2%。
- **作废**：`c4` 在 ±10 µs 噪声内（说明 GM 裸读本来就便宜，这条线关闭）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8 必须全 PASS。反证包要求「收窄」型破坏
（放宽盒不会被 cells 套件检出，已实测）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
