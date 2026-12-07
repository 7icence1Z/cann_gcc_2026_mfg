# -*- coding: utf-8 -*-
"""v871-packet512 = v870 + `u.packet` 2048 → 512（追加删注释保持净负增长）。

机制：`RadiusCellGroup` 的候选缓冲一到 `u.packet` 就 flush 给 `RadiusCellExact`。
  判题密度 10~20% ⇒ 2048 个候选里 ~200~400 个命中，远多于 k=64；
  一旦查询满 K，`RadiusCellExact` 里现成的 `if (count == a.k) continue;` 会把它整条跳过
  ⇒ 后续 packet 不再为该查询付**任何**向量算术。
  但 packet=2048 时通常一个格只有 1 个 packet ⇒ 跳不过任何东西。
  降到 512 ⇒ 一个格 ~4~6 个 packet ⇒ 绝大多数查询在第 1~2 个 packet 内满 K，其余全跳。

**顺序不变（契约关键）**：packet 只改变"何时刷新缓冲"，缓冲始终按全局点索引升序累积
  ⇒ 第 1 个 packet 内的前 64 个命中就是全局前 64 个 ⇒ first-K 逐槽同值。
**不动 `slab`(2048) / 不动组尺寸(512)** ⇒ 每核全量扫描遍数仍 = ceil(nc/40) = 2 ⇒ 滤波项不涨（v865 的失败点）。
"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v870-slim-mech")
DST = pathlib.Path("ops/radius/v871-packet512")
REF = pathlib.Path("ops/radius/v848-clamp-gridpair/op_kernel/radius.cpp")
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")

OLD = "static constexpr int slab = 2048, packet = 2048, capacity = packet + slab;"
assert t.count(OLD) == 1, t.count(OLD)
NEW = ("static constexpr int slab = 2048, packet = 512, capacity = packet + slab;\n"
       "    // [v871 · 本包唯一常量] packet 2048 -> 512：候选缓冲按索引升序分段刷新，"
       "满 K 的查询被跳过；slab/组尺寸不动 ⇒ 扫描遍数不变。")
t = t.replace(OLD, NEW)
p.write_text(t, encoding="utf-8", newline="\n")

b = p.read_bytes()
ref = len(REF.read_bytes())
print("v848 %d B | 本包 %d B | 净 %+d B" % (ref, len(b), len(b) - ref))
print("CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
print("packet=512:", b"packet = 512" in b, "| slab 未动:", b"slab = 2048" in b)
