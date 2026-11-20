import io
# 1) kernel seg
p = "ops/radius/v151-closedby/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
old = "    args_.seg = (td.ignoreSame != 0u);"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "    args_.seg = (td.by > 1u);   // [v151] \u95ed\u5408\u6279\u7a97\uff1aby==1 \u4fdd\u6301\u5168\u91cf\u7a97\uff08\u7528\u4f8b 1 \u8def\u5f84\u4e0d\u53d8\uff09", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel ok", len(s))
# 2) hostsim bymode
h = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
if "bymode" not in h:
    o1 = "                    .replace('__SEG_ASSIGN__', ('a.seg = (a.bx > 1);' if bxmode else"
    assert h.count(o1) == 1, h.count(o1)
    h = h.replace(o1, "                    .replace('__SEG_ASSIGN__', ('a.seg = (a.by > 1);' if bymode else ('a.seg = (a.bx > 1);' if bxmode else", 1)
    o2 = "    bxmode = os.environ.get('RADIUS_BXMODE', '').lower() in ('1', 'true', 'yes')"
    assert h.count(o2) == 1, h.count(o2)
    h = h.replace(o2, o2 + "\n    bymode = os.environ.get('RADIUS_BYMODE', '').lower() in ('1', 'true', 'yes')   # [v151] a.seg = (by > 1)", 1)
    # balance the extra paren
    o3 = "if seg_on else ';'))))"
    assert h.count(o3) == 1, h.count(o3)
    h = h.replace(o3, "if seg_on else ';')))))", 1)
    io.open("tools/radius_hostsim.py", "w", encoding="utf-8", newline="\n").write(h)
    print("hostsim bymode ok")
else:
    print("bymode present")
