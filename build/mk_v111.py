import io, shutil, os
from pathlib import Path

src = Path("ops/radius/v43-pxbatch")
dst = Path("ops/radius/v111-xbatch-skip")
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src, dst)
print("copied v43 -> v111")

k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

# ---- 1) 剔除条件：批内序号 -> 全局 j == i（5 处）----
n = 0
for d in ("0", "1", "2", "3"):
    old = "if (!(ignSame && ((j + %s) - xb) == (i - yb))) {" % d
    new = "if (!(ignSame && (j + %s) == i)) {          // [v111] 全局 j==i（不是批内序号！bx!=by 时两者不等价）" % d
    assert t.count(old) == 1, (d, t.count(old))
    t = t.replace(old, new, 1); n += 1
old = "if (!(ignSame && (j - xb) == (i - yb))) {"
assert t.count(old) == 1
t = t.replace(old, "if (!(ignSame && j == i)) {                // [v111] 全局 j==i", 1); n += 1
print("exclusion sites patched:", n)

# ---- 2) 恢复 ignSame（删掉 v22 的强制关闭）----
old = """        args_.ignSame = (td.ignoreSame != 0u);
    // [v21] ign \u4e3a\u771f\u624d\u5207\u6279
    args_.seg = (td.ignoreSame != 0u);
    // [v22] \u5207\u6279\u6a21\u5f0f\u4e0b**\u4e0d\u5254\u9664**\uff1a\u53ea\u5207\u6279\uff0c\u4e0d\u5254\u5bf9\u89d2\u7ebf
    args_.ignSame = false;"""
assert t.count(old) == 1, t.count(old)
new = """        args_.ignSame = (td.ignoreSame != 0u);   // [v111] \u6062\u590d\u5254\u9664\uff08v22 \u628a\u5b83\u5f3a\u5236 false \u4e86\uff09
        args_.seg = (td.ignoreSame != 0u);       // [v21] ign \u4e3a\u771f\u624d\u5207\u6279\uff08\u6279\u53f7\u6309 px \u627e = v43\uff09"""
t = t.replace(old, new, 1)

io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("kernel bytes:", os.path.getsize(k))

# ---- 3) 对照台加 policy 14 = pxwin（窗口按查询自己的 x 批次，剔除全局 j==i）----
h = Path("tools/radius_hostsim.py")
s = io.open(h, encoding="utf-8").read()

old = """    bool selfpair = false;                         // [v99] \u53ea\u6709 d2==0\uff08\u70b9\u771f\u7684\u91cd\u5408\uff09\u624d\u5254\u9664"""
assert s.count(old) == 1
new = old + """
    bool pxwin = false;                            // [v111] \u7a97\u53e3\u6309\u67e5\u8be2\u81ea\u5df1\u7684 x \u6279\u6b21 [px[bp],px[bp+1])\uff0c\u5254\u9664\u5168\u5c40 j==i"""
s = s.replace(old, new, 1)

old = """        case 13: win = 0; rm = c.ign; selfpair = true; break;  // [v99] \u5168\u91cf\u7a97 + \u4ec5\u91cd\u5408\u70b9\u5254\u9664"""
assert s.count(old) == 1
new = old + """
        case 14: win = 0; rm = c.ign; pxwin = true; break;    // [v111] px \u6279\u7a97 + \u5168\u5c40 j==i"""
s = s.replace(old, new, 1)

old = """        for (int64_t i = yb; i < ye; ++i) {
            if (qcap && bx > 1 && i >= c.N) {"""
assert s.count(old) == 1
new = """        for (int64_t i = yb; i < ye; ++i) {
            if (pxwin && bx > 0) {              // [v111] \u7a97\u53e3\u7531\u67e5\u8be2 i \u81ea\u5df1\u843d\u5728 px \u7684\u54ea\u4e2a\u6279\u51b3\u5b9a
                int64_t bp = 0;
                while ((bp + 1) < bx && c.px[bp + 1] <= i) { ++bp; }
                const bool ok = (bp < bx);
                xb = ok ? c.px[bp] : 0;
                xe = ok ? c.px[bp + 1] : 0;
            }
            if (qcap && bx > 1 && i >= c.N) {"""
s = s.replace(old, new, 1)

old = "                                                       'pxquery', 'pywin', 'suffixcap', 'clast',"
if old not in s:
    # \u5bbd\u5bb9\uff1a\u76f4\u63a5\u5728 choices \u5217\u8868\u91cc\u8865 'pxwin'
    import re
    m = re.search(r"choices=\[[^\]]*\]", s)
    assert m, "choices not found"
    lst = m.group(0)
    assert "'pxwin'" not in lst
    s = s.replace(lst, lst[:-1] + ", 'pxwin']", 1)
else:
    s = s.replace(old, old.replace("'clast',", "'clast', 'pxwin',"), 1)

old = "'pxquery': 7, 'pywin': 8,"
assert s.count(old) == 1
s = s.replace(old, old + " 'pxwin': 14,", 1)

io.open(h, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim: policy 14 (pxwin) added")
