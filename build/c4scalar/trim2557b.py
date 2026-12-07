import io

p = r'ops\radius\v2557-c4scalar\op_kernel\radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

reps = [
    # 父包这两行注释描述的旧契约（"直接产出 u.cidA"）已被本包改掉 ⇒ 换成一行，净删字节
    ("    // [v2174] 三张 float 平面的本地句柄已退役：现在由 `RadiusCsrCidInt` 内部自己取\n"
     "    //   `u.tmp / u.hits(float 视图) / u.ppz`，并直接产出 int32 格号平面 `u.cidA`。\n",
     "    // [v2174] 三张 float 平面由 `RadiusCsrCidInt` 内部自取；[v2557] 产出平面改由 `dstA` 指定。\n"),
    ("// [v2557] `dstA` = 格号产出平面（按值传视图）；父包固定 `u.cidA`，再由调用方逐点标量拷进 `cidP`。\n"
     "//   必须与 `cidB..cidE` 不别名；调用方给 `u.cidA` 或 `cidP`（= `u.dd`）都满足。\n",
     "// [v2557] `dstA`：格号产出平面（按值传视图）；不得与 `cidB..cidE` 别名。\n"),
    ("        // [v2557] 格号链直接写 `cidP` 目标段（省掉逐点标量拷贝）\n", ""),
    ("        // [v2557] 同点侧，落 `cidP` 查询段（`qidBase` 已 32 B 对齐）\n", ""),
]
for o, n in reps:
    assert s.count(o) == 1, o[:50]
    s = s.replace(o, n)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)

b = io.open(p, 'rb').read()
t = b.decode('utf-8')
print('kernel B=%d lines=%d CRLF=%d delta=%d ctrl=%d FFFD=%d' % (
    len(b), t.count('\n'), b.count(b'\r\n'), len(b) - 349317,
    len([c for c in t if ord(c) < 0x20 and c not in '\n\t']), t.count('\ufffd')))
