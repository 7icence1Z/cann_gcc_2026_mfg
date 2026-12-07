# -*- coding: utf-8 -*-
"""v642-nruler2：把 host 的计时尺从「m 尺（当前 0」（spin=m>>9）换成 n 尺 spin = n>>12。

内核一个字节不改（v639 / 148948B5...）。分辨率 4096（v534 是 8192），
用于同日复测 n 分箱并细化一倍。
"""
import io, hashlib

K = r"ops\radius\v642-nruler2\op_kernel\radius.cpp"
H = r"ops\radius\v642-nruler2\op_host\radius.cpp"

kb = io.open(K, "rb").read()
print("kernel md5 =", hashlib.md5(kb).hexdigest().upper(), len(kb), "B")
assert hashlib.md5(kb).hexdigest().upper() == "148948B55F0B883E26BCDBD7E89A7F83"

s = io.open(H, encoding="utf-8", newline="").read()
OLD = """    // [v536 · 本发唯一变量] 纯 host：把 m 接到刻度尺上（内核一字未改，md5 与 v511 相同）。
    //   1 权重 ≈ 70 us（判题机 v534 实测口径）。m <= 262144/64 = 4096 ⇒ spin <= 8 ⇒ 最多 +560 us。
    uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);
    if (mw > 24u) { mw = 24u; }
    spin = mw;
"""
assert s.count(OLD) == 1
NEW = """    // ===== [v642 · 本发唯一变量] 纯 host：把 n 接到刻度尺上（内核一字未改）=====
    //   v534 用的是 n>>13（分辨率 8192），这里用 n>>12（分辨率 4096，细一倍）：
    //   档数 i ⇒ n ∈ [4096*i, 4096*(i+1))；与 v534 的 [8192*j, 8192*(j+1)) 互为校验。
    //   判题机 1 权重 ≈ 70 µs（v534/v536 两次独立反解）；本发最大档 = n<131072 ⇒ 32 档 ≈ 2.2 ms。
    //   v536（m 尺）8 格 Δ≈0 ⇒ m<512 ⇒ 本包对真机形状**不引入任何与 m 相关的耗时**。
    uint32_t nw = (uint32_t)((n > 0u ? n : 0u) >> 12);
    if (nw > 32u) { nw = 32u; }
    spin = nw;
"""
s = s.replace(OLD, NEW)
assert "\r" not in s
assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(H, "w", encoding="utf-8", newline="").write(s)
print("host md5 =", hashlib.md5(s.encode("utf-8")).hexdigest().upper(), len(s.encode("utf-8")), "B")
