import io
p = 'ops/radius/v2145-c5-break/op_kernel/radius.cpp'
t = io.open(p, encoding='utf-8', newline='').read()
old = """                // ===== [v2145 · c5-break] 槽宽 `as` = 池长 `al`，撤掉 256 lane 的向上取整 =====
                //   父包 `as = (al+255)&~255`：`al` 本身已是 64 lane 对齐（`al64`），而 256 只是
                //   "看起来整"的浪费。c5（D=3 fp16）实测 `al ≈ 864` ⇒ `as = 1024`，**每条查询每轮白算
                //   160 lane**，落在 3×`Mul` + 2×`Add` + 1×`CompareScalar` 上 = **960 lane/查询**
                //   （全查询 lane 的 7.9%，见 build/v2145_lane_out 的逐区域账本）。
                //   本包只用 `as = al`："""
new = """                // ===== [v2145 · c5-break] 槽宽 `as` = 池长 `al`，撤掉 256 lane 的向上取整 =====
                //   父包 `as = (al+255)&~255`：`al` 本身已是 64 lane 对齐（`al64`），256 只是为了
                //   "看起来整"。凡 `al` 不在 256 倍数上的格，白算 (as-al) lane，落在
                //   3×`Mul` + 2×`Add` + 1×`CompareScalar` 这 6 条 `as` 宽 op 上。
                //   实测（build/v2145_lane_out，c5 d3-k64 r=0.1 bn=40，128 查询/核）：
                //     `al` 加权均值 864，父包 `as` 加权均值 912 ⇒ 平均只白算 48 lane/查询
                //     （多数格的 `al` 恰好贴着 256 倍数），6 条 op ⇒ 288 lane/查询 = 全量 lane 的 −2.41%。
                //   本包只用 `as = al`："""
assert old in t
t = t.replace(old, new, 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched')

# 定位新语句行号
L = t.split('\n')
for i, l in enumerate(L):
    if 'const int32_t as = (int32_t)al;' in l:
        print('new stmt line', i + 1)
    if 'v2145 · c5-break' in l:
        print('comment line', i + 1)
print('CRLF', open(p, 'rb').read().count(b'\r\n'), 'bytes', len(open(p, 'rb').read()))
