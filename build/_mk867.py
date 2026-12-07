# -*- coding: utf-8 -*-
"""v867-nopadcheck = v848 + 快路径的 64 次标量校验降到 7 次（两条都可从构造上证明）。

改动只有两处：
 ① `RadiusCellGroup` 的填充槽：除 `packed(3) = -1` 外，把 `packed(0..DD-1)` 也填 FAR(1e30f)
    ⇒ 填充槽的距离 ≈ 1e60 = inf > r2 ⇒ **结构上进不了掩码** ⇒ `nh` 只数真实命中。
 ② `RadiusCellExact` 快路径的干跑校验（原 64 次 `ids.GetValue`）：
    - 仍需一次"末位非负"保险（升序 ⇒ 前 kk 个全 ≥0）；
    - `ignSame` 时 id==i 在升序表里至多出现一次 ⇒ 二分 6 次代替逐读 k 次。
"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v848-clamp-gridpair")
DST = pathlib.Path("ops/radius/v867-nopadcheck")
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")

# ---- ① 填充槽也填 FAR ----
OLD1 = """        for (int j=end; j<used; ++j) { u.packed(3).SetValue(j,-1.0f); }"""
assert t.count(OLD1) == 1, ("p1", t.count(OLD1))
NEW1 = """        // [v867 · 改动一] 填充槽的**坐标**也填 FAR(1e30f)：原版只把 `packed(3)` 填 −1，坐标是上一
        //   packet 的残留 ⇒ 它们的距离有可能 ≤ r2 而蒙过掩码，于是精确复核段必须逐个判 `id>=0`。
        //   填 FAR 后距离 = (1e30−ys)² = inf > r2 ⇒ **结构上进不了掩码** ⇒ 掩码只对应真实命中。
        //   （本仓 FAR 用 1e30 有先例：fixture 的 FAR 填充、以及 v3xx 的远端填充。）
        for (int j=end; j<used; ++j) {
            for (int d=0; d<DD; ++d) { u.packed(d).SetValue(j, 1.0e30f); }
            u.packed(3).SetValue(j,-1.0f);
        }"""
t = t.replace(OLD1, NEW1)

# ---- ② 快路径校验：64 次 → 7 次 ----
OLD2 = """            for (int j=0; ok && j<kk; ++j) {
                float v = ids.GetValue((uint32_t)j);
                if (!(v >= 0.0f)) { ok = 0; break; }
                if (a.ignSame && (int)v == (int)i) { ok = 0; break; }
            }"""
assert t.count(OLD2) == 1, ("p2", t.count(OLD2))
NEW2 = """            // [v867 · 改动二] 原版逐读 kk 次做干跑校验（64 × 7.4 cycle ≈ 474 cycle/查询，占 24%）。
            //   两条性质都能从构造上证明，于是只剩 1(+6) 次标量读：
            //   性质 A「前 kk 个都非负」：`hits` 是**按 lane 升序**压实出来的，填充槽在 `[end, used)` 的
            //     尾部 lanes ⇒ 压实后位于表尾；而改动①已让填充槽进不了掩码 ⇒ `nh` 全是真实命中。
            //     升序 ⇒ 只需查第 kk−1 个（末位）非负即可推得前 kk 个全非负。
            //   性质 B「id == i 至多出现一次」：id 严格升序 ⇒ 至多一次 ⇒ 二分 log2(256) ≤ 8 次代替 kk 次。
            if (ok) {
                float last = ids.GetValue((uint32_t)(kk-1));
                if (!(last >= 0.0f)) { ok = 0; }
                if (ok && a.ignSame) {
                    int lo = 0, hi = kk-1, hit = 0;
                    while (lo <= hi) {
                        int mid = (lo+hi) >> 1;
                        int v = (int)ids.GetValue((uint32_t)mid);
                        if (v == (int)i) { hit = 1; break; }
                        if (v < (int)i) { lo = mid+1; } else { hi = mid-1; }
                    }
                    if (hit) { ok = 0; }
                }
            }"""
t = t.replace(OLD2, NEW2)

p.write_text(t, encoding="utf-8", newline="\n")
b = p.read_bytes()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
print("FAR pad:", b"1.0e30f" in b, "| bisect:", b"while (lo <= hi)" in b)
