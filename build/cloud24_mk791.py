# -*- coding: utf-8 -*-
"""[v791-seg3m] 让 `seg`（bx>1）形状走向量臂，并**逐字节复现**标量链的三种写序。

## 已证的链条（今天全部读数）

- `[判]` c4 = 631.9 µs / c6 = 387.5 µs，每点 ~31 / ~42 ns；`[判]` 反算 = 28 核 × 20480 点 × ~40 cycle
  （c6 = 20 核（wide_axis 钳）× 3 查询 × 6144 点）⇒ 标量链确认。
- `[机]` 同形状单批 **23.28 µs** vs 2 批 **746 µs**（32×，`js4_c4` / `j4s2`）⇒ 差距只在派发。
- `[机]` v790 三分支探针：`js4_c4`（单批）三条臂**都进**（mismatch 0→224）；`j4s2`（2 批）**一条都没进**
  （mismatch 恒 1412）⇒ 多批确实走标量链，且**在标量链之前没有任何臂**接住它。
- `[码]` UB 布局（`GridScan` L1012-1032）里**没有 k** ⇒ `ubEnd` 与 k 无关 ⇒ 稠密臂不会因 k 大而 `return false`。
- `[码]` `gate322 = (bx>1||by>1) && (fp16||k>=64||d>=3) && n<131072` ⇒ **判题 c4/c6 落在这支**：
  `probe = 0`、`bhead = 1` ⇒ 标量链写序 = **本批 `[xb,xbe)` 升序 ++ 全数组 `[0,n)` 升序**（带重复），截到 k。

## 三种写序（本包全部覆盖，逐槽等价）

| 门（`a.bhead` / `a.probe`） | 标量链写序 | 用臂输出 `H`（全局升序命中表）重建 |
|---|---|---|
| `bhead=1` | `[xb,xbe) ++ [0,n)` | `{h∈H: xb≤h<xbe} ++ H` |
| `probe=1, bhead=0` | v313 三区探针 | `H[0..ch) ++ {h≥xbe} ++ {h<xb}`（`ch` = 批内命中数） |
| 两者皆 0 | `[xb,n) ++ [0,xb)` | `{h≥xb} ++ {h<xb}` |

`cnt == k`（`H` 被臂截断）或 `cnt > 64`（栈缓冲上限）⇒ 该查询交回 `RadiusScanQuery` 原样重扫。
其余一律 `RadiusPut` 写（尊重 `a0/b0` 窗口），尾部 `(-1,-1)`。

闸：`a.seg && a.bx > 1 && a.n >= 4096 && (a.k & 7) == 0 && a.k <= 512`

用法: python -X utf8 -B build/cloud24_mk791.py
"""
import hashlib
import pathlib
import shutil

BASE = "v784-utable32"
NEW = "v791-seg3m"

HELPER = r'''
// ===== [v791 · 本包唯一新增] seg（bx>1）向量臂的**行重建**（三种写序全覆盖）=====
//   标量链在这种形状上有三支，取决于 host 的 gate322：
//     bhead=1        ⇒ 本批 [xb,xbe) 升序 ++ 全数组 [0,n) 升序（带重复），截 k
//     probe=1        ⇒ v313 三区：头 = 全局升序前 ch 个，尾 = [xbe,n) ++ [0,xb)
//     两者皆 0        ⇒ 环绕：[xb,n) ++ [0,xb)
//   向量臂给出的行 H = 全局升序命中表（截 k，空槽 -1）⇒ 按上表重排即**逐槽等价**。
//   cnt==k（H 被截断）/ cnt>64（栈缓冲上限）⇒ 交回标量链原样重扫。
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
            int64_t ch = 0;                                   // 批内命中数（v313 的头长）
            for (int64_t t = 0; t < cnt; ++t) { if (buf[t] >= xb && buf[t] < xbe) { ++ch; } }
            int64_t w = 0;
            if (a.bhead) {                                    // B ++ (A ++ B ++ C)
                for (int64_t t = 0; t < cnt && w < kk; ++t) {
                    if (buf[t] >= xb && buf[t] < xbe) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
                }
                for (int64_t t = 0; t < cnt && w < kk; ++t) {
                    RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w;
                }
            } else if (a.probe) {                             // 头 = F[0:ch]，尾 = [xbe,n) ++ [0,xb)
                for (int64_t t = 0; t < ch && w < kk; ++t) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
                for (int64_t t = 0; t < cnt && w < kk; ++t) {
                    if (buf[t] >= xbe) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
                }
                for (int64_t t = 0; t < cnt && w < kk; ++t) {
                    if (buf[t] < xb) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
                }
            } else {                                          // 环绕：[xb,n) ++ [0,xb)
                for (int64_t t = 0; t < cnt && w < kk; ++t) {
                    if (buf[t] >= xb) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
                }
                for (int64_t t = 0; t < cnt && w < kk; ++t) {
                    if (buf[t] < xb) { RadiusPut(a.o0, a.o1, slot + w, i, buf[t], a0, b0, a1, b1); ++w; }
                }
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
    // ===== [v791 · 本包唯一变量] seg（bx>1）也走向量臂，返回后按 host 门重建整行 =====
    //   判题 c4 631.9 µs / c6 387.5 µs（每点 ~31/~42 ns）；同形状单批真机 23.28 µs。
    //   `gate322` 对这两种形状成立 ⇒ bhead 写序；本包三支全实现，闸只认形状与 k。
#ifdef RADIUS_HAVE_VEC
    if (a.seg && a.bx > 1 && a.n >= 4096 && (a.k & 7) == 0 && a.k <= 512) {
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

    anchor = ("template <int DD, bool FP16>\n"
              "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,")
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, HELPER.strip("\n") + "\n" + anchor, 1)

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
        f"- **唯一变量**：`RadiusRunRange` 标量 seg 循环之前加一条带闸的 `RadiusGridScan`；臂返回后由新增 "
        f"`RadiusSegFix` **按 host 门重建整行**（`bhead` / `probe` / 环绕 三支全实现），"
        f"`cnt==k`、`cnt>64` 交回 `RadiusScanQuery` 重扫。\n"
        f"- 依据：`[判]` c4 631.9 / c6 387.5 µs，每点 ~31/~42 ns vs 向量 ~4.9 ns/点；`[机]` 同形状单批 23.28 µs "
        f"vs 2 批 746 µs；`[机]` v790 三分支探针（单批三臂全进、2 批一臂未进）；`[码]` `ubEnd` 无 k 项、"
        f"`gate322` 对 c4/c6 成立。\n"
        f"- 预登记判据：① `_suite_vec` 29/29；② 真机 `j4s2`（fp32 D2 m=28 k=64 n=20480，2 批）746 → **< 100 µs**；"
        f"③ 判题 8/8 Pass、precision 全 1 且 c4、c6 双降（期望 c4 631.9 → < 200，c6 387.5 → < 100）。\n"
        f"- 未发（等发炮）。\n",
        encoding="utf-8", newline="\n")
    print(f"kernel md5 {hashlib.md5(out).hexdigest().upper()} {len(out) - len(raw):+d} B")


if __name__ == "__main__":
    main()
