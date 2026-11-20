import io

p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
# policy 7 只在 bx > 1 时生效（与 v85 kernel 的 a.seg = (bx>1) 派发一致；bx==1 时走 v12 全量窗，
# 这是已由用例 1 bit-exact Pass 钉死的路径）
old = "    if (G_POLICY == 7) {   // [v85] golden 用同一套 ptr_x 同时决定「扫哪些点」和「处理哪些查询」"
assert s.count(old) == 1
s = s.replace(old, "    if (G_POLICY == 7 && bx > 1) {   // [v85] golden 用同一套 ptr_x 同时决定「扫哪些点」和「处理哪些查询」（bx==1 时退化为全量窗 = 用例 1 已 Pass 的路径）", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
