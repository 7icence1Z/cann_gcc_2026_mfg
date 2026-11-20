import io, shutil
from pathlib import Path

# ---------- A) hostsim policy 8: 左边缘取 py[b]（右端仍开在 N） ----------
p = Path("tools/radius_hostsim.py")
s = io.open(p, encoding="utf-8").read()
old = "    bool openr = false;                            // [v84] 窗口右端开到 N（[px[b], N)）"
assert s.count(old) == 1
s = s.replace(old, old + "\n    bool lefty = false;                            // [v86] 左边缘错用 ptr_y", 1)
old = "        case 7: win = 0; rm = false; break;   // [v85] bx==1 退化：全量窗（bx>1 由上面的分支先返回）"
assert s.count(old) == 1
s = s.replace(old, old + "\n        case 8: win = 1; rm = false; openr = true; lefty = true; break;  // [v86] [py[b], N)", 1)
old = "            if (b < bx) { xb = c.px[b]; xe = openr ? c.N : c.px[b + 1]; }"
assert s.count(old) == 1
s = s.replace(old, "            if (b < bx) { xb = lefty ? c.py[b] : c.px[b]; xe = openr ? c.N : c.px[b + 1]; }", 1)
s = s.replace("'suffix': 6, 'pxquery': 7}", "'suffix': 6, 'pxquery': 7, 'pywin': 8}", 1)
s = s.replace("'bjlocal', 'suffix', 'pxquery']", "'bjlocal', 'suffix', 'pxquery', 'pywin']", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim ok", len(s))

# ---------- B) v86 = v84，仅把左边缘从 px[b] 换成 py[b] ----------
src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v86-pywin")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()
OLD = """            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾"""
NEW = """            if (b < a.bx) {
                // [v86] 左边缘改用 ptr_y[b]：v84（左边缘 px[b]）matched=3210，与「填充集合一致时的
                //   上限 3780」相差 570，且 row1 只对上 ~70% ⇒ 契约同一条升序扫描、但左边缘比我晚约
                //   10 个命中 ⇒ 最自然的一处错位是参考实现拿 ptr_y 当 x 窗起点。
                xb = a.py[b];
                xe = a.n;          // 后缀窗：右端开在数组末尾"""
assert t.count(OLD) == 1
t = t.replace(OLD, NEW, 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v86 kernel", len(t.encode("utf-8")), "B")
