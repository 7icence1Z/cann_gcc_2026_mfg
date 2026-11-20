import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
old = "        case 6: win = 1; rm = false; openr = true; break;  // [v84] [px[b], N) + 全局 j"
assert s.count(old) == 1
s = s.replace(old, old + "\n        case 7: win = 0; rm = false; break;   // [v85] bx==1 退化：全量窗（bx>1 由上面的分支先返回）", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
