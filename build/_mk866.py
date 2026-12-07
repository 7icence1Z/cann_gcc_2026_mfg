# -*- coding: utf-8 -*-
"""v866-probe-hitloop2x = v848 + 命中环的两处标量 UB 读各读两遍（放大器，恒等不自毁）。"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v848-clamp-gridpair")
DST = pathlib.Path("ops/radius/v866-probe-hitloop2x")
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")

# 放大点 1：命中环里的 ids.GetValue(j)（每条命中一次）
OLD1 = "            int id = (int)ids.GetValue(j);"
assert t.count(OLD1) == 1, ("p1", t.count(OLD1))
NEW1 = ("            // [v866 放大器] 同一次标量 UB 读再读一遍：编译器删不掉（结果参与恒等比较），数值不变。\n"
        "            int id = (int)ids.GetValue(j);\n"
        "            int id2 = (int)ids.GetValue(j);\n"
        "            if (id2 != id) { id = id2; }")
t = t.replace(OLD1, NEW1)

# 放大点 2：命中行登记里的 hits.GetValue(j)
OLD2 = "for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }"
assert t.count(OLD2) == 1, ("p2", t.count(OLD2))
NEW2 = ("for (int j=0; j<(int)count; ++j) {\n"
        "            // [v866 放大器] 同上：这一条标量 UB 读也读两遍。\n"
        "            int64_t hv = u.hits.GetValue(j);\n"
        "            int64_t hv2 = u.hits.GetValue(j);\n"
        "            if (hv2 != hv) { hv = hv2; }\n"
        "            u.rows.SetValue(found++, st + hv/(4*DD));\n"
        "        }")
t = t.replace(OLD2, NEW2)
p.write_text(t, encoding="utf-8", newline="\n")
b = p.read_bytes()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
