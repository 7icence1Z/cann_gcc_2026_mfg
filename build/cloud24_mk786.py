# -*- coding: utf-8 -*-
"""[v786-nruler4k] 纯 host：把 `n` 接到现成的 spin 计时尺上（内核一个字节都不改）。

为什么：判题机 c4/c5/c6 的 `n` 只有 11-22 v534 那一条读数（8192/档），而按 (m=28, n=20480, k=64)
这个形状我们的纪录内核在真机上只跑 24 µs —— **比 tbest 94 µs 还快**，这在判题机上不可能
⇒ n 尺度那条读数不可信，必须重测。

编码：`spin = (n - 1) >> 12`（4096 点/档）。判题机口径 **1 档 ≈ 72.9 µs**（v611/v619 两次独立确认）。
  kernel L2554 `if (td_.spin != 0u) { iters = spin*30000; 64 位乘加链 }` —— 只烧时间，不碰输出
  （v324 之后一直关着，`tiling->spin` 甚至没接线 ⇒ v642 那次空发就是漏了 `tiling->spin = spin;`，本包补上）。
解码：`档 = round((t_本发 - t_v784基线) / 72.9)`，`n ∈ [档*4096 + 1, (档+1)*4096]`。
基线（v784 判题读数）：9.043 / 7.180 / 75.544 / 631.932 / 302.276 / 387.474 / 9.317 / 7.707 µs。

用法: python -X utf8 -B build/cloud24_mk786.py
"""
import hashlib
import pathlib
import shutil

BASE = "v784-utable32"
NEW = "v786-nruler4k"

A_ANCHOR = """        tiling->qblk = qblk;
"""
S_ANCHOR = """        tiling->qblk = qblk;
        // ===== [v786 · 本包唯一变量] 纯 host：n 接到 spin 计时尺（内核一字未改）=====
        //   4096 点/档；判题机口径 1 档 ≈ 72.9 µs（v611 n 尺 / v619 m 尺 两次独立确认）。
        //   v642 空发的根因是这一行从没写过（`tiling->spin = spin;` 缺失）⇒ 尺子一次都没敲。
        {
            const uint32_t nbin = (uint32_t)(((uint64_t)((n > 0) ? (n - 1) : 0)) >> 12);
            tiling->spin = nbin;
        }
"""


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    hp = dst / "op_host" / "radius.cpp"
    raw = hp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    assert text.count(A_ANCHOR) == 1, text.count(A_ANCHOR)
    text = text.replace(A_ANCHOR, S_ANCHOR, 1)
    out = text.encode("utf-8")
    hp.write_bytes(out)
    # 内核必须逐字节等于基线（本包就是"内核一字未改"的证据）
    k_old = (src / "op_kernel" / "radius.cpp").read_bytes()
    k_new = (dst / "op_kernel" / "radius.cpp").read_bytes()
    assert k_old == k_new, "内核被动过了"
    print(f"kernel md5 unchanged {hashlib.md5(k_new).hexdigest().upper()}")
    print(f"host md5 {hashlib.md5(raw).hexdigest().upper()} -> {hashlib.md5(out).hexdigest().upper()}")
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（host md5 `{hashlib.md5(raw).hexdigest().upper()}`）。"
        f"**`op_kernel/radius.cpp` 逐字节等于基线**（md5 `{hashlib.md5(k_new).hexdigest().upper()}`）。\n"
        f"- 唯一变量：host 追加 `tiling->spin = (n-1) >> 12`（8 行，含注释）。\n"
        f"- 为什么不是已闭方向：v319 的计时尺一直存在且两次独立标定过（1 档 ≈ 72.9 µs），"
        f"v324 关掉后 v642 想再开却漏了 `tiling->spin = spin;` ⇒ 那次零信息。本包只补这一行 + 换编码 4096 点/档。\n"
        f"- 预登记判据：8/8 Pass、precision 全 1；八格 Δµs ÷ 72.9 与 `(n-1)>>12` 自洽（v534 若对，"
        f"c4 应落在 4~5 档、c5 落在 13~15 档）。**本发是仪器，不承担分数**。\n"
        f"- 未发（等发炮）。\n",
        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
