import io
kp = "ops/radius/v169-fullscan/op_kernel/radius.cpp"
s = io.open(kp, encoding="utf-8").read()
s = s.replace("             // [v169] 强制关掉分批窗口", "        // [v169] 强制关掉分批窗口", 1)
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("ok bytes =", len(s.encode("utf-8")))
