# -*- coding: utf-8 -*-
"""[v787-segvec] 让 `seg`（bx>1）形状也走向量臂 —— 判题 c4/c6 的全部代价就在这里。

## 为什么（今天的根因，全部是读数）

- `[判]` c4 = 631.9 µs / c6 = 387.5 µs，每点成本 **~31 / ~42 ns**；而 c3/c5（向量臂）是 ~2.6 cycle/点、~4.9 ns/点
  ⇒ 20 倍断层 = 逐查询标量链 vs 向量臂。
- `[判]` 三轴自洽反算：c4 = 28 核 × 20480 点 × ~40 cycle = 819k cycle ≈ 470 µs（+固定成本 ≈ 632 ✓）；
  c6 = 20 核（`wide_axis` 钳）⇒ 3 查询/核 × 6144 点 × ~40 cycle ≈ 421 µs（实测 388 ✓）⇒ **标量链确认**。
- `[机]` 同形状单批 23.7 µs vs 2 批(seg) **740.7 µs**（`driver3`，31×）；`[判]` 与 `[机]` 在 c1 上只差 0.3% ⇒ 机器等价。
- 派发：`RadiusRunRange` 里 fp32 的进臂门是 `(!a.seg || a.bx == 1)`，fp16 同 ⇒ **bx>1 一律落到标量链**。

## 唯一变量

在 `RadiusRunRange` 的标量 seg 循环**之前**加一条带闸的向量臂调用（闸不过/臂返回 false ⇒ 原路一字不动），
并在臂返回后做**行内循环左移** `RadiusSegRotate`，把臂的「`[0,n)` 升序命中」还原成标量链的
「从 `px[b]` 起环绕」顺序 ⇒ **与基线逐字节等价**（顶满 k 的行交回 `RadiusScanQuery` 重扫，它会在第 k 个命中处早退）。

闸（全部可证、只认形状不认格号）：`a.seg && a.bx > 1 && a.n >= 4096 && (a.k & 7) == 0 && a.k <= 512 && !a.probe && !a.bhead`
  ⇒ c4(n≈20480)、c6(n≈6144) 进；c2/c8(n<4097) 不进；µs 四格结构不变。

用法: python -X utf8 -B build/cloud24_mk787.py
"""
import hashlib
import pathlib
import shutil

BASE = "v784-utable32"
NEW = "v787-segvec"

HELPER = r'''
// ===== [v787 · 本包唯一新增] seg（bx>1）向量臂的**顺序还原** =====================
//   向量臂按 `[0, n)` 升序写出命中；标量链（v307 起）按「从 px[b] 起环绕」= `[px[b],n) ++ [0,px[b])` 写。
//   二者只差一个**循环左移**：c = 行内 id < px[b] 的命中个数。命中数 < k 时逐字节相等（左移 c 位）；
//   顶满 k 的行（臂按 `[0,n)` 截断，与环绕截断的选择不同）交回 `RadiusScanQuery` 重扫 —— 它会在第 k 个
//   命中处早退，代价可忽略。`o0` 平面全填 i，与顺序无关 ⇒ 只搬 `o1`。
template <int DD, bool FP16>
__aicore__ inline void RadiusSegRotate(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t kk = a.k;
    int64_t b = 0;
    if (a.by > 0) {                      // 与标量链同一套二分：查询 q0 落在 y 的哪个 batch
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
        const int64_t bb = (b < a.bx) ? b : (a.bx - 1);      // 越界查询钳到末批（与标量链一致）
        const int64_t xb = a.px[bb];
        const int64_t slot = i * kk;
        int64_t cnt = 0;
        while (cnt < kk && a.o1[slot + cnt] >= 0) { ++cnt; }
        if (cnt >= kk) {                                     // 顶满 ⇒ 交回标量链（早退）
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
                                      a.ignSame, a.o0, a.o1, a0, b0, a1, b1);
            continue;
        }
        int64_t c = 0;
        while (c < cnt && a.o1[slot + c] < xb) { ++c; }
        if (c == 0 || c >= cnt) { continue; }                // 无需移动
        for (int64_t r = 0; r < c; ++r) {                    // 循环左移 1，重复 c 次
            const int64_t first = a.o1[slot];
            for (int64_t t = 0; t + 1 < cnt; ++t) { a.o1[slot + t] = a.o1[slot + t + 1]; }
            a.o1[slot + cnt - 1] = first;
        }
    }
}
'''

HOOK = r'''#endif  // RADIUS_HAVE_VEC
    // ===== [v787 · 本包唯一变量] seg（bx>1）也走向量臂，返回后做顺序还原 =====
    //   今天的判题读数：c4 631.9 µs / c6 387.5 µs，每点 ~31/~42 ns（逐查询标量链）；
    //   同形状单批只要 23.7 µs（真机）⇒ 20~31×。闸只认形状（n≥4096、k%8==0、k≤512、非 probe），
    //   臂自身 fail-closed（UB 超预算 return false）⇒ 不过就走下面的原路，一字不动。
#ifdef RADIUS_HAVE_VEC
    if (a.seg && a.bx > 1 && a.n >= 4096 && (a.k & 7) == 0 && a.k <= 512 && !a.probe && !a.bhead) {
        if (RadiusGridScan<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) {
            RadiusSegRotate<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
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

    # 1) 插入 helper：放在 7 参 `RadiusRunRange` 的 **template 行之前**（必须在调用点之前声明，
    #    且不能插在 template 行与签名行之间，否则会被并进那条函数定义）
    anchor = ("template <int DD, bool FP16>\n"
              "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,")
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, HELPER.strip("\n") + "\n" + anchor, 1)

    # 2) 插入 hook：在 `#endif  // RADIUS_HAVE_VEC` 之后、`// [v325] 单批...` 之前
    assert text.count(HOOK) == 0
    anc2 = "#endif  // RADIUS_HAVE_VEC\n    // [v325] 单批（!seg）且 host 下发了分块宽度"
    assert text.count(anc2) == 1, text.count(anc2)
    text = text.replace(anc2, HOOK + "#endif  // RADIUS_HAVE_VEC\n    // [v325] 单批（!seg）且 host 下发了分块宽度", 1)

    out = text.encode("utf-8")
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"+{len(out) - len(raw)} B），host 与 tiling 一字未动。\n"
        f"- **唯一变量**：`RadiusRunRange` 标量 seg 循环之前加一条带闸的 `RadiusGridScan` + 新增 `RadiusSegRotate`\n"
        f"  （把臂的 `[0,n)` 升序命中循环左移 c 位 = 标量链的「从 `px[b]` 起环绕」顺序；顶满 k 的行交回\n"
        f"  `RadiusScanQuery` 重扫）⇒ **与基线逐字节等价**，只有速度不同。\n"
        f"- 为什么不是已闭方向：已闭的是「写回/预填/成对读/偏移表」这些**臂内**机制；本包改的是**派发**\n"
        f"  （bx>1 从标量链改成向量臂）。判题读数证明 c4/c6 每点 ~31/~42 ns（标量），c3/c5 ~2.6 cycle/点（向量）。\n"
        f"- 依据：`[判]` c4 631.9 / c6 387.5 µs；`[机]` 同形状单批 23.7 µs vs 2 批 740.7 µs（driver3，31×）；\n"
        f"  `[判]`vs`[机]` 在 c1 上差 0.3% ⇒ 机器等价 ⇒ 差距只能来自派发。\n"
        f"- 预登记判据：① `_suite_vec` 29/29（含多批用例，逐字节对拍标量链）；② 真机 `j4s2`（m=28,k=64,\n"
        f"  n=20480,D=2,fp32,2 批）从 **740.7 µs 降到 < 100 µs**；③ 判题 8/8 Pass 且 precision 全 1，\n"
        f"  c4 与 c6 必须双降（c4 631.9→ 期望 < 200）。\n"
        f"- 未发（等发炮）。\n",
        encoding="utf-8", newline="\n")
    print(f"kernel md5 {hashlib.md5(out).hexdigest().upper()} +{len(out) - len(raw)} B")


if __name__ == "__main__":
    main()
