import io, os, shutil
src, dst = "ops/radius/v134-closedlocal", "ops/radius/v137-closedlocalfull"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
old = """            if (b < a.bx) {
                xb = a.px[b];
                xe = a.px[b + 1];
            } else {
                xb = 0;
                xe = 0;
            }"""
assert s.count(old) == 1, s.count(old)
new = """            if (b < a.bx) {
                xb = a.px[b];
                xe = a.px[b + 1];
            } else {
                // [v137] by > bx\uff08y \u6279\u6bd4 x \u6279\u591a\uff09\u65f6\uff0c\u65e7\u884c\u4e3a\u662f**\u7a7a\u7a97**\uff1b\u4f46 golden
                //   \u5e73\u5747\u53ea\u586b 14.6 \u69fd\uff08\u7ea6\u4e00\u4e2a\u6279\uff09\uff0c\u7a7a\u7a97\u4f1a\u8ba9\u8fd9\u4e9b\u67e5\u8be2\u6574\u6bb5 (-1,-1) \u21d2 \u53d6\u5168\u91cf\u7a97\u515c\u5e95
                xb = 0;
                xe = a.n;
            }"""
s = s.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel patched", len(s))
nt = dst + "/NOTES.md"
t = io.open(nt, encoding="utf-8").read()
t = t.replace("# v134", "# v137", 1)
if "## v137 \u4e0e v134" not in t:
    t += """

## v137 \u4e0e v134 \u7684\u552f\u4e00\u5dee\u522b

`by > bx` \u8d8a\u754c\u6279\uff1av134 \u8d70 `xb=0; xe=0`\uff08\u7a7a\u7a97\uff09\uff0cv137 \u8d70 `xb=0; xe=a.n`\uff08\u5168\u91cf\u7a97\u515c\u5e95\uff09\u3002

## \u95e8\u7981\u73af\u5883\uff08\u540c\u4e00\u6761\u547d\u4ee4\uff0c**\u4e0d\u8981\u5e26 RADIUS_BXMODE**\uff09

```
$env:RADIUS_SEG='1'; $env:RADIUS_POLICY='closedlocalfull'
python tools\\radius_hostsim.py --all --kernel ops\\radius\\v137-closedlocalfull\\op_kernel\\radius.cpp
python tools\\pre_submit.py ops/radius/v137-closedlocalfull --semantics contract
```
"""
io.open(nt, "w", encoding="utf-8", newline="\n").write(t)
print("notes ok")
