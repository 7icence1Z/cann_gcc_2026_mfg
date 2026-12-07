# -*- coding: utf-8 -*-
"""建 v860-probe-hitstore2x：命中段的两次标量 GM 存原样再写一遍（同地址同值 ⇒ 幂等）。"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v848-clamp-gridpair")
DST = pathlib.Path("ops/radius/v860-probe-hitstore2x")
if DST.exists():
    raise SystemExit("EXISTS - abort")
shutil.copytree(SRC, DST)

p = DST / "op_kernel/radius.cpp"
t = p.read_text(encoding="utf-8")
OLD = """        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            ++count;
        }"""
assert t.count(OLD) == 1
NEW = """        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            // ===== [v860 · 本包唯一变量] 同一对存**原样再写一遍**，给「每次命中的标量 GM 写」定价 =====
            //   幂等：同地址、同值 ⇒ 输出逐字节不变（门禁必 PASS）。
            //   v809 的「整行 DMA 落盘」路径要删掉的正是这两条存 ⇒ 差价 = 那条路径的收益上限。
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            ++count;
        }"""
t = t.replace(OLD, NEW)
p.write_text(t, encoding="utf-8", newline="\n")
b = p.read_bytes()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())
