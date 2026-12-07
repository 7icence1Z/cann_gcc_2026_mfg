import io

p = r'ops\radius\v2557-c4scalar\op_kernel\radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

reps = [
    ("// [v2557] `dstA` = 格号产出平面（**按值传视图**）。父包固定写 `u.cidA`，调用方再逐点标量拷一份到\n"
     "//   `cidP`；本包改成把产出平面直接指到 `cidP` 的目标段 ⇒ 那份逐点标量拷贝整段消失。\n"
     "//   `dstA` 必须与 `cidB..cidE`（加倍中转）不别名：调用方给 `u.cidA` 或 `cidP`（= `u.dd`），两者都满足。\n",
     "// [v2557] `dstA` = 格号产出平面（按值传视图）；父包固定 `u.cidA`，再由调用方逐点标量拷进 `cidP`。\n"
     "//   必须与 `cidB..cidE` 不别名；调用方给 `u.cidA` 或 `cidP`（= `u.dd`）都满足。\n"),
    ("    // [v2557] 查询段起点按 8 个 int32（32 B）对齐：真机向量写按 32 B 粒度落盘、不按 calCount 截断\n"
     "    //   ⇒ 点段尾部的溢出必须落在垫层里，不能压到查询段首。垫层最多 7 个 int32（28 B）。\n",
     "    // [v2557] 查询段起点按 8 int32（32 B）对齐：真机向量写按 32 B 落盘 ⇒ 点段尾部溢出落进垫层\n"),
    ("        // [v2557] 格号链**直接写进 `cidP` 平面**（原来写 `u.cidA` 后再逐点标量拷一份，见 NOTES.md）\n",
     "        // [v2557] 格号链直接写 `cidP` 目标段（省掉逐点标量拷贝）\n"),
    ("        // [v2557] 同点侧：直接落 `cidP` 的查询段（`qidBase` 已 32 B 对齐）\n",
     "        // [v2557] 同点侧，落 `cidP` 查询段（`qidBase` 已 32 B 对齐）\n"),
]
for o, n in reps:
    assert s.count(o) == 1, o[:50]
    s = s.replace(o, n)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)

b = io.open(p, 'rb').read()
t = b.decode('utf-8')
print('kernel B=%d lines=%d CRLF=%d delta=%d ctrl=%d' % (
    len(b), t.count('\n'), b.count(b'\r\n'), len(b) - 349317,
    len([c for c in t if ord(c) < 0x20 and c not in '\n\t'])))
