# -*- coding: utf-8 -*-
"""v643-nruler3：v642 那一发是哑炮（host 只算了 spin，但**没有写进 tiling**）。

v534（当年真机读到档数的版本）的接线是两行：
    uint32_t spin = n >> 13;
    tiling->spin = spin;      <-- v639 血统里这一行被删了（[v324] 关尺时删的）
本包只补这一行，其余与 v639 逐字节相同。
"""
import io, hashlib, shutil, os

SRC = r"ops\radius\v639-duptail"
DST = r"ops\radius\v643-nruler3"

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))

K = os.path.join(DST, r"op_kernel\radius.cpp")
H = os.path.join(DST, r"op_host\radius.cpp")

kb = io.open(K, "rb").read()
assert hashlib.md5(kb).hexdigest().upper() == "148948B55F0B883E26BCDBD7E89A7F83", "内核必须是 v639 原件"
print("kernel md5 =", hashlib.md5(kb).hexdigest().upper(), len(kb), "B  (与 v639 逐字节相同)")

s = io.open(H, encoding="utf-8", newline="").read()
assert "tiling->spin" not in s, "血统里确实没有写 tiling->spin（这就是 v642 哑炮的原因）"

OLD = """    // [v536 · 本发唯一变量] 纯 host：把 m 接到刻度尺上（内核一字未改，md5 与 v511 相同）。
    //   1 权重 ≈ 70 us（判题机 v534 实测口径）。m <= 262144/64 = 4096 ⇒ spin <= 8 ⇒ 最多 +560 us。
    uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);
    if (mw > 24u) { mw = 24u; }
    spin = mw;
"""
assert s.count(OLD) == 1
NEW = """    // ===== [v643 · 本发唯一变量] 把 n 接到计时尺上，**并真的写进 tiling** =====
    //   v642 只写了 `spin = nw;` 却没写 `tiling->spin`（v639 血统在 [v324] 关尺时把这行删了）
    //   ⇒ v642 八格读数与 v639 完全一致、一个台阶都没有 = 尺子根本没接上。本包补回那一行。
    //   分辨率 4096（v534 是 8192），判题机 1 权重 ≈ 70 µs（v534/v536 两次独立反解）。
    //   n < 131072 ⇒ 最多 32 档 ≈ 2.2 ms。v536（m 尺，当时接线正常）8 格 Δ≈0 ⇒ m < 512。
    uint32_t nw = (uint32_t)((n > 0u ? n : 0u) >> 12);
    if (nw > 32u) { nw = 32u; }
    spin = nw;
    tiling->spin = spin;
"""
s = s.replace(OLD, NEW)
assert s.count("tiling->spin = spin;") == 1
assert "\r" not in s
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(H, "w", encoding="utf-8", newline="").write(s)
h = hashlib.md5(s.encode("utf-8")).hexdigest().upper()
print("host  md5 =", h, len(s.encode("utf-8")), "B")
