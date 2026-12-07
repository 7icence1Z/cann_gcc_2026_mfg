import io

p = r'ops\radius\v2557-c4scalar\NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()

reps = [
    ("| 本包 kernel | **349 631 B / 6 218 行 / md5 `F5F0E7A1D0B7C0B7A2E9D8C1B4A6F3E2`（以 `Get-FileHash` 实测为准，见 §7）** |",
     "| 本包 kernel | **349 631 B / 6 218 行 / md5 `3A0292C90A7BF014F611FA1F54DA87C3`** |"),
    ("1. `op_kernel/radius.cpp` L4061–4072：`RadiusCsrCidInt` 增加第 10 个参数 `const LocalTensor<int32_t> &dstA`，",
     "1. `op_kernel/radius.cpp` L4060–4075：`RadiusCsrCidInt` 增加第 10 个参数 `const LocalTensor<int32_t> &dstA`，"),
    ("2. 同文件 L4522–4526：新增 `qidBase = cidBase + roundup8(npt)`（查询段起点 32 B 对齐），",
     "2. 同文件 L4523–4527：新增 `qidBase = cidBase + roundup8(npt)`（查询段起点 32 B 对齐），"),
    ("3. 同文件 L4560–4570（点侧）/ L4579–4589（查询侧）：`cidR = cidCache ? cidP[base] : u.cidA`",
     "3. 同文件 L4560–4570（点侧）/ L4579–4590（查询侧）：`cidR = cidCache ? cidP[base] : u.cidA`"),
    ("4. 同文件 L4799 / L4864 两处 fail-open 重算调用补 `u.cidA` 实参（语义不变）；\n   L4878 附近查询侧读取偏移 `cidBase + npt` → `qidBase`。",
     "4. 同文件 L4793 / L4858 两处 fail-open 重算调用补 `u.cidA` 实参（语义不变）；\n   L4872 附近查询侧读取偏移 `cidBase + npt` → `qidBase`。"),
    ("| 4808 | GET | 24 025 | 3.17 | 阶段 4 点散射：`raw.GetValue(...x)` |\n| 4811 | GET | 24 025 | 3.17 | 同上 y |\n| 4839 | GET | 24 025 | 3.17 | 阶段 4 点散射：读 `cidP` |\n| 4851 | SET | 24 025 | 3.17 | 阶段 4 点散射：游标 `cAccI.SetValue` |\n| 4808 | GET | 24 025 | 3.17 | （同上，第二次） |\n| 4565 | SET | 24 025 | 3.17 | 阶段 2 直方图 `cAcc.SetValue` |\n| 4567 | GET | 24 025 | 3.17 | 阶段 2 直方图 `cidR.GetValue` |\n| 4567 | GET | 24 025 | 3.17 | 阶段 2 直方图 `cAcc.GetValue` |",
     "| 4808 | GET | 24 025 | 3.17 | 阶段 4 点散射：`raw.GetValue(...x)`（同址出现 2 个站点） |\n| 4811 | GET | 24 025 | 3.17 | 同上 y |\n| 4839 | GET | 24 025 | 3.17 | 阶段 4 点散射：读 `cidP` 格号 |\n| 4851 | SET | 24 025 | 3.17 | 阶段 4 点散射：游标 `cAccI.SetValue` |\n| 4565 | SET | 24 025 | 3.17 | 阶段 2 直方图 `cAcc.SetValue` |\n| 4567 | GET | 24 025 | 3.17 | 阶段 2 直方图 `cAcc.GetValue` 与 `cidR.GetValue`（两站点同址） |"),
]
for o, n in reps:
    assert s.count(o) == 1, o[:60]
    s = s.replace(o, n)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)

b = io.open(p, 'rb').read()
t = b.decode('utf-8')
print('NOTES B=%d CRLF=%d ctrl=%d FFFD=%d' % (
    len(b), b.count(b'\r\n'),
    len([c for c in t if ord(c) < 0x20 and c not in '\n\t']), t.count('\ufffd')))
