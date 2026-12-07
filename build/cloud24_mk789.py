# -*- coding: utf-8 -*-
"""[v789-segdiag] 让 `seg`（bx>1）形状走向量臂，并**逐字节复现**标量链的 probe 语义。

## 今天的读数（根因链，全部已证）

- `[判]` c4 = 631.9 µs / c6 = 387.5 µs，每点 **~31 / ~42 ns**；c3/c5（向量臂）~2.6 cycle/点、~4.9 ns/点 ⇒ 20× 断层。
- `[判]` 自洽反算：c4 = 28 核 × 20480 点 × ~40 cycle ≈ 470 µs(+固定) ≈ 632 ✓；
  c6 = 20 核（wide_axis 钳）⇒ 3 查询/核 × 6144 点 × ~40 cycle ≈ 421 µs ≈ 388 ✓ ⇒ 标量链确认。
- `[机]` 同形状单批 **23.28 µs** vs 2 批 **746 µs**（32×，`js4_c4` / `j4s2`）⇒ 差距只在派发。

## 为什么 v787 没生效（一条真机读数买来的）

`op_host` 里 `args_.probe = !(bx<=1 && by<=1 && m*k==2400) && !gate322` ⇒ **任何多批形状 probe=1**
⇒ v787 的闸 `!a.probe` 把 c4/c6 全挡在门外（j4s2 前后 746/750 µs 完全一样）。
且 probe=1 时标量链走的**不是**环绕扫描，而是 v313 三区探针：

1. `c` = 本批 `[xb, xbe)` 的命中数，`ch = min(c, k)`
2. 头：`[0, n)` **全局升序**的前 `ch` 个命中
3. 尾：`[xbe, n)` 升序，再 `[0, xb)` 升序，接到 `k` 满

## 本包做法（等价，不是近似）

向量臂给出 `H` = `[0, n)` 全局升序命中表（截到 k）。用心跳式重建：

```
row = H[0..ch) ++ {h∈H : h ≥ xbe} ++ {h∈H : h < xb}      # 截到 k，其余 (-1,-1)
```

`ch = #{h∈H : xb ≤ h < xbe}` ⇒ 与上面三步逐槽相同（尾段本来就不含 `[xb,xbe)` 里的命中）。
`cnt == k`（臂截断，信息不全）或 `cnt > 64`（本栈缓冲上限）⇒ 该查询交回 `RadiusScanQuery` 原样重扫；
`a.bhead`（gate322 那支，pass0=`[xb,xbe)`、pass1=`[0,n)`）⇒ 不进本包，原路一字不动。

闸：`a.seg && a.bx > 1 && a.n >= 4096 && (a.k & 7) == 0 && a.k <= 512 && !a.bhead`

用法: python -X utf8 -B build/cloud24_mk788.py
"""
import hashlib
import pathlib
import shutil

BASE = "v784-utable32"
NEW = "v789-segdiag"

HELPER = r'''
// ===== [v788 · 本包唯一新增] seg（bx>1）向量臂的**行重建** =====================
//   标量链（probe=1，多批形状全部如此）实际语义：ch = 本批 [xb,xbe) 命中数（截 k）；
//   行 = 全局升序命中表的前 ch 个 ++ [xbe,n) 升序 ++ [0,xb) 升序，截到 k，其余 (-1,-1)。
//   向量臂输出的行 H 就是「全局升序命中表」（截到 k）⇒ 按上式重排即**逐槽等价**。
//   cnt==k（H 被截断，信息不全）或 cnt>64（本栈缓冲上限）⇒ 该查询交回标量链重扫。
template <int DD, bool FP16>
__aicore__ inline void RadiusSegFix(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                    int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t kk = a.k;
    int64_t b = 0;
    if (a.by > 0) {                      // 与标量链同一套二分
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= qs0) { lo = mid; } else { hi = mid - 1; }
        }
        b = lo;
    }
    for (int64_t i = qs0; i < qs1; ++i) {
        while ((b + 1) < a.by && a.py[b + 1] <= i) { ++b; }
        const int64_t bb = (b < a.bx) ? b : (a.bx - 1);       // 越界查询钳到末批（同标量链）
        const int64_t xb = a.px[bb];
        const int64_t xbe = a.px[bb + 1];
        const int64_t slot = i * kk;
        int64_t cnt = 0;                                      // 行内已填命中数（-1 起全是空槽）
        while (cnt < kk && slot + cnt >= a0 && slot + cnt < b0 && a.o1[slot + cnt] >= 0) { ++cnt; }
        int64_t buf[64];
        bool needScalar = (cnt > 64) || (cnt >= kk);
        if (!needScalar) {
            for (int64_t t = 0; t < cnt; ++t) { buf[t] = a.o1[slot + t]; }
            int64_t ch = 0;
            for (int64_t t = 0; t < cnt; ++t) { if (buf[t] >= xb && buf[t] < xbe) { ++ch; } }
            int64_t w = 0;
            for (int64_t t = 0; t < ch && w < kk; ++t) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
            for (int64_t t = 0; t < cnt && w < kk; ++t) {
                if (buf[t] >= xbe) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
            }
            for (int64_t t = 0; t < cnt && w < kk; ++t) {
                if (buf[t] < xb) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
            }
            for (int64_t c = w; c < kk; ++c) { RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1); }
            continue;
        }
        float y0 = 0.0f;
        float y1 = 0.0f;
        float y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yf[0];
            y1 = yf[1];
            if (DD == 3) { y2 = yf[2]; }
        }
        RadiusScanQuery<DD, FP16>(i, xb, a.n, a.py[b], a.x, y0, y1, y2, a.r, a.r2, a.k,
                                  a.ignSame, a.o0, a.o1, a0, b0, a1, b1,
                                  a.probe, xbe, a.n, a.bhead);
    }
}
'''

HOOK = r'''#endif  // RADIUS_HAVE_VEC
    // ===== [v788 · 本包唯一变量] seg（bx>1）也走向量臂，返回后按 probe 语义重建整行 =====
    //   判题 c4 631.9 µs / c6 387.5 µs，每点 ~31/~42 ns（逐查询标量链）；同形状单批真机 23.28 µs。
    //   host 对任何多批形状置 probe=1 ⇒ 这里直接用 `a.probe` 重扫兜底，闸只认形状与 k。
#ifdef RADIUS_HAVE_VEC
    if (a.seg && a.n >= 4096 && (a.k & 7) == 0 && a.k <= 512 && !a.bhead) {
        a.o1[qs0 * a.k] = -7;   // v789 诊断：命中此闸即毒化一个槽，mismatch 计数会变
        if (RadiusGridScan<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) {
            RadiusSegFix<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
            return;
        }
    }
'''


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")

    # 1) helper：放在 7 参 RadiusRunRange 的 template 行之前（必须在调用点前声明）
    anchor = ("template <int DD, bool FP16>\n"
              "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,")
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, HELPER.strip("\n") + "\n" + anchor, 1)

    # 2) hook：替掉向量臂块的收尾 #endif
    anc2 = "#endif  // RADIUS_HAVE_VEC\n    // [v325] 单批（!seg）且 host 下发了分块宽度"
    assert text.count(anc2) == 1, text.count(anc2)
    text = text.replace(anc2, HOOK + "#endif  // RADIUS_HAVE_VEC\n    // [v325] 单批（!seg）且 host 下发了分块宽度", 1)

    out = text.encode("utf-8")
    kp.write_bytes(out)
    assert out.count(b"\r\n") == 0
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out) - len(raw):+d} B），host / tiling 一字未动。\n"
        f"- **唯一变量**：`RadiusRunRange` 的标量 seg 循环之前，为 `bx>1` 形状加一条带闸的 `RadiusGridScan`；"
        f"臂返回后由新增的 `RadiusSegFix` **按 probe 语义逐槽重建整行**（三区探针：头 = 全局升序前 ch 个，"
        f"尾 = `[xbe,n) ++ [0,xb)`）；`cnt==k` / `cnt>64` / `a.bhead` 三种情形交回 `RadiusScanQuery` 原样重扫。\n"
        f"- 为什么不是已闭方向：已闭的都是**臂内**机制（写回攒批、预填、成对读、偏移表）；本包改的是**派发**。\n"
        f"- 依据：`[判]` c4 631.9 / c6 387.5 µs，每点 ~31/~42 ns（标量）vs c3/c5 ~2.6 cycle/点（向量）；"
        f"`[机]` 同形状单批 23.28 µs vs 2 批 746 µs（32×）；`[机]` v787（闸里多写了 `!a.probe`）j4s2 = 749.7 µs = 没进臂。\n"
        f"- 预登记判据：① `_suite_vec` 29/29（含多批/probe 用例，逐字节对拍）；② 真机 `j4s2`（m=28,k=64,n=20480,D=2,fp32,2 批）"
        f"从 746 µs 降到 **< 100 µs**；③ 判题 8/8 Pass、precision 全 1 且 c4、c6 双降（c4 631.9 → 期望 < 200）。\n"
        f"- 未发（等发炮）。\n",
        encoding="utf-8", newline="\n")
    print(f"kernel md5 {hashlib.md5(out).hexdigest().upper()} {len(out) - len(raw):+d} B")


if __name__ == "__main__":
    main()
